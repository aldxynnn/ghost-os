import React, { useCallback, useEffect, useRef, useState } from 'react';
import { CommandBar, type CommandDrawerTab } from '@/components/CommandBar';
import { DynamicPill } from '@/components/DynamicPill';
import { FirstRunSetup } from '@/components/FirstRunSetup';
import { applyThemeToDocument, loadSavedTheme, saveTheme } from '@/lib/themes';
import {
  DEFAULT_API_URL,
  DEFAULT_WS_URL,
  GhostWsClient,
  fetchSessions,
  fetchSkills,
  type ConnectionState,
} from '@/lib/wsClient';
import {
  FALLBACK_DEMO_SCENARIOS,
  MOCK_MODEL_ID,
  type AgentMode,
  type ConfigUpdatePayload,
  type DemoScenario,
  type HighlightPayload,
  type HudLayoutMode,
  type PublicConfig,
  type RecordingStatus,
  type ServerWsMessage,
  type SessionSummary,
  type SkillSummary,
  type StateEventMessage,
  type StepTraceEntry,
  type ThemeId,
} from '@/types/protocol';

const SETUP_STORAGE_KEY = 'ghostos:setup_v1_done';

function isFirstRunPending(): boolean {
  try {
    return window.localStorage.getItem(SETUP_STORAGE_KEY) !== '1';
  } catch {
    return false;
  }
}

function markFirstRunComplete(): void {
  try {
    window.localStorage.setItem(SETUP_STORAGE_KEY, '1');
  } catch {
    // Ignore storage quota / sandbox issues
  }
}

const EMPTY_HIGHLIGHT: HighlightPayload = {
  visible: false,
  rect: null,
  prev_rect: null,
  label: '',
  instruction: '',
  step_index: 0,
  total_steps: null,
  variant: 'active',
  target_ref: null,
  action: null,
  action_badge: '',
  action_seq: 0,
  is_skill_replay: false,
  window_title: '',
};

const EMPTY_RECORDING: RecordingStatus = {
  recording: false,
  watch_os: false,
  name: '',
  slug: '',
  description: '',
  tags: [],
  started_at: null,
  step_count: 0,
  steps: [],
};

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
  skill_slug: null,
  replan_count: 0,
  highlight: EMPTY_HIGHLIGHT,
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
    model: MOCK_MODEL_ID,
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
  const [endpoints, setEndpoints] = useState<{ wsUrl: string; apiUrl: string; port: number }>({
    wsUrl: DEFAULT_WS_URL,
    apiUrl: DEFAULT_API_URL,
    port: 8765,
  });
  const [endpointsReady, setEndpointsReady] = useState<boolean>(!window.ghostAPI?.getBackendConfig);
  const [connection, setConnection] = useState<ConnectionState>('connecting');
  const [theme, setTheme] = useState<ThemeId>(() => loadSavedTheme());
  const [agentState, setAgentState] = useState<StateEventMessage>(INITIAL_STATE);
  const [config, setConfig] = useState<Partial<PublicConfig>>(INITIAL_STATE.config);
  const [prompt, setPrompt] = useState<string>('');
  const [mode, setMode] = useState<AgentMode>('AUTO_ACT');
  const [showOnboarding, setShowOnboarding] = useState<boolean>(() => isFirstRunPending());
  const [activeDrawer, setActiveDrawer] = useState<CommandDrawerTab>('none');
  const [traceOpen, setTraceOpen] = useState<boolean>(false);
  const [interruptOpen, setInterruptOpen] = useState<boolean>(false);
  const [trace, setTrace] = useState<StepTraceEntry[]>([]);
  const [scenarios, setScenarios] = useState<DemoScenario[]>(FALLBACK_DEMO_SCENARIOS);
  const [skills, setSkills] = useState<SkillSummary[]>([]);
  const [recording, setRecording] = useState<RecordingStatus>(EMPTY_RECORDING);
  const [skillsStorageDir, setSkillsStorageDir] = useState<string>('');
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [bannerDismissed, setBannerDismissed] = useState<boolean>(true);
  const [errorToast, setErrorToast] = useState<string | null>(null);
  const [focusTrigger, setFocusTrigger] = useState<number>(0);
  const [voiceTrigger, setVoiceTrigger] = useState<number>(0);

  const clientRef = useRef<GhostWsClient | null>(null);
  const lastRunIdRef = useRef<string | null>(null);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const themeRef = useRef<ThemeId>(theme);
  const isActiveRef = useRef<boolean>(false);
  themeRef.current = theme;
  isActiveRef.current = agentState.active;

  // Apply & sync theme persistently across Window 1 (HUD) and Window 2 (AR Overlay)
  useEffect(() => {
    applyThemeToDocument(theme);
    saveTheme(theme);
    window.ghostAPI?.setTheme(theme);
  }, [theme]);

  const handleThemeChange = useCallback((next: ThemeId) => {
    setTheme(next);
  }, []);

  const refreshSkills = useCallback(() => {
    void fetchSkills(endpoints.apiUrl).then((data) => {
      if (!data) return;
      setSkills(data.skills);
      setRecording(data.recording);
      setSkillsStorageDir(data.storage_dir);
    });
  }, [endpoints.apiUrl]);

  const refreshSessions = useCallback(() => {
    void fetchSessions(endpoints.apiUrl).then((list) => {
      setSessions(list);
    });
  }, [endpoints.apiUrl]);

  const sendEmergencyStop = useCallback((reason = 'hud_button') => {
    clientRef.current?.send({ type: 'emergency_stop', reason });
  }, []);

  const handlePreviewHighlight = useCallback((payload: HighlightPayload | null) => {
    if (!payload) {
      window.ghostAPI?.updateHighlight({ ...EMPTY_HIGHLIGHT, theme: themeRef.current });
      return;
    }
    window.ghostAPI?.updateHighlight({ ...payload, theme: themeRef.current });
  }, []);

  // Resolve dynamic backend sidecar port from Electron main process (packaged .exe or dev)
  useEffect(() => {
    const query = window.ghostAPI?.getBackendConfig;
    if (!query) {
      setEndpointsReady(true);
      return;
    }
    let cancelled = false;
    void query()
      .then((info) => {
        if (!cancelled && info?.wsUrl && info?.apiUrl) {
          setEndpoints({ wsUrl: info.wsUrl, apiUrl: info.apiUrl, port: info.port || 8765 });
        }
      })
      .catch(() => {
        // Keep default 127.0.0.1:8765
      })
      .finally(() => {
        if (!cancelled) setEndpointsReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Connect to local-only WebSocket server (ws://127.0.0.1:<port>/ws/hud)
  useEffect(() => {
    if (!endpointsReady) return;
    const client = new GhostWsClient({
      url: endpoints.wsUrl,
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
            setActiveDrawer('none');
            setShowOnboarding(false);
          } else if (
            msg.phase === 'COMPLETED' ||
            msg.phase === 'STOPPED' ||
            msg.phase === 'ERROR'
          ) {
            setTraceOpen(false);
            setInterruptOpen(false);
            setBannerDismissed(false);
            refreshSessions();
            refreshSkills();
          }
          // Forward AR target highlight + Ghost Cursor telemetry + active theme to Window 2
          window.ghostAPI?.updateHighlight({
            ...msg.highlight,
            mode: msg.mode,
            theme: themeRef.current,
          });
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
  }, [endpointsReady, endpoints.wsUrl, refreshSessions, refreshSkills]);

  // Load quick demo scenarios, skills & session history once backend connects
  useEffect(() => {
    if (connection !== 'connected') return;
    let cancelled = false;
    void fetch(`${endpoints.apiUrl}/api/scenarios`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data: { scenarios?: DemoScenario[] } | null) => {
        if (!cancelled && data?.scenarios && data.scenarios.length > 0) {
          setScenarios(data.scenarios);
        }
      })
      .catch(() => {
        // Keep built-in fallback scenarios silently
      });
    refreshSkills();
    refreshSessions();
    return () => {
      cancelled = true;
    };
  }, [connection, endpoints.apiUrl, refreshSessions, refreshSkills]);

  // Poll skill recording count gently while OS click-watcher recording is active
  useEffect(() => {
    if (!recording.recording || connection !== 'connected') return;
    const timer = window.setInterval(refreshSkills, 1200);
    return () => window.clearInterval(timer);
  }, [recording.recording, connection, refreshSkills]);

  // Listen to Electron global hotkeys (Esc kill switch, Alt+Space focus, Alt+V voice)
  useEffect(() => {
    const api = window.ghostAPI;
    if (!api) return;
    const unsubStop = api.onEmergencyStop((reason) => {
      sendEmergencyStop(reason);
    });
    const unsubFocus = api.onFocusInput(() => {
      setFocusTrigger((n) => n + 1);
    });
    const unsubVoice = api.onVoiceToggle?.(() => {
      if (isActiveRef.current) {
        setInterruptOpen(true);
      } else {
        setShowOnboarding(false);
      }
      setVoiceTrigger((n) => n + 1);
    });
    return () => {
      unsubStop();
      unsubFocus();
      unsubVoice?.();
    };
  }, [sendEmergencyStop]);

  // Local Esc & Alt+V fallback while HUD window holds focus during an active session
  useEffect(() => {
    if (!agentState.active) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        sendEmergencyStop('local_hotkey_esc');
      } else if (e.key.toLowerCase() === 'v' && e.altKey) {
        e.preventDefault();
        setInterruptOpen(true);
        setVoiceTrigger((n) => n + 1);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [agentState.active, sendEmergencyStop]);

  // Compute active layout mode & track exact rendered height via ResizeObserver (100/125/150% DPI)
  const layoutMode: HudLayoutMode = agentState.active
    ? agentState.phase === 'SAFETY_PAUSE' && agentState.safety_prompt
      ? 'pill_safety'
      : traceOpen
        ? 'pill_trace'
        : interruptOpen
          ? 'pill_interrupt'
          : 'pill'
    : showOnboarding
      ? 'onboarding'
      : activeDrawer === 'settings'
        ? 'command_settings'
        : activeDrawer === 'skills'
          ? 'command_skills'
          : activeDrawer === 'history'
            ? 'command_history'
            : 'command';

  useEffect(() => {
    const api = window.ghostAPI;
    const node = rootRef.current;
    if (!api || !node) return;

    const syncBounds = () => {
      const rect = node.getBoundingClientRect();
      const natural = Math.max(node.scrollHeight, Math.ceil(rect.height));
      api.setHudLayout(layoutMode, natural > 0 ? natural + 6 : undefined);
    };

    syncBounds();
    const raf = window.requestAnimationFrame(syncBounds);
    const observer = new ResizeObserver(syncBounds);
    observer.observe(node);
    return () => {
      window.cancelAnimationFrame(raf);
      observer.disconnect();
    };
  }, [layoutMode]);

  const handleStartTask = (promptOverride?: string, modeOverride?: AgentMode) => {
    const text = (promptOverride ?? prompt).trim();
    if (!text) return;
    const selectedMode = modeOverride ?? mode;
    setErrorToast(null);
    setTrace([]);
    handlePreviewHighlight(null);
    const ok = clientRef.current?.send({
      type: 'start_task',
      prompt: text,
      mode: selectedMode,
    });
    if (!ok) {
      setErrorToast(`Backend belum terhubung di 127.0.0.1:${endpoints.port}.`);
    }
  };

  const handleReplan = (instruction: string, source: 'voice' | 'text') => {
    const cleaned = instruction.trim();
    if (!cleaned) return;
    const ok = clientRef.current?.send({
      type: 'replan_task',
      instruction: cleaned,
      source,
    });
    if (!ok) {
      void fetch(`${endpoints.apiUrl}/api/replan`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instruction: cleaned, source }),
      }).catch(() => {
        setErrorToast('Gagal mengirim mid-flight replan: backend offline.');
      });
    }
  };

  const handleSaveConfig = (patch: ConfigUpdatePayload) => {
    setErrorToast(null);
    const ok = clientRef.current?.send({ type: 'update_config', ...patch });
    if (!ok) {
      void fetch(`${endpoints.apiUrl}/api/config`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch),
      }).catch(() => {
        setErrorToast('Gagal menyimpan konfigurasi: backend offline.');
      });
    }
  };

  const handleCompleteOnboarding = (patch: ConfigUpdatePayload) => {
    markFirstRunComplete();
    setShowOnboarding(false);
    setActiveDrawer('none');
    handleSaveConfig(patch);
    setFocusTrigger((n) => n + 1);
  };

  const handleSkipOnboarding = () => {
    markFirstRunComplete();
    setShowOnboarding(false);
    setFocusTrigger((n) => n + 1);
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
          interruptOpen={interruptOpen}
          onToggleInterrupt={() => setInterruptOpen((v) => !v)}
          onReplan={handleReplan}
          onEmergencyStop={() => sendEmergencyStop('pill_stop_button')}
          onSafetyDecision={handleSafetyDecision}
          onCopilotAdvance={handleCopilotAdvance}
          voiceTrigger={voiceTrigger}
        />
      ) : showOnboarding ? (
        <FirstRunSetup
          apiUrl={endpoints.apiUrl}
          backendConnected={connection === 'connected'}
          onComplete={handleCompleteOnboarding}
          onSkip={handleSkipOnboarding}
        />
      ) : (
        <CommandBar
          apiUrl={endpoints.apiUrl}
          portLabel={`127.0.0.1:${endpoints.port}`}
          theme={theme}
          onThemeChange={handleThemeChange}
          prompt={prompt}
          onPromptChange={setPrompt}
          mode={mode}
          onModeChange={setMode}
          onSubmit={handleStartTask}
          onHide={() => {
            handlePreviewHighlight(null);
            window.ghostAPI?.hideHud();
          }}
          connection={connection}
          state={agentState}
          config={config}
          scenarios={scenarios}
          skills={skills}
          recording={recording}
          skillsStorageDir={skillsStorageDir}
          onRefreshSkills={refreshSkills}
          sessions={sessions}
          onRefreshSessions={refreshSessions}
          onPreviewHighlight={handlePreviewHighlight}
          activeDrawer={activeDrawer}
          onDrawerChange={(tab) => {
            if (tab !== 'history') handlePreviewHighlight(null);
            if (tab === 'skills') refreshSkills();
            if (tab === 'history') refreshSessions();
            setActiveDrawer(tab);
          }}
          onOpenQuickSetup={() => {
            setActiveDrawer('none');
            setShowOnboarding(true);
          }}
          onSaveConfig={handleSaveConfig}
          bannerDismissed={bannerDismissed}
          onDismissBanner={() => setBannerDismissed(true)}
          errorToast={errorToast}
          onDismissError={() => setErrorToast(null)}
          focusTrigger={focusTrigger}
          voiceTrigger={voiceTrigger}
        />
      )}
    </main>
  );
};
