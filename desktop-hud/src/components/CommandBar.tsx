import React, { useEffect, useRef } from 'react';
import {
  ArrowRight,
  CheckCircle2,
  ChevronRight,
  OctagonAlert,
  Settings,
  ShieldAlert,
  Terminal,
  X,
} from 'lucide-react';
import { GhostMark } from '@/components/GhostMark';
import { ModeSwitch } from '@/components/ModeSwitch';
import { SettingsPanel } from '@/components/SettingsPanel';
import type { ConnectionState } from '@/lib/wsClient';
import {
  PROVIDER_DEFAULTS,
  type AgentMode,
  type ConfigUpdatePayload,
  type DemoScenario,
  type PublicConfig,
  type StateEventMessage,
} from '@/types/protocol';

interface CommandBarProps {
  prompt: string;
  onPromptChange: (value: string) => void;
  mode: AgentMode;
  onModeChange: (mode: AgentMode) => void;
  onSubmit: (promptText?: string, overrideMode?: AgentMode) => void;
  onHide: () => void;
  connection: ConnectionState;
  state: StateEventMessage;
  config: Partial<PublicConfig>;
  scenarios: DemoScenario[];
  settingsOpen: boolean;
  onToggleSettings: () => void;
  onSaveConfig: (patch: ConfigUpdatePayload) => void;
  bannerDismissed: boolean;
  onDismissBanner: () => void;
  errorToast: string | null;
  onDismissError: () => void;
  focusTrigger: number;
}

export const CommandBar: React.FC<CommandBarProps> = ({
  prompt,
  onPromptChange,
  mode,
  onModeChange,
  onSubmit,
  onHide,
  connection,
  state,
  config,
  scenarios,
  settingsOpen,
  onToggleSettings,
  onSaveConfig,
  bannerDismissed,
  onDismissBanner,
  errorToast,
  onDismissError,
  focusTrigger,
}) => {
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    inputRef.current?.focus();
  }, [focusTrigger]);

  const providerKey = config.provider ?? 'mock';
  const providerMeta = PROVIDER_DEFAULTS[providerKey];
  const isConnected = connection === 'connected';

  const showLastRunBanner =
    !bannerDismissed &&
    !state.active &&
    (state.phase === 'COMPLETED' || state.phase === 'STOPPED' || state.phase === 'ERROR');

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (prompt.trim() && isConnected) {
        onSubmit();
      }
    } else if (e.key === 'Tab') {
      e.preventDefault();
      onModeChange(mode === 'AUTO_ACT' ? 'COPILOT_AR' : 'AUTO_ACT');
    } else if (e.key === 'Escape') {
      e.preventDefault();
      if (settingsOpen) {
        onToggleSettings();
      } else {
        onHide();
      }
    }
  };

  return (
    <div className="w-full p-2.5 animate-panel-in">
      <div className="obsidian-shell rounded-[12px] overflow-hidden">
        {/* Top instrument header strip (draggable) */}
        <header className="hud-drag flex items-center justify-between px-4 py-2.5 border-b border-obsidian-700/80 bg-obsidian-950">
          <div className="flex items-center gap-2.5">
            <GhostMark className="w-5 h-5" />
            <span className="text-[11.5px] font-semibold tracking-[0.18em] text-ink-primary uppercase">
              GhostOS
            </span>
            <span className="h-3 w-px bg-obsidian-700" />
            <span className="inline-flex items-center gap-1.5 text-[10px] font-mono text-ink-secondary">
              <span
                className={[
                  'h-1.5 w-1.5 rounded-full',
                  connection === 'connected'
                    ? 'bg-verified'
                    : connection === 'connecting'
                      ? 'bg-amberwarn animate-pulse-subtle'
                      : 'bg-crimsonstop',
                ].join(' ')}
              />
              {connection === 'connected'
                ? '127.0.0.1:8765'
                : connection === 'connecting'
                  ? 'Connecting…'
                  : 'Backend Offline'}
            </span>
          </div>

          <div className="hud-no-drag flex items-center gap-1.5">
            <button
              type="button"
              onClick={onToggleSettings}
              className={[
                'inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[10px] font-mono uppercase tracking-wider border transition-colors',
                settingsOpen
                  ? 'bg-obsidian-800 border-cyanice/60 text-cyanice'
                  : 'bg-obsidian-900 border-obsidian-700 text-ink-secondary hover:text-ink-primary hover:border-obsidian-600',
              ].join(' ')}
            >
              <span>{providerMeta.label}</span>
              <span className="text-ink-muted">·</span>
              <span className="text-ink-muted max-w-[110px] truncate">
                {config.model ?? providerMeta.model}
              </span>
            </button>

            <button
              type="button"
              onClick={onToggleSettings}
              title="Settings (BYOK / Ollama / Mock AI)"
              className={[
                'inline-flex h-7 w-7 items-center justify-center rounded-md border transition-colors',
                settingsOpen
                  ? 'bg-obsidian-800 border-cyanice/60 text-cyanice'
                  : 'bg-obsidian-900 border-obsidian-700 text-ink-secondary hover:text-ink-primary hover:border-obsidian-600',
              ].join(' ')}
            >
              <Settings className="w-3.5 h-3.5" strokeWidth={1.8} />
            </button>
          </div>
        </header>

        {/* Primary Spotlight / Raycast Command Input */}
        <div className="px-4 py-4 bg-obsidian-950">
          <div className="flex items-center gap-3">
            <ChevronRight className="w-5 h-5 text-cyanice shrink-0" strokeWidth={2.4} />
            <input
              ref={inputRef}
              type="text"
              value={prompt}
              onChange={(e) => onPromptChange(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={
                mode === 'AUTO_ACT'
                  ? 'Perintahkan GhostOS untuk beroperasi otonom di Windows…'
                  : 'Tanyakan panduan Co-Pilot AR tanpa klik otomatis…'
              }
              className="hud-no-drag flex-1 bg-transparent text-[15px] font-normal text-ink-primary placeholder:text-ink-muted focus:outline-none tracking-[-0.01em]"
            />
            <button
              type="button"
              disabled={!prompt.trim() || !isConnected}
              onClick={() => onSubmit()}
              className="hud-no-drag inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[11.5px] font-semibold bg-cyanice text-obsidian-950 hover:bg-sky-300 transition-colors disabled:opacity-35 disabled:cursor-not-allowed shrink-0"
            >
              <span>{mode === 'AUTO_ACT' ? 'Jalankan' : 'Pandu'}</span>
              <ArrowRight className="w-3.5 h-3.5" strokeWidth={2.4} />
            </button>
          </div>

          <div className="mt-3.5 flex items-center justify-between gap-3">
            <ModeSwitch mode={mode} onChange={onModeChange} />
            <span className="text-[11px] text-ink-muted truncate">
              {mode === 'AUTO_ACT'
                ? 'Loop: Observe → Fast Local (0-tok) → Plan → Safety Gate → Act → Verify'
                : 'Overlay AR presisi · nol klik otomatis · panduan langkah demi langkah'}
            </span>
          </div>
        </div>

        {/* Transient error banner */}
        {errorToast && (
          <div className="mx-4 mb-3 flex items-center justify-between gap-2 rounded-md bg-crimsonstop-soft border border-crimsonstop/45 px-3 py-1.5 text-[11px] text-crimsonstop">
            <div className="flex items-center gap-2 min-w-0">
              <OctagonAlert className="w-3.5 h-3.5 shrink-0" />
              <span className="truncate">{errorToast}</span>
            </div>
            <button
              type="button"
              onClick={onDismissError}
              className="p-0.5 hover:text-white transition-colors"
            >
              <X className="w-3 h-3" />
            </button>
          </div>
        )}

        {/* Recent run completion status strip */}
        {showLastRunBanner && (
          <div
            className={[
              'mx-4 mb-3 flex items-center justify-between gap-2 rounded-md px-3 py-2 border text-[11px]',
              state.phase === 'COMPLETED'
                ? 'bg-verified-soft border-verified/35 text-ink-primary'
                : state.phase === 'STOPPED'
                  ? 'bg-obsidian-900 border-obsidian-600 text-ink-secondary'
                  : 'bg-crimsonstop-soft border-crimsonstop/45 text-crimsonstop',
            ].join(' ')}
          >
            <div className="flex items-center gap-2 min-w-0">
              {state.phase === 'COMPLETED' ? (
                <CheckCircle2 className="w-3.5 h-3.5 text-verified shrink-0" />
              ) : state.phase === 'STOPPED' ? (
                <ShieldAlert className="w-3.5 h-3.5 text-amberwarn shrink-0" />
              ) : (
                <OctagonAlert className="w-3.5 h-3.5 text-crimsonstop shrink-0" />
              )}
              <span className="truncate">{state.status_text}</span>
              <span className="shrink-0 font-mono text-[10px] tabular-nums text-ink-muted">
                · {state.metrics.total_steps} step
                {state.metrics.tokens_saved_estimate > 0
                  ? ` · -${state.metrics.tokens_saved_estimate}t saved`
                  : ''}
              </span>
            </div>
            <button
              type="button"
              onClick={onDismissBanner}
              className="p-0.5 text-ink-muted hover:text-ink-primary transition-colors"
            >
              <X className="w-3 h-3" />
            </button>
          </div>
        )}

        {/* Quick Demo Scenarios Rail (1-click instant testing) */}
        {!settingsOpen && (
          <div className="border-t border-obsidian-700/80 bg-obsidian-900/75 px-4 py-3">
            <div className="flex items-center justify-between mb-2">
              <span className="inline-flex items-center gap-1.5 text-[10px] font-mono uppercase tracking-[0.12em] text-ink-muted">
                <Terminal className="w-3 h-3" />
                Quick Presets
              </span>
              {providerKey === 'mock' && (
                <span className="text-[9.5px] font-mono text-cyanice">
                  Offline Mock · 0 API Quota
                </span>
              )}
            </div>

            <div className="grid grid-cols-2 gap-1.5">
              {scenarios.slice(0, 4).map((sc) => {
                const isSafetyTag = sc.tag.toLowerCase().includes('safety') || sc.tag.toLowerCase().includes('shell');
                return (
                  <button
                    key={sc.id}
                    type="button"
                    disabled={!isConnected}
                    onClick={() => {
                      onModeChange(sc.mode);
                      onPromptChange(sc.prompt);
                      onSubmit(sc.prompt, sc.mode);
                    }}
                    className="hud-no-drag group flex items-center justify-between gap-2 rounded-md bg-obsidian-950 border border-obsidian-700 px-2.5 py-2 text-left hover:border-cyanice/50 transition-colors disabled:opacity-45 disabled:cursor-not-allowed"
                  >
                    <div className="min-w-0">
                      <div className="text-[11.5px] font-medium text-ink-primary group-hover:text-cyanice transition-colors truncate">
                        {sc.title}
                      </div>
                      <div className="text-[10px] text-ink-muted truncate mt-0.5">{sc.prompt}</div>
                    </div>
                    <span
                      className={[
                        'shrink-0 rounded px-1.5 py-0.5 text-[9px] font-mono uppercase border',
                        isSafetyTag
                          ? 'bg-amberwarn-soft text-amberwarn border-amberwarn/35'
                          : sc.mode === 'COPILOT_AR'
                            ? 'bg-cyanice-soft text-cyanice border-cyanice/35'
                            : 'bg-obsidian-900 text-ink-secondary border-obsidian-700',
                      ].join(' ')}
                    >
                      {sc.tag}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* Inline Expandable Settings Drawer */}
        {settingsOpen && (
          <SettingsPanel
            config={config}
            onSave={onSaveConfig}
            onClose={onToggleSettings}
            disabled={state.active}
          />
        )}

        {/* Minimal Footer Keycap Hints */}
        <footer className="flex items-center justify-between px-4 py-2 bg-obsidian-950 border-t border-obsidian-700/80 text-[10px] text-ink-muted">
          <div className="flex items-center gap-3">
            <span className="inline-flex items-center gap-1">
              <span className="keycap">Alt</span>
              <span className="keycap">Space</span>
              <span className="ml-0.5">Toggle</span>
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="keycap">Tab</span>
              <span className="ml-0.5">Mode</span>
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="keycap">Enter</span>
              <span className="ml-0.5">Run</span>
            </span>
          </div>
          <span className="inline-flex items-center gap-1">
            <span className="keycap">Esc</span>
            <span className="ml-0.5">{settingsOpen ? 'Close' : 'Hide / Kill Switch'}</span>
          </span>
        </footer>
      </div>
    </div>
  );
};
