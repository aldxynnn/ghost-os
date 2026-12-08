import type {
  ActionType,
  AdbForwardResponse,
  AgentMode,
  ClientWsMessage,
  MeshStatusPayload,
  OllamaConnectionTestResponse,
  OllamaDiscoveryResponse,
  RecordingStatus,
  ServerWsMessage,
  SessionRecord,
  SessionSummary,
  SkillDefinition,
  SkillsListResponse,
} from '@/types/protocol';

export type ConnectionState = 'connecting' | 'connected' | 'disconnected';

interface WsClientOptions {
  url: string;
  onMessage: (msg: ServerWsMessage) => void;
  onStatusChange: (status: ConnectionState) => void;
}

export class GhostWsClient {
  private readonly url: string;
  private readonly onMessage: (msg: ServerWsMessage) => void;
  private readonly onStatusChange: (status: ConnectionState) => void;
  private socket: WebSocket | null = null;
  private reconnectTimer: number | null = null;
  private pingTimer: number | null = null;
  private retryDelayMs = 500;
  private disposed = false;

  constructor(options: WsClientOptions) {
    this.url = options.url;
    this.onMessage = options.onMessage;
    this.onStatusChange = options.onStatusChange;
  }

  connect(): void {
    if (this.disposed) return;
    if (
      this.socket &&
      (this.socket.readyState === WebSocket.OPEN ||
        this.socket.readyState === WebSocket.CONNECTING)
    ) {
      return;
    }

    this.onStatusChange('connecting');
    const ws = new WebSocket(this.url);
    this.socket = ws;

    ws.onopen = () => {
      if (this.disposed) {
        ws.close();
        return;
      }
      this.retryDelayMs = 500;
      this.onStatusChange('connected');
      this.startHeartbeat();
      this.send({ type: 'get_state' });
    };

    ws.onmessage = (event) => {
      try {
        const parsed = JSON.parse(String(event.data)) as ServerWsMessage;
        if (parsed && typeof parsed.type === 'string') {
          this.onMessage(parsed);
        }
      } catch {
        // Ignore malformed non-JSON frames
      }
    };

    ws.onerror = () => {
      ws.close();
    };

    ws.onclose = () => {
      this.stopHeartbeat();
      this.socket = null;
      if (this.disposed) return;
      this.onStatusChange('disconnected');
      this.scheduleReconnect();
    };
  }

  send(payload: ClientWsMessage): boolean {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) {
      return false;
    }
    this.socket.send(JSON.stringify(payload));
    return true;
  }

  dispose(): void {
    this.disposed = true;
    this.stopHeartbeat();
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.socket) {
      this.socket.close();
      this.socket = null;
    }
  }

  private scheduleReconnect(): void {
    if (this.reconnectTimer !== null || this.disposed) return;
    const delay = this.retryDelayMs;
    this.retryDelayMs = Math.min(3500, Math.round(this.retryDelayMs * 1.4));
    this.reconnectTimer = window.setTimeout(() => {
      this.reconnectTimer = null;
      this.connect();
    }, delay);
  }

  private startHeartbeat(): void {
    this.stopHeartbeat();
    this.pingTimer = window.setInterval(() => {
      this.send({ type: 'ping', ts: Date.now() });
    }, 15000);
  }

  private stopHeartbeat(): void {
    if (this.pingTimer !== null) {
      window.clearInterval(this.pingTimer);
      this.pingTimer = null;
    }
  }
}

export async function fetchOllamaModels(
  apiUrl: string,
  baseUrl?: string,
  preferred?: string
): Promise<OllamaDiscoveryResponse> {
  const params = new URLSearchParams();
  if (baseUrl?.trim()) params.set('base_url', baseUrl.trim());
  if (preferred?.trim()) params.set('preferred', preferred.trim());
  const qs = params.toString();
  const endpoint = `${apiUrl.replace(/\/$/, '')}/api/ollama/models${qs ? `?${qs}` : ''}`;

  try {
    const res = await fetch(endpoint, { method: 'GET', cache: 'no-store' });
    if (!res.ok) {
      return {
        available: false,
        root_url: baseUrl || 'http://127.0.0.1:11434',
        models: [],
        chat_models: [],
        recommended: null,
        error: `Backend mengembalikan HTTP ${res.status} saat mendeteksi Ollama.`,
      };
    }
    return (await res.json()) as OllamaDiscoveryResponse;
  } catch {
    return {
      available: false,
      root_url: baseUrl || 'http://127.0.0.1:11434',
      models: [],
      chat_models: [],
      recommended: null,
      error: 'Gagal menghubungi backend lokal untuk deteksi Ollama.',
    };
  }
}

export async function testOllamaConnection(
  apiUrl: string,
  baseUrl?: string,
  model?: string
): Promise<OllamaConnectionTestResponse> {
  const endpoint = `${apiUrl.replace(/\/$/, '')}/api/ollama/test`;
  try {
    const res = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      cache: 'no-store',
      body: JSON.stringify({
        base_url: baseUrl?.trim() || undefined,
        model: model?.trim() || undefined,
      }),
    });
    if (!res.ok) {
      return {
        ok: false,
        diagnostic_code: 'http_error',
        title: `Backend HTTP ${res.status}`,
        detail: `Tidak dapat menguji koneksi Ollama melalui runtime lokal (${res.status}).`,
        hint: 'Pastikan ghost-os backend berjalan di 127.0.0.1:8765.',
        root_url: baseUrl || 'http://127.0.0.1:11434',
        requested_model: model || null,
        recommended: null,
        available_models: [],
        latency_ms: null,
        ipv6_warning: false,
      };
    }
    return (await res.json()) as OllamaConnectionTestResponse;
  } catch {
    return {
      ok: false,
      diagnostic_code: 'connection_refused',
      title: 'Backend lokal offline',
      detail: 'HUD tidak dapat menjangkau FastAPI runtime di 127.0.0.1 untuk test koneksi.',
      hint: 'Jalankan backend (`scripts/dev.ps1`) lalu coba lagi.',
      root_url: baseUrl || 'http://127.0.0.1:11434',
      requested_model: model || null,
      recommended: null,
      available_models: [],
      latency_ms: null,
      ipv6_warning: false,
    };
  }
}

export async function fetchSkills(apiUrl: string): Promise<SkillsListResponse | null> {
  try {
    const res = await fetch(`${apiUrl.replace(/\/$/, '')}/api/skills`, { cache: 'no-store' });
    if (!res.ok) return null;
    return (await res.json()) as SkillsListResponse;
  } catch {
    return null;
  }
}

export async function fetchSkillDetail(
  apiUrl: string,
  slug: string
): Promise<SkillDefinition | null> {
  try {
    const res = await fetch(
      `${apiUrl.replace(/\/$/, '')}/api/skills/${encodeURIComponent(slug)}`,
      { cache: 'no-store' }
    );
    if (!res.ok) return null;
    const data = (await res.json()) as { skill?: SkillDefinition };
    return data.skill ?? null;
  } catch {
    return null;
  }
}

export async function startSkillRecording(
  apiUrl: string,
  payload: { name: string; description?: string; tags?: string[]; watch_os?: boolean }
): Promise<{ recording?: RecordingStatus; error?: string }> {
  try {
    const res = await fetch(`${apiUrl.replace(/\/$/, '')}/api/skills/record/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = (await res.json()) as { recording?: RecordingStatus; detail?: string };
    if (!res.ok) return { error: data.detail || `HTTP ${res.status}` };
    return { recording: data.recording };
  } catch {
    return { error: 'Gagal menghubungi backend lokal.' };
  }
}

export async function appendSkillStep(
  apiUrl: string,
  payload: {
    action: ActionType;
    target_label?: string;
    text?: string;
    keys?: string[];
    app_name?: string;
    instruction?: string;
    capture_focused?: boolean;
  }
): Promise<{ recording?: RecordingStatus; error?: string }> {
  try {
    const res = await fetch(`${apiUrl.replace(/\/$/, '')}/api/skills/record/step`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = (await res.json()) as { recording?: RecordingStatus; detail?: string };
    if (!res.ok) return { error: data.detail || `HTTP ${res.status}` };
    return { recording: data.recording };
  } catch {
    return { error: 'Gagal merekam langkah.' };
  }
}

export async function undoSkillRecordingStep(apiUrl: string): Promise<RecordingStatus | null> {
  try {
    const res = await fetch(`${apiUrl.replace(/\/$/, '')}/api/skills/record/undo`, {
      method: 'POST',
    });
    if (!res.ok) return null;
    const data = (await res.json()) as { recording?: RecordingStatus };
    return data.recording ?? null;
  } catch {
    return null;
  }
}

export async function stopSkillRecording(
  apiUrl: string,
  save: boolean
): Promise<{ skill?: SkillDefinition | null; recording?: RecordingStatus; error?: string }> {
  try {
    const res = await fetch(`${apiUrl.replace(/\/$/, '')}/api/skills/record/stop`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ save }),
    });
    const data = (await res.json()) as {
      skill?: SkillDefinition | null;
      recording?: RecordingStatus;
      detail?: string;
    };
    if (!res.ok) return { error: data.detail || `HTTP ${res.status}` };
    return { skill: data.skill, recording: data.recording };
  } catch {
    return { error: 'Gagal menghentikan rekaman.' };
  }
}

export async function deleteSkillBySlug(apiUrl: string, slug: string): Promise<boolean> {
  try {
    const res = await fetch(
      `${apiUrl.replace(/\/$/, '')}/api/skills/${encodeURIComponent(slug)}`,
      { method: 'DELETE' }
    );
    return res.ok;
  } catch {
    return false;
  }
}

export async function saveSessionAsSkill(
  apiUrl: string,
  runId: string,
  name: string,
  description?: string
): Promise<{ skill?: SkillDefinition; error?: string }> {
  try {
    const res = await fetch(
      `${apiUrl.replace(/\/$/, '')}/api/skills/from-session/${encodeURIComponent(runId)}`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, description: description || '' }),
      }
    );
    const data = (await res.json()) as { skill?: SkillDefinition; detail?: string };
    if (!res.ok) return { error: data.detail || `HTTP ${res.status}` };
    return { skill: data.skill };
  } catch {
    return { error: 'Gagal menyimpan sesi sebagai skill.' };
  }
}

export async function fetchSessions(apiUrl: string): Promise<SessionSummary[]> {
  try {
    const res = await fetch(`${apiUrl.replace(/\/$/, '')}/api/sessions?limit=30`, {
      cache: 'no-store',
    });
    if (!res.ok) return [];
    const data = (await res.json()) as { sessions?: SessionSummary[] };
    return data.sessions ?? [];
  } catch {
    return [];
  }
}

export async function fetchSessionDetail(
  apiUrl: string,
  runId: string
): Promise<SessionRecord | null> {
  try {
    const res = await fetch(
      `${apiUrl.replace(/\/$/, '')}/api/sessions/${encodeURIComponent(runId)}`,
      { cache: 'no-store' }
    );
    if (!res.ok) return null;
    const data = (await res.json()) as { session?: SessionRecord };
    return data.session ?? null;
  } catch {
    return null;
  }
}

export async function deleteSessionById(apiUrl: string, runId: string): Promise<boolean> {
  try {
    const res = await fetch(
      `${apiUrl.replace(/\/$/, '')}/api/sessions/${encodeURIComponent(runId)}`,
      { method: 'DELETE' }
    );
    return res.ok;
  } catch {
    return false;
  }
}

// ── Cross-Device Android Mesh API (DroidPilot v3.1) ─────────────────────────

export async function fetchMeshStatus(apiUrl: string): Promise<MeshStatusPayload | null> {
  try {
    const res = await fetch(`${apiUrl.replace(/\/$/, '')}/api/mesh/status`, {
      cache: 'no-store',
    });
    if (!res.ok) return null;
    return (await res.json()) as MeshStatusPayload;
  } catch {
    return null;
  }
}

export async function setupMeshAdbForward(
  apiUrl: string,
  payload: { port?: number; remote_port?: number; serial?: string }
): Promise<AdbForwardResponse> {
  try {
    const res = await fetch(`${apiUrl.replace(/\/$/, '')}/api/mesh/adb-forward`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = (await res.json()) as Partial<AdbForwardResponse> & { detail?: string };
    if (!res.ok) {
      return {
        ok: false,
        port: payload.port ?? 8765,
        remote_port: payload.remote_port ?? payload.port ?? 8765,
        command: `adb forward tcp:${payload.port ?? 8765} tcp:${payload.remote_port ?? payload.port ?? 8765}`,
        stdout: '',
        stderr: '',
        error_code: 'http_error',
        message: data.detail || `Backend returned HTTP ${res.status}`,
      };
    }
    return data as AdbForwardResponse;
  } catch {
    return {
      ok: false,
      port: payload.port ?? 8765,
      remote_port: payload.remote_port ?? payload.port ?? 8765,
      command: `adb forward tcp:${payload.port ?? 8765} tcp:${payload.remote_port ?? payload.port ?? 8765}`,
      stdout: '',
      stderr: '',
      error_code: 'backend_offline',
      message: 'Gagal menghubungi backend lokal GhostOS.',
    };
  }
}

export async function connectAndroidMesh(
  apiUrl: string,
  payload: {
    host?: string;
    port: number;
    remote_port?: number;
    token?: string;
    auto_adb_forward: boolean;
  }
): Promise<{ status?: MeshStatusPayload; error?: string }> {
  try {
    const res = await fetch(`${apiUrl.replace(/\/$/, '')}/api/mesh/connect`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = (await res.json()) as { status?: MeshStatusPayload; detail?: string };
    if (!res.ok) return { error: data.detail || `HTTP ${res.status}` };
    return { status: data.status };
  } catch {
    return { error: 'Gagal menghubungi backend lokal GhostOS.' };
  }
}

export async function disconnectAndroidMesh(apiUrl: string): Promise<MeshStatusPayload | null> {
  try {
    const res = await fetch(`${apiUrl.replace(/\/$/, '')}/api/mesh/disconnect`, {
      method: 'POST',
    });
    if (!res.ok) return null;
    const data = (await res.json()) as { status?: MeshStatusPayload };
    return data.status ?? null;
  } catch {
    return null;
  }
}

export async function runAndroidMeshSimulation(
  apiUrl: string,
  payload: {
    prompt?: string;
    mode?: AgentMode;
    trigger_safety?: boolean;
    connect_only?: boolean;
  } = {}
): Promise<{ mesh?: MeshStatusPayload; error?: string }> {
  try {
    const res = await fetch(`${apiUrl.replace(/\/$/, '')}/api/mesh/simulate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = (await res.json()) as { mesh?: MeshStatusPayload; detail?: string };
    if (!res.ok) return { error: data.detail || `HTTP ${res.status}` };
    return { mesh: data.mesh };
  } catch {
    return { error: 'Gagal menjalankan Mesh Simulation (backend offline).' };
  }
}

export async function runAndroidMeshMission(
  apiUrl: string,
  payload: {
    prompt: string;
    mode?: AgentMode;
    skill_id?: number;
    skill_name?: string;
    parameters?: Record<string, unknown>;
  }
): Promise<{ mesh?: MeshStatusPayload; error?: string }> {
  try {
    const res = await fetch(`${apiUrl.replace(/\/$/, '')}/api/mesh/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = (await res.json()) as { mesh?: MeshStatusPayload; detail?: string };
    if (!res.ok) return { error: data.detail || `HTTP ${res.status}` };
    return { mesh: data.mesh };
  } catch {
    return { error: 'Gagal menjalankan misi Cross-Device Mesh.' };
  }
}

export async function submitMeshSafetyDecision(
  apiUrl: string,
  decision: 'approve' | 'reject',
  confirmationId?: string
): Promise<{ status?: MeshStatusPayload; error?: string }> {
  try {
    const res = await fetch(`${apiUrl.replace(/\/$/, '')}/api/mesh/safety`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        decision,
        confirmation_id: confirmationId || undefined,
      }),
    });
    const data = (await res.json()) as { status?: MeshStatusPayload; detail?: string };
    if (!res.ok) return { error: data.detail || `HTTP ${res.status}` };
    return { status: data.status };
  } catch {
    return { error: 'Gagal mengirim keputusan Remote Safety Gate.' };
  }
}

export const DEFAULT_WS_URL =
  (import.meta.env.VITE_GHOST_WS_URL as string | undefined) || 'ws://127.0.0.1:8765/ws/hud';

export const DEFAULT_API_URL =
  (import.meta.env.VITE_GHOST_API_URL as string | undefined) || 'http://127.0.0.1:8765';
