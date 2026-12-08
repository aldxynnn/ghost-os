export type ProviderName = 'mock' | 'ollama' | 'gemini' | 'openai';

export const MOCK_MODEL_ID = 'ghost-mock-v1';

export type ThemeId = 'obsidian' | 'carbon' | 'alabaster';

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
  | 'command_skills'
  | 'command_history'
  | 'command_mesh'
  | 'pill'
  | 'pill_mesh'
  | 'pill_trace'
  | 'pill_interrupt'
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
  prev_rect?: Rect | null;
  label: string;
  instruction: string;
  step_index: number;
  total_steps: number | null;
  variant: HighlightVariant;
  target_ref: string | null;
  action: ActionType | null;
  action_badge?: string;
  action_seq?: number;
  is_skill_replay?: boolean;
  window_title: string;
  mode?: AgentMode;
  theme?: ThemeId;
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

export type OllamaDiagnosticCode =
  | 'ok'
  | 'invalid_url'
  | 'connection_refused'
  | 'timeout'
  | 'http_error'
  | 'invalid_response'
  | 'no_models_installed'
  | 'model_not_pulled'
  | 'model_is_embedding';

export interface OllamaConnectionTestResponse {
  ok: boolean;
  diagnostic_code: OllamaDiagnosticCode;
  title: string;
  detail: string;
  hint: string | null;
  root_url: string;
  requested_model: string | null;
  recommended: string | null;
  available_models: string[];
  latency_ms: number | null;
  ipv6_warning: boolean;
}

// ── Semantic Skills ──────────────────────────────────────────────────────────

export interface UIASelector {
  role: string;
  name: string;
  automation_id: string;
  window_title: string;
  process_name: string;
  in_dialog: boolean;
}

export interface SkillStep {
  index: number;
  action: ActionType;
  selector: UIASelector | null;
  fallback_rect: Rect | null;
  fallback_point: [number, number] | null;
  target_label: string;
  text: string | null;
  keys: string[];
  scroll_delta: number;
  app_name: string | null;
  app_args: string[];
  window_title: string | null;
  wait_ms: number;
  instruction: string;
  recorded_at: string;
}

export interface SkillSummary {
  slug: string;
  name: string;
  description: string;
  step_count: number;
  tags: string[];
  run_count: number;
  updated_at: string;
  last_run_at: string | null;
}

export interface SkillDefinition {
  schema_version: string;
  slug: string;
  name: string;
  description: string;
  tags: string[];
  steps: SkillStep[];
  created_at: string;
  updated_at: string;
  run_count: number;
  last_run_at: string | null;
  source_prompt: string;
}

export interface RecordingStatus {
  recording: boolean;
  watch_os: boolean;
  name: string;
  slug: string;
  description: string;
  tags: string[];
  started_at: string | null;
  step_count: number;
  steps: SkillStep[];
}

export interface SkillsListResponse {
  skills: SkillSummary[];
  recording: RecordingStatus;
  storage_dir: string;
}

// ── Time-Travel Replay History ───────────────────────────────────────────────

export interface SessionStepSnapshot {
  index: number;
  step: number;
  phase: AgentPhase;
  title: string;
  detail: string;
  source: string;
  action: ActionType | null;
  target_label: string;
  target_rect: Rect | null;
  prev_rect: Rect | null;
  window_title: string;
  tokens_used: number;
  tokens_saved_estimate: number;
  verified: boolean | null;
  duration_ms: number;
  timestamp: string;
  thumbnail_data_url: string | null;
}

export interface SessionSummary {
  run_id: string;
  prompt: string;
  mode: AgentMode;
  final_phase: AgentPhase;
  status_text: string;
  started_at: string;
  ended_at: string;
  duration_ms: number;
  steps_executed: number;
  tokens_used: number;
  tokens_saved_estimate: number;
  local_zero_token_actions: number;
  replan_count: number;
  skill_slug: string | null;
  timeline_count: number;
  has_skill_steps: boolean;
}

export interface SessionRecord {
  schema_version: string;
  run_id: string;
  prompt: string;
  mode: AgentMode;
  final_phase: AgentPhase;
  status_text: string;
  started_at: string;
  ended_at: string;
  duration_ms: number;
  steps_executed: number;
  metrics: RuntimeMetrics;
  replan_prompts: string[];
  skill_slug: string | null;
  timeline: SessionStepSnapshot[];
  recorded_skill_steps: SkillStep[];
}

// ── Cross-Device Android Mesh (DroidPilot v3.1) ─────────────────────────────

export type MeshHandoffStage =
  | 'idle'
  | 'windows_dispatch'
  | 'android_running'
  | 'android_safety_pause'
  | 'handoff_to_windows'
  | 'windows_running'
  | 'completed'
  | 'stopped'
  | 'failed';

export interface DroidPilotSkillSpec {
  id: number;
  name: string;
  parameterKeys: string[];
  description?: string;
}

export interface MeshArtifactPayload {
  correlationId: string;
  sourceDevice: string;
  mode: 'SKILL_REPLAY' | 'AUTO_ACT' | 'COPILOT_GUIDE' | 'RESEARCH_COMPARE';
  status: 'SUCCESS' | 'CANCELLED' | 'FAILED';
  summary: string;
  structuredPayloadJson: string;
  timestampMs: number;
}

export interface RemoteSafetyEvent {
  event_type: 'SAFETY_PAUSE' | 'GUARDIAN_ALERT';
  correlation_id: string;
  confirmation_id: string;
  risk_level: string;
  title: string;
  reason: string;
  action_summary: string;
  package_name: string;
  target_label: string;
  requires_approval: boolean;
  timestamp: string;
}

export interface MeshStepStatus {
  device: 'android' | 'windows';
  label: string;
  action: string;
  goal: string;
  status: 'pending' | 'running' | 'safety_pause' | 'completed' | 'cancelled' | 'failed';
  detail: string;
}

export interface SharedMeshContextPublic {
  correlation_id: string;
  android_result: string;
  android_top_pick: string;
  android_json: string;
  android_status: string;
  android_mode: string;
}

export interface MeshStatusPayload {
  type?: 'mesh_status';
  connected: boolean;
  simulated: boolean;
  host: string;
  port: number;
  endpoint: string;
  has_token: boolean;
  protocol_version: string;
  device: string;
  device_model: string;
  app_version: string;
  accessibility_ready: boolean;
  guardian_enabled: boolean;
  available_skills: DroidPilotSkillSpec[];
  active: boolean;
  correlation_id: string | null;
  handoff_stage: MeshHandoffStage;
  active_device: 'windows' | 'android' | null;
  status_text: string;
  steps: MeshStepStatus[];
  pending_safety: RemoteSafetyEvent | null;
  last_artifact: MeshArtifactPayload | null;
  shared_context: SharedMeshContextPublic | null;
  last_error: string | null;
  timestamp: string;
}

export interface AdbForwardResponse {
  ok: boolean;
  port: number;
  remote_port: number;
  command: string;
  stdout: string;
  stderr: string;
  error_code: string | null;
  message: string;
}

// ── WebSocket Events ─────────────────────────────────────────────────────────

export interface StepTraceEntry {
  step: number;
  phase: AgentPhase;
  title: string;
  detail: string;
  source: 'system' | 'local' | 'llm' | 'mock' | 'safety' | 'user' | 'skill' | 'mesh';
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
  skill_slug?: string | null;
  replan_count?: number;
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

export interface MeshStatusEventMessage extends MeshStatusPayload {
  type: 'mesh_status';
}

export type ServerWsMessage =
  | StateEventMessage
  | TraceEventMessage
  | ErrorEventMessage
  | PongEventMessage
  | MeshStatusEventMessage;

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
  | { type: 'replan_task'; instruction: string; source?: 'voice' | 'text' }
  | { type: 'safety_response'; confirmation_id: string; decision: 'approve' | 'reject' }
  | { type: 'mesh_safety_response'; decision: 'approve' | 'reject'; confirmation_id?: string }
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
  setTheme: (theme: ThemeId) => void;
  getTheme: () => Promise<ThemeId>;
  quitApp: () => void;
  getBackendConfig: () => Promise<RuntimeEndpoints>;
  onEmergencyStop: (callback: (reason: string) => void) => () => void;
  onFocusInput: (callback: () => void) => () => void;
  onVoiceToggle: (callback: () => void) => () => void;
  onThemeChanged: (callback: (theme: ThemeId) => void) => () => void;
  onOverlayRender: (callback: (payload: HighlightPayload) => void) => () => void;
  platform: string;
}

declare global {
  interface Window {
    ghostAPI?: GhostBridgeAPI;
  }
}

export const DEFAULT_OLLAMA_BASE_URL = 'http://127.0.0.1:11434/v1';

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
    subtitle: 'Auto-Detect · IPv4',
    baseUrl: DEFAULT_OLLAMA_BASE_URL,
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

export function formatActionBadge(action: ActionType | null | undefined): string {
  switch (action) {
    case 'click':
      return 'CLICK';
    case 'double_click':
      return 'DBL-CLICK';
    case 'right_click':
      return 'R-CLICK';
    case 'type':
      return 'TYPE';
    case 'hotkey':
      return 'HOTKEY';
    case 'scroll':
      return 'SCROLL';
    case 'open_app':
      return 'OPEN APP';
    case 'focus_window':
      return 'FOCUS';
    case 'wait':
      return 'WAIT';
    case 'done':
      return 'DONE';
    default:
      return '';
  }
}

export const FALLBACK_DEMO_SCENARIOS: DemoScenario[] = [
  {
    id: 'notepad_draft',
    title: 'Draft Release Notes',
    prompt: 'Open Notepad, dismiss pop-up, write GhostOS v2.0 release notes, and save draft',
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
