import React, { useCallback, useEffect, useRef, useState } from 'react';
import { CommandBar } from '@/components/CommandBar';
import { DynamicPill } from '@/components/DynamicPill';
import {
  DEFAULT_API_URL,
  DEFAULT_WS_URL,
  GhostWsClient,
  type ConnectionState,
} from '@/lib/wsClient';
import {
  FALLBACK_DEMO_SCENARIOS,
  type AgentMode,
  type ConfigUpdatePayload,
  type DemoScenario,
  type HudLayoutMode,
  type PublicConfig,
  type ServerWsMessage,
  type StateEventMessage,
  type StepTraceEntry,
} from '@/types/protocol';

const INITIAL_STATE: StateEventMessage = {
  type: 'state_update',
  run_id: null,
  active: false,
  mode: 'AUTO_ACT',
  phase: 'IDLE',
  prompt: '',
  step: 0,
  max_steps: 15,
  status_text: 'Ready',
  highlight: {
    visible: false,
    rect: null,
    label: '',
    instruction: '',
    step_index: 0,
    total_steps: null,
    variant: 'active',
    target_ref: null,
    action: null,
    window_title: '',
  },
  safety_prompt: null,
  metrics: {
    total_steps: 0,
    local_zero_token_actions: 0,
    llm_calls: 0,
    vision_fallbacks: 0,
    popups_intercepted: 0,
    safety_pauses: 0,
    recoveries_triggered: 0,
    tokens_used: 0,
    tokens_saved_estimate: 0,
  },
  config: {
    provider: 'mock',
    model: 'ghost-mock-v1',
    base_url: 'local://mock',
    max_steps: 15,
    enable_vision_fallback: true,
    enable_local_popup_interceptor: true,
    enable_start_state_normalizer: true,
    dry_run: true,
    has_api_key: false,
  },
  timestamp: new Date().toISOString(),
};

export const HudApp: React.FC = () => {
  const [connection, setConnection] = useState<ConnectionState>('connecting');
  const [agentState, setAgentState] = useState<StateEventMessage>(INITIAL_STATE);
  const [config, setConfig] = useState<Partial<PublicConfig>>(INITIAL_STATE.config);
  const [prompt, setPrompt] = useState<string>('');
  const [mode, setMode] = useState<AgentMode>('AUTO_ACT');
  const [settingsOpen, setSettingsOpen] = useState<boolean>(false);
  const [traceOpen, setTraceOpen] = useState<boolean>(false);
  const [trace, setTrace] = useState<StepTraceEntry[]>([]);
  const [scenarios, setScenarios] = useState<DemoScenario[]>(FALLBACK_DEMO_SCENARIOS);
  const [bannerDismissed, setBannerDismissed] = useState<boolean>(true);
  const [errorToast, setErrorToast] = useState<string | null>(null);
  const [focusTrigger, setFocusTrigger] = useState<number>(0);

  const clientRef = useRef<GhostWsClient | null>(null);
  const lastRunIdRef = useRef<string | null>(null);
  const rootRef = useRef<HTMLDivElement | null>(null);

  const sendEmergencyStop = useCallback((reason = 'hud_button') => {
    clientRef.current?.send({ type: 'emergency_stop', reason });
  }, []);

  // Connect to local-only WebSocket server (ws://127.0.0.1:8765/ws/hud)
  useEffect(() => {
    const client = new GhostWsClient({
      url: DEFAULT_WS_URL,
      onStatusChange: (status) => setConnection(status),
      onMessage: (msg: ServerWsMessage) => {
        if (msg.type === 'state_update') {
          if (msg.run_id && msg.run_id !== lastRunIdRef.current) {
            lastRunIdRef.current = msg.run_id;
            setTrace([]);
            setBannerDismissed(false);
          }
          setAgentState(msg);
          if (msg.config && Object.keys(msg.config).length > 0) {
            setConfig((prev) => ({ ...prev, ...msg.config }));
          }
          if (msg.active) {
            setSettingsOpen(false);
          } else if (
            msg.phase === 'COMPLETED' ||
            msg.phase === 'STOPPED' ||
            msg.phase === 'ERROR'
          ) {
            setTraceOpen(false);
            setBannerDismissed(false);
          }
          // Forward AR target highlight directly to Electron Window 2 (Click-Through Overlay)
          window.ghostAPI?.updateHighlight({ ...msg.highlight, mode: msg.mode });
          window.ghostAPI?.setAgentActive(msg.active);
        } else if (msg.type === 'trace_entry') {
          setTrace((prev) => [...prev.slice(-79), msg.entry]);
        } else if (msg.type === 'error') {
          setErrorToast(msg.message);
        }
      },
    });
    clientRef.current = client;
    client.connect();

    return () => {
      client.dispose();
      clientRef.current = null;
    };
  }, []);

  // Load quick demo scenarios once backend connects
  useEffect(() => {
    if (connection !== 'connected') return;
    let cancelled = false;
    void fetch(`${DEFAULT_API_URL}/api/scenarios`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data: { scenarios?: DemoScenario[] } | null) => {
        if (!cancelled && data?.scenarios && data.scenarios.length > 0) {
          setScenarios(data.scenarios);
        }
      })
      .catch(() => {
        // Keep built-in fallback scenarios silently
      });
    return () => {
      cancelled = true;
    };
  }, [connection]);

  // Listen to Electron global hotkeys (Esc kill switch & Alt+Space focus)
  useEffect(() => {
    const api = window.ghostAPI;
    if (!api) return;
    const unsubStop = api.onEmergencyStop((reason) => {
      sendEmergencyStop(reason);
    });
    const unsubFocus = api.onFocusInput(() => {
      setFocusTrigger((n) => n + 1);
    });
    return () => {
      unsubStop();
      unsubFocus();
    };
  }, [sendEmergencyStop]);

  // Local Esc fallback while HUD window itself holds focus during an active session
  useEffect(() => {
    if (!agentState.active) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        sendEmergencyStop('local_hotkey_esc');
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [agentState.active, sendEmergencyStop]);

  // Dynamically resize & reposition Electron Window 1 between Spotlight Bar & Dynamic Pill
  useEffect(() => {
    const api = window.ghostAPI;
    if (!api) return;

    let layout: HudLayoutMode = 'command';
    if (agentState.active) {
      if (agentState.phase === 'SAFETY_PAUSE' && agentState.safety_prompt) {
        layout = 'pill_safety';
      } else if (traceOpen) {
        layout = 'pill_trace';
      } else {
        layout = 'pill';
      }
    } else if (settingsOpen) {
      layout = 'command_settings';
    }

    const measureAndSync = () => {
      const measured = rootRef.current?.scrollHeight;
      api.setHudLayout(layout, measured ? measured + 12 : undefined);
    };

    measureAndSync();
    const timer = window.setTimeout(measureAndSync, 45);
    return () => window.clearTimeout(timer);
  }, [
    agentState.active,
    agentState.phase,
    agentState.safety_prompt,
    settingsOpen,
    traceOpen,
    bannerDismissed,
    errorToast,
    trace.length,
  ]);

  const handleStartTask = (promptOverride?: string, modeOverride?: AgentMode) => {
    const text = (promptOverride ?? prompt).trim();
    if (!text) return;
    const selectedMode = modeOverride ?? mode;
    setErrorToast(null);
    setTrace([]);
    const ok = clientRef.current?.send({
      type: 'start_task',
      prompt: text,
      mode: selectedMode,
    });
    if (!ok) {
      setErrorToast('Backend belum terhubung di 127.0.0.1:8765.');
    }
  };

  const handleSaveConfig = (patch: ConfigUpdatePayload) => {
    setErrorToast(null);
    const ok = clientRef.current?.send({ type: 'update_config', ...patch });
    if (!ok) {
      setErrorToast('Gagal menyimpan konfigurasi: backend offline.');
    }
  };

  const handleSafetyDecision = (confirmationId: string, decision: 'approve' | 'reject') => {
    clientRef.current?.send({
      type: 'safety_response',
      confirmation_id: confirmationId,
      decision,
    });
  };

  const handleCopilotAdvance = (action: 'next' | 'skip' | 'complete') => {
    clientRef.current?.send({ type: 'copilot_advance', action });
  };

  return (
    <main ref={rootRef} className="w-full min-h-0 bg-transparent">
      {agentState.active ? (
        <DynamicPill
          state={agentState}
          trace={trace}
          traceOpen={traceOpen}
          onToggleTrace={() => setTraceOpen((v) => !v)}
          onEmergencyStop={() => sendEmergencyStop('pill_stop_button')}
          onSafetyDecision={handleSafetyDecision}
          onCopilotAdvance={handleCopilotAdvance}
        />
      ) : (
        <CommandBar
          prompt={prompt}
          onPromptChange={setPrompt}
          mode={mode}
          onModeChange={setMode}
          onSubmit={handleStartTask}
          onHide={() => window.ghostAPI?.hideHud()}
          connection={connection}
          state={agentState}
          config={config}
          scenarios={scenarios}
          settingsOpen={settingsOpen}
          onToggleSettings={() => setSettingsOpen((v) => !v)}
          onSaveConfig={handleSaveConfig}
          bannerDismissed={bannerDismissed}
          onDismissBanner={() => setBannerDismissed(true)}
          errorToast={errorToast}
          onDismissError={() => setErrorToast(null)}
          focusTrigger={focusTrigger}
        />
      )}
    </main>
  );
};
