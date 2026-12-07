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
  sanitizeModelForProvider,
  type AgentMode,
  type ConfigUpdatePayload,
  type DemoScenario,
  type PublicConfig,
  type StateEventMessage,
} from '@/types/protocol';

interface CommandBarProps {
  apiUrl: string;
  portLabel: string;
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
  onOpenQuickSetup: () => void;
  onSaveConfig: (patch: ConfigUpdatePayload) => void;
  bannerDismissed: boolean;
  onDismissBanner: () => void;
  errorToast: string | null;
  onDismissError: () => void;
  focusTrigger: number;
}

export const CommandBar: React.FC<CommandBarProps> = ({
  apiUrl,
  portLabel,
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
  onOpenQuickSetup,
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
  const activeModelLabel = sanitizeModelForProvider(providerKey, config.model);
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
      <div className="obsidian-shell rounded-[12px] overflow-hidden flex flex-col max-h-[calc(100vh-20px)]">
        {/* Top ultra-thin ice-cyan precision registration hairline */}
        <div className="h-[1.5px] w-full bg-obsidian-800 shrink-0">
          <div className="h-full w-32 bg-cyanice" />
        </div>

        {/* Top instrument header strip (draggable) */}
        <header className="hud-drag flex items-center justify-between gap-2 px-4 py-2.5 border-b border-obsidian-700/90 bg-obsidian-950 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <GhostMark className="w-5 h-5 shrink-0" />
            <span className="text-[11.5px] font-semibold tracking-[0.18em] text-ink-primary uppercase shrink-0">
              GhostOS
            </span>
            <span className="h-3 w-px bg-obsidian-700 shrink-0" />
            <span className="inline-flex items-center gap-1.5 text-[10px] font-mono text-ink-secondary truncate">
              <span
                className={[
                  'h-1.5 w-1.5 rounded-full shrink-0',
                  connection === 'connected'
                    ? 'bg-verified'
                    : connection === 'connecting'
                      ? 'bg-amberwarn animate-pulse-subtle'
                      : 'bg-crimsonstop',
                ].join(' ')}
              />
              <span className="truncate">
                {connection === 'connected'
                  ? portLabel
                  : connection === 'connecting'
                    ? 'Connecting…'
                    : 'Backend Offline'}
              </span>
            </span>
          </div>

          <div className="hud-no-drag flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={onToggleSettings}
              title={`${providerMeta.label} · ${activeModelLabel}`}
              className={[
                'inline-flex items-center gap-1.5 rounded-[6px] px-2 py-1 text-[10px] font-mono tracking-[0.02em] border transition-colors max-w-[215px]',
                settingsOpen
                  ? 'bg-obsidian-800 border-cyanice/65 text-cyanice'
                  : 'bg-obsidian-900 border-obsidian-700 text-ink-secondary hover:text-ink-primary hover:border-obsidian-600',
              ].join(' ')}
            >
              <span className="uppercase font-semibold shrink-0">{providerMeta.label}</span>
              <span className="text-ink-muted shrink-0">·</span>
              <span className="text-ink-secondary truncate">{activeModelLabel}</span>
            </button>

            <button
              type="button"
              onClick={onToggleSettings}
              title="Settings (BYOK / Ollama Lokal / Mock AI)"
              aria-expanded={settingsOpen}
              className={[
                'inline-flex h-7 w-7 items-center justify-center rounded-[6px] border transition-colors shrink-0',
                settingsOpen
                  ? 'bg-obsidian-800 border-cyanice/65 text-cyanice'
                  : 'bg-obsidian-900 border-obsidian-700 text-ink-secondary hover:text-ink-primary hover:border-obsidian-600',
              ].join(' ')}
            >
              <Settings className="w-3.5 h-3.5" strokeWidth={1.85} />
            </button>
          </div>
        </header>

        {/* Scrollable body (keeps header + footer pinned at 125% / 150% DPI scaling) */}
        <div className="stealth-scroll overflow-y-auto min-h-0">
          {/* Primary Spotlight / Raycast Command Input */}
          <div className="px-4 py-4 bg-obsidian-950">
            <div className="flex items-center gap-2.5">
              <ChevronRight className="w-5 h-5 text-cyanice shrink-0" strokeWidth={2.4} />
              <input
                ref={inputRef}
                type="text"
                value={prompt}
                onChange={(e) => onPromptChange(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={
                  mode === 'AUTO_ACT'
                    ? 'Perintahkan GhostOS beroperasi otonom di Windows…'
                    : 'Tanyakan panduan Co-Pilot AR tanpa klik otomatis…'
                }
                className="hud-no-drag flex-1 min-w-0 bg-transparent text-[15px] font-normal text-ink-primary placeholder:text-ink-muted focus:outline-none tracking-[-0.012em]"
              />
              <button
                type="button"
                disabled={!prompt.trim() || !isConnected}
                onClick={() => onSubmit()}
                className="hud-no-drag inline-flex items-center gap-1.5 rounded-[6px] px-3 py-1.5 text-[11.5px] font-semibold bg-cyanice text-obsidian-950 hover:bg-cyanice-bright transition-colors disabled:opacity-35 disabled:cursor-not-allowed shrink-0"
              >
                <span>{mode === 'AUTO_ACT' ? 'Jalankan' : 'Pandu'}</span>
                <ArrowRight className="w-3.5 h-3.5" strokeWidth={2.4} />
              </button>
            </div>

            <div className="mt-3.5 flex items-center justify-between gap-3">
              <ModeSwitch mode={mode} onChange={onModeChange} />
              <span className="text-[10.5px] font-mono text-ink-muted truncate min-w-0">
                {mode === 'AUTO_ACT'
                  ? 'Observe → 0-Tok Local → Plan → Safety → Act → Verify'
                  : 'Click-through AR overlay · 0 auto-clicks'}
              </span>
            </div>
          </div>

          {/* Transient error banner */}
          {errorToast && (
            <div className="mx-4 mb-3 flex items-center justify-between gap-2 rounded-[6px] bg-crimsonstop-soft border border-crimsonstop/50 px-3 py-1.5 text-[11px] text-crimsonstop animate-card-reveal">
              <div className="flex items-center gap-2 min-w-0">
                <OctagonAlert className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">{errorToast}</span>
              </div>
              <button
                type="button"
                onClick={onDismissError}
                className="p-0.5 hover:text-white transition-colors shrink-0"
              >
                <X className="w-3 h-3" />
              </button>
            </div>
          )}

          {/* Recent run completion status strip */}
          {showLastRunBanner && (
            <div
              className={[
                'mx-4 mb-3 flex items-center justify-between gap-2 rounded-[6px] px-3 py-2 border text-[11px] animate-card-reveal',
                state.phase === 'COMPLETED'
                  ? 'bg-verified-soft border-verified/40 text-ink-primary'
                  : state.phase === 'STOPPED'
                    ? 'bg-obsidian-900 border-obsidian-600 text-ink-secondary'
                    : 'bg-crimsonstop-soft border-crimsonstop/50 text-crimsonstop',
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
                    ? ` · -${state.metrics.tokens_saved_estimate}t`
                    : ''}
                </span>
              </div>
              <button
                type="button"
                onClick={onDismissBanner}
                className="p-0.5 text-ink-muted hover:text-ink-primary transition-colors shrink-0"
              >
                <X className="w-3 h-3" />
              </button>
            </div>
          )}

          {/* Quick Demo Scenarios Rail (1-click instant testing) */}
          {!settingsOpen && (
            <div className="border-t border-obsidian-700/90 bg-obsidian-900/80 px-4 py-3">
              <div className="flex items-center justify-between gap-2 mb-2">
                <span className="inline-flex items-center gap-1.5 text-[9.5px] font-mono font-semibold uppercase tracking-[0.13em] text-ink-muted">
                  <Terminal className="w-3 h-3" />
                  Quick Presets
                </span>
                <span className="text-[9.5px] font-mono text-ink-muted truncate">
                  {providerKey === 'mock' ? (
                    <span className="text-cyanice">Offline Mock · 0 API Quota</span>
                  ) : providerKey === 'ollama' ? (
                    <span className="text-verified">Ollama Lokal · {activeModelLabel}</span>
                  ) : (
                    <span>
                      {providerMeta.label} · {activeModelLabel}
                    </span>
                  )}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                {scenarios.slice(0, 4).map((sc) => {
                  const isSafetyTag =
                    sc.tag.toLowerCase().includes('safety') ||
                    sc.tag.toLowerCase().includes('shell');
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
                      className="hud-no-drag group flex items-center justify-between gap-2 rounded-[7px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-2 text-left hover:border-cyanice/55 hover:bg-obsidian-925 transition-all duration-150 disabled:opacity-45 disabled:cursor-not-allowed min-w-0"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="text-[11.5px] font-medium text-ink-primary group-hover:text-cyanice transition-colors truncate">
                          {sc.title}
                        </div>
                        <div className="text-[10px] text-ink-muted truncate mt-0.5 leading-snug">
                          {sc.prompt}
                        </div>
                      </div>
                      <span
                        className={[
                          'shrink-0 rounded-[4px] px-1.5 py-[2px] text-[8.5px] font-mono font-medium uppercase tracking-[0.04em] border whitespace-nowrap',
                          isSafetyTag
                            ? 'bg-amberwarn-soft text-amberwarn border-amberwarn/40'
                            : sc.mode === 'COPILOT_AR'
                              ? 'bg-cyanice-soft text-cyanice border-cyanice/40'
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
              apiUrl={apiUrl}
              config={config}
              onSave={onSaveConfig}
              onClose={onToggleSettings}
              onOpenQuickSetup={onOpenQuickSetup}
              disabled={state.active}
            />
          )}
        </div>

        {/* Minimal Footer Keycap Hints (pinned) */}
        <footer className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 bg-obsidian-950 border-t border-obsidian-700/90 text-[10px] text-ink-muted shrink-0">
          <div className="flex items-center gap-3">
            <span className="inline-flex items-center gap-1 whitespace-nowrap">
              <span className="keycap">Alt</span>
              <span className="keycap">Space</span>
              <span className="ml-0.5">Toggle</span>
            </span>
            <span className="inline-flex items-center gap-1 whitespace-nowrap">
              <span className="keycap">Tab</span>
              <span className="ml-0.5">Mode</span>
            </span>
            <span className="inline-flex items-center gap-1 whitespace-nowrap">
              <span className="keycap">Enter</span>
              <span className="ml-0.5">Run</span>
            </span>
          </div>
          <span className="inline-flex items-center gap-1 whitespace-nowrap">
            <span className="keycap">Esc</span>
            <span className="ml-0.5">{settingsOpen ? 'Close' : 'Hide / Kill Switch'}</span>
          </span>
        </footer>
      </div>
    </div>
  );
};
