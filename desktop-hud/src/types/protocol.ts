export type ProviderName = 'mock' | 'ollama' | 'gemini' | 'openai';

export const MOCK_MODEL_ID = 'ghost-mock-v1';

export type AgentMode = 'AUTO_ACT' | 'COPILOT_AR';

export type AgentPhase =
  | 'IDLE'
  | 'OBSERVING'
  | 'FAST_LOCAL'
  | 'AI_PLANNING'
  | 'SAFETY_PAUSE'
  | 'ACTING'
  | 'GUIDING'
  | 'VERIFYING'
  | 'COMPLETED'
  | 'STOPPED'
  | 'ERROR';

export type ActionType =
  | 'click'
  | 'double_click'
  | 'right_click'
  | 'type'
  | 'hotkey'
  | 'scroll'
  | 'open_app'
  | 'focus_window'
  | 'wait'
  | 'done';

export type RiskLevel = 'SAFE' | 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export type HighlightVariant = 'active' | 'guide' | 'safety' | 'verified' | 'error';

export type HudLayoutMode =
  | 'onboarding'
  | 'command'
  | 'command_settings'
  | 'pill'
  | 'pill_trace'
  | 'pill_safety';

export interface Rect {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

export interface HighlightPayload {
  visible: boolean;
  rect: Rect | null;
  label: string;
  instruction: string;
  step_index: number;
  total_steps: number | null;
  variant: HighlightVariant;
  target_ref: string | null;
  action: ActionType | null;
  window_title: string;
  mode?: AgentMode;
  viewport?: {
    width: number;
    height: number;
  };
}

export interface SafetyPromptPayload {
  confirmation_id: string;
  run_id: string;
  step: number;
  risk_level: RiskLevel;
  category: string;
  reason: string;
  summary: string;
  matched_rules: string[];
  action: ActionType;
  target_label: string;
  target_rect: Rect | null;
  window_title: string;
  command_preview: string;
}

export interface RuntimeMetrics {
  total_steps: number;
  local_zero_token_actions: number;
  llm_calls: number;
  vision_fallbacks: number;
  popups_intercepted: number;
  safety_pauses: number;
  recoveries_triggered: number;
  tokens_used: number;
  tokens_saved_estimate: number;
}

export interface PublicConfig {
  host: string;
  port: number;
  provider: ProviderName;
  base_url: string;
  model: string;
  has_api_key: boolean;
  api_key_preview: string | null;
  max_steps: number;
  step_delay_ms: number;
  enable_vision_fallback: boolean;
  enable_local_popup_interceptor: boolean;
  enable_start_state_normalizer: boolean;
  dry_run: boolean;
  uia_max_depth: number;
  uia_max_nodes: number;
}

export interface OllamaModelInfo {
  name: string;
  size_bytes: number;
  family: string;
  parameter_size: string;
  quantization: string;
  modified_at: string;
  is_embedding: boolean;
}

export interface OllamaDiscoveryResponse {
  available: boolean;
  root_url: string;
  models: OllamaModelInfo[];
  chat_models: string[];
  recommended: string | null;
  error: string | null;
}

export interface StepTraceEntry {
  step: number;
  phase: AgentPhase;
  title: string;
  detail: string;
  source: 'system' | 'local' | 'llm' | 'mock' | 'safety' | 'user';
  tokens_used: number;
  tokens_saved_estimate: number;
  verified: boolean | null;
  duration_ms: number;
  timestamp: string;
}

export interface StateEventMessage {
  type: 'state_update';
  run_id: string | null;
  active: boolean;
  mode: AgentMode;
  phase: AgentPhase;
  prompt: string;
  step: number;
  max_steps: number;
  status_text: string;
  highlight: HighlightPayload;
  safety_prompt: SafetyPromptPayload | null;
  metrics: RuntimeMetrics;
  config: Partial<PublicConfig>;
  timestamp: string;
}

export interface TraceEventMessage {
  type: 'trace_entry';
  run_id: string;
  entry: StepTraceEntry;
}

export interface ErrorEventMessage {
  type: 'error';
  code: string;
  message: string;
  timestamp: string;
}

export interface PongEventMessage {
  type: 'pong';
  ts: number | null;
  server_ts: string;
}

export type ServerWsMessage =
  | StateEventMessage
  | TraceEventMessage
  | ErrorEventMessage
  | PongEventMessage;

export interface ConfigUpdatePayload {
  provider?: ProviderName;
  base_url?: string;
  model?: string;
  api_key?: string;
  clear_api_key?: boolean;
  max_steps?: number;
  step_delay_ms?: number;
  enable_vision_fallback?: boolean;
  enable_local_popup_interceptor?: boolean;
  enable_start_state_normalizer?: boolean;
  dry_run?: boolean;
}

export type ClientWsMessage =
  | { type: 'start_task'; prompt: string; mode: AgentMode; max_steps?: number }
  | { type: 'safety_response'; confirmation_id: string; decision: 'approve' | 'reject' }
  | { type: 'copilot_advance'; action: 'next' | 'skip' | 'complete' }
  | { type: 'emergency_stop'; reason?: string }
  | ({ type: 'update_config' } & ConfigUpdatePayload)
  | { type: 'ping'; ts: number }
  | { type: 'get_state' };

export interface DemoScenario {
  id: string;
  title: string;
  prompt: string;
  mode: AgentMode;
  tag: string;
}

export interface RuntimeEndpoints {
  wsUrl: string;
  apiUrl: string;
  port: number;
  packaged: boolean;
}

export interface GhostBridgeAPI {
  setHudLayout: (mode: HudLayoutMode, height?: number) => void;
  setAgentActive: (active: boolean) => void;
  hideHud: () => void;
  updateHighlight: (payload: HighlightPayload) => void;
  quitApp: () => void;
  getBackendConfig: () => Promise<RuntimeEndpoints>;
  onEmergencyStop: (callback: (reason: string) => void) => () => void;
  onFocusInput: (callback: () => void) => () => void;
  onOverlayRender: (callback: (payload: HighlightPayload) => void) => () => void;
  platform: string;
}

declare global {
  interface Window {
    ghostAPI?: GhostBridgeAPI;
  }
}

export const PROVIDER_DEFAULTS: Record<
  ProviderName,
  { label: string; subtitle: string; baseUrl: string; model: string; requiresKey: boolean }
> = {
  mock: {
    label: 'Mock AI',
    subtitle: 'Offline · 0 Quota',
    baseUrl: 'local://mock',
    model: MOCK_MODEL_ID,
    requiresKey: false,
  },
  ollama: {
    label: 'Ollama Lokal',
    subtitle: 'Auto-Detect · Gratis',
    baseUrl: 'http://localhost:11434/v1',
    model: 'qwen2.5:7b-instruct',
    requiresKey: false,
  },
  gemini: {
    label: 'Gemini',
    subtitle: 'BYOK · Flash 2.5',
    baseUrl: 'https://generativelanguage.googleapis.com/v1beta/openai',
    model: 'gemini-2.5-flash',
    requiresKey: true,
  },
  openai: {
    label: 'OpenAI',
    subtitle: 'BYOK · GPT-4o Mini',
    baseUrl: 'https://api.openai.com/v1',
    model: 'gpt-4o-mini',
    requiresKey: true,
  },
};

/** Ensure real providers never display or submit the offline mock model id. */
export function sanitizeModelForProvider(
  provider: ProviderName,
  model?: string | null,
  fallback?: string | null
): string {
  if (provider === 'mock') return MOCK_MODEL_ID;
  const trimmed = (model ?? '').trim();
  if (trimmed && trimmed !== MOCK_MODEL_ID) return trimmed;
  const fb = (fallback ?? '').trim();
  if (fb && fb !== MOCK_MODEL_ID) return fb;
  return PROVIDER_DEFAULTS[provider].model;
}

export function formatBytesCompact(bytes: number): string {
  if (!bytes || bytes <= 0) return '';
  const gb = bytes / 1_000_000_000;
  if (gb >= 1) return `${gb.toFixed(1)} GB`;
  const mb = bytes / 1_000_000;
  return `${Math.round(mb)} MB`;
}

export const FALLBACK_DEMO_SCENARIOS: DemoScenario[] = [
  {
    id: 'notepad_draft',
    title: 'Draft Release Notes',
    prompt: 'Open Notepad, dismiss pop-up, write GhostOS v1.0 release notes, and save draft',
    mode: 'AUTO_ACT',
    tag: '0-Token + Auto',
  },
  {
    id: 'copilot_guide',
    title: 'Guide Settings & Draft',
    prompt: 'Guide me step-by-step to edit my draft and open Settings in Notepad',
    mode: 'COPILOT_AR',
    tag: 'Co-Pilot AR',
  },
  {
    id: 'safety_delete',
    title: 'Safety Gate · Delete',
    prompt: 'Delete permanently all old drafts in Notepad',
    mode: 'AUTO_ACT',
    tag: 'Safety Pause',
  },
  {
    id: 'safety_terminal',
    title: 'Safety Gate · Shell',
    prompt: 'Run terminal command rm -rf C:\\temp\\cache',
    mode: 'AUTO_ACT',
    tag: 'Shell Guard',
  },
];

export const PHASE_LABELS: Record<AgentPhase, string> = {
  IDLE: 'Standby',
  OBSERVING: 'Observing',
  FAST_LOCAL: 'Fast Local',
  AI_PLANNING: 'AI Planning',
  SAFETY_PAUSE: 'Safety Pause',
  ACTING: 'Acting',
  GUIDING: 'Guiding',
  VERIFYING: 'Verifying',
  COMPLETED: 'Completed',
  STOPPED: 'Stopped',
  ERROR: 'Error',
};
