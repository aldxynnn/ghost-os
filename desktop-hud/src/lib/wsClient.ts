import type { ClientWsMessage, ServerWsMessage } from '@/types/protocol';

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
  private retryDelayMs = 600;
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
      this.retryDelayMs = 600;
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
    this.retryDelayMs = Math.min(4000, Math.round(this.retryDelayMs * 1.45));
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

export const DEFAULT_WS_URL =
  (import.meta.env.VITE_GHOST_WS_URL as string | undefined) || 'ws://127.0.0.1:8765/ws/hud';

export const DEFAULT_API_URL =
  (import.meta.env.VITE_GHOST_API_URL as string | undefined) || 'http://127.0.0.1:8765';
