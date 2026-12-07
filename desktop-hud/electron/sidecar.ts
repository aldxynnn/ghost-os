import { app } from 'electron';
import { spawn, type ChildProcess } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import net from 'node:net';
import path from 'node:path';

export interface SidecarEndpoints {
  wsUrl: string;
  apiUrl: string;
  port: number;
  packaged: boolean;
}

const DEFAULT_PORT = 8765;

function tryBindPort(port: number): Promise<number | null> {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.unref();
    server.once('error', () => resolve(null));
    server.listen({ host: '127.0.0.1', port }, () => {
      const address = server.address();
      const resolvedPort =
        address && typeof address === 'object' ? address.port : port;
      server.close(() => resolve(resolvedPort));
    });
  });
}

async function findAvailableLoopbackPort(preferred: number): Promise<number> {
  const first = await tryBindPort(preferred);
  if (first !== null) return first;
  const fallback = await tryBindPort(0);
  if (fallback !== null) return fallback;
  return preferred;
}

function checkHealth(port: number, timeoutMs = 900): Promise<boolean> {
  return new Promise((resolve) => {
    const req = http.get(
      { host: '127.0.0.1', port, path: '/health', timeout: timeoutMs },
      (res) => {
        let body = '';
        res.setEncoding('utf8');
        res.on('data', (chunk) => {
          body += chunk;
        });
        res.on('end', () => {
          resolve(res.statusCode === 200 && body.includes('"ok"'));
        });
      }
    );
    req.once('timeout', () => {
      req.destroy();
      resolve(false);
    });
    req.once('error', () => resolve(false));
  });
}

function sendGracefulShutdown(port: number, token: string): Promise<void> {
  return new Promise((resolve) => {
    const req = http.request(
      {
        host: '127.0.0.1',
        port,
        path: '/api/internal/shutdown',
        method: 'POST',
        headers: {
          'X-Ghost-Sidecar-Token': token,
          'Content-Length': '0',
        },
        timeout: 1500,
      },
      (res) => {
        res.resume();
        res.once('end', () => resolve());
      }
    );
    req.once('timeout', () => {
      req.destroy();
      resolve();
    });
    req.once('error', () => resolve());
    req.end();
  });
}

function forceKillTree(pid: number): Promise<void> {
  return new Promise((resolve) => {
    if (process.platform === 'win32') {
      const killer = spawn('taskkill', ['/PID', String(pid), '/T', '/F'], {
        windowsHide: true,
        stdio: 'ignore',
      });
      killer.once('close', () => resolve());
      killer.once('error', () => resolve());
      return;
    }
    try {
      process.kill(pid, 'SIGKILL');
    } catch {
      // Process already gone
    }
    resolve();
  });
}

/**
 * Manages the bundled `ghost-os-backend.exe` sidecar lifecycle in packaged Electron builds.
 * In development (`!app.isPackaged`), connects to the externally launched uvicorn backend.
 */
export class SidecarManager {
  private child: ChildProcess | null = null;
  private logStream: fs.WriteStream | null = null;
  private sidecarToken: string | null = null;
  private stopping = false;
  private port: number = Number(process.env.GHOST_PORT) || DEFAULT_PORT;

  get endpoints(): SidecarEndpoints {
    const devWs = process.env.VITE_GHOST_WS_URL;
    const devApi = process.env.VITE_GHOST_API_URL;
    if (!this.shouldSpawn() && devWs && devApi) {
      return {
        wsUrl: devWs,
        apiUrl: devApi,
        port: this.port,
        packaged: false,
      };
    }
    return {
      wsUrl: `ws://127.0.0.1:${this.port}/ws/hud`,
      apiUrl: `http://127.0.0.1:${this.port}`,
      port: this.port,
      packaged: app.isPackaged,
    };
  }

  private shouldSpawn(): boolean {
    if (process.env.GHOST_NO_SIDECAR === '1') return false;
    return app.isPackaged || process.env.GHOST_FORCE_SIDECAR === '1';
  }

  private resolveExecutablePath(): string | null {
    const candidates: string[] = [];
    if (process.env.GHOST_SIDECAR_PATH) {
      candidates.push(process.env.GHOST_SIDECAR_PATH);
    }
    const exeName =
      process.platform === 'win32' ? 'ghost-os-backend.exe' : 'ghost-os-backend';
    candidates.push(path.join(process.resourcesPath, 'backend', exeName));
    candidates.push(
      path.join(__dirname, '..', '..', 'backend', 'dist', 'ghost-os-backend', exeName)
    );
    for (const candidate of candidates) {
      if (fs.existsSync(candidate)) {
        return candidate;
      }
    }
    return null;
  }

  async start(): Promise<SidecarEndpoints> {
    if (!this.shouldSpawn()) {
      return this.endpoints;
    }

    const executable = this.resolveExecutablePath();
    if (!executable) {
      return this.endpoints;
    }

    this.stopping = false;
    this.port = await findAvailableLoopbackPort(
      Number(process.env.GHOST_PORT) || DEFAULT_PORT
    );
    this.sidecarToken = crypto.randomBytes(24).toString('base64url');

    try {
      const logDir = app.getPath('logs');
      fs.mkdirSync(logDir, { recursive: true });
      this.logStream = fs.createWriteStream(path.join(logDir, 'ghost-backend.log'), {
        flags: 'a',
      });
    } catch {
      this.logStream = null;
    }

    const childEnv: NodeJS.ProcessEnv = {
      ...process.env,
      GHOST_HOST: '127.0.0.1',
      GHOST_PORT: String(this.port),
      GHOST_SIDECAR_TOKEN: this.sidecarToken,
      GHOST_PARENT_PID: String(process.pid),
      GHOST_LOG_LEVEL: process.env.GHOST_LOG_LEVEL || 'INFO',
      PYTHONUTF8: '1',
    };

    const proc = spawn(executable, [], {
      cwd: path.dirname(executable),
      env: childEnv,
      windowsHide: true,
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    this.child = proc;

    if (this.logStream) {
      proc.stdout?.pipe(this.logStream, { end: false });
      proc.stderr?.pipe(this.logStream, { end: false });
    }

    proc.once('exit', () => {
      if (this.child === proc) {
        this.child = null;
      }
    });

    // Wait up to ~15s for /health ready while keeping Electron startup responsive
    const deadline = Date.now() + 15_000;
    while (Date.now() < deadline) {
      if (!this.child || this.child.exitCode !== null || this.stopping) {
        break;
      }
      if (await checkHealth(this.port, 500)) {
        break;
      }
      await new Promise((r) => setTimeout(r, 220));
    }

    return this.endpoints;
  }

  async stop(): Promise<void> {
    if (this.stopping) return;
    this.stopping = true;

    const proc = this.child;
    const token = this.sidecarToken;
    this.child = null;
    this.sidecarToken = null;

    if (proc && proc.exitCode === null) {
      const exited = new Promise<boolean>((resolve) => {
        const timer = setTimeout(() => resolve(false), 2600);
        proc.once('exit', () => {
          clearTimeout(timer);
          resolve(true);
        });
      });

      if (token) {
        await sendGracefulShutdown(this.port, token);
      }

      const clean = await exited;
      if (!clean && proc.pid) {
        await forceKillTree(proc.pid);
      }
    }

    if (this.logStream) {
      try {
        this.logStream.end();
      } catch {
        // Ignore stream close failures
      }
      this.logStream = null;
    }
  }
}
