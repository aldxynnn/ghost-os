import React, { useEffect, useMemo, useRef } from 'react';
import {
  ArrowRight,
  Bookmark,
  CheckCircle2,
  ChevronRight,
  History,
  Mic,
  MicOff,
  OctagonAlert,
  Play,
  Settings,
  ShieldAlert,
  Smartphone,
  Terminal,
  X,
} from 'lucide-react';
import { AndroidMeshPanel } from '@/components/AndroidMeshPanel';
import { GhostMark } from '@/components/GhostMark';
import { MeshHandoffBanner } from '@/components/MeshHandoffBanner';
import { ModeSwitch } from '@/components/ModeSwitch';
import { RemoteSafetyGateCard } from '@/components/RemoteSafetyGateCard';
import { SettingsPanel } from '@/components/SettingsPanel';
import { SkillsDrawer } from '@/components/SkillsDrawer';
import { TimeTravelDrawer } from '@/components/TimeTravelDrawer';
import { useVoiceCommand } from '@/lib/useVoiceCommand';
import type { ConnectionState } from '@/lib/wsClient';
import {
  PROVIDER_DEFAULTS,
  sanitizeModelForProvider,
  type AgentMode,
  type ConfigUpdatePayload,
  type DemoScenario,
  type HighlightPayload,
  type MeshStatusPayload,
  type OllamaConnectionTestResponse,
  type PublicConfig,
  type RecordingStatus,
  type SessionRecord,
  type SessionSummary,
  type SkillDefinition,
  type SkillSummary,
  type StateEventMessage,
  type ThemeId,
} from '@/types/protocol';

export type CommandDrawerTab = 'none' | 'settings' | 'skills' | 'history' | 'mesh';

interface CommandBarProps {
  apiUrl: string;
  backendPort: number;
  portLabel: string;
  theme: ThemeId;
  onThemeChange: (theme: ThemeId) => void;
  prompt: string;
  onPromptChange: (value: string) => void;
  mode: AgentMode;
  onModeChange: (mode: AgentMode) => void;
  onSubmit: (promptText?: string, overrideMode?: AgentMode) => void;
  onHide: () => void;
  connection: ConnectionState;
  state: StateEventMessage;
  config: Partial<PublicConfig>;
  mesh: MeshStatusPayload;
  onMeshUpdated: (next: MeshStatusPayload) => void;
  onRefreshMesh: () => void;
  onMeshSafetyDecision: (decision: 'approve' | 'reject', confirmationId?: string) => void;
  scenarios: DemoScenario[];
  skills: SkillSummary[];
  recording: RecordingStatus;
  skillsStorageDir: string;
  onRefreshSkills: () => void;
  sessions: SessionSummary[];
  onRefreshSessions: () => void;
  onPreviewHighlight: (payload: HighlightPayload | null) => void;
  activeDrawer: CommandDrawerTab;
  onDrawerChange: (tab: CommandDrawerTab) => void;
  onOpenQuickSetup: () => void;
  onSaveConfig: (patch: ConfigUpdatePayload) => void;
  bannerDismissed: boolean;
  onDismissBanner: () => void;
  errorToast: string | null;
  onDismissError: () => void;
  focusTrigger: number;
  voiceTrigger: number;
  initialDiagnostic?: OllamaConnectionTestResponse | null;
  initialExpandedSkill?: SkillDefinition | null;
  initialSessionRecord?: SessionRecord | null;
}

export const CommandBar: React.FC<CommandBarProps> = ({
  apiUrl,
  backendPort,
  portLabel,
  theme,
  onThemeChange,
  prompt,
  onPromptChange,
  mode,
  onModeChange,
  onSubmit,
  onHide,
  connection,
  state,
  config,
  mesh,
  onMeshUpdated,
  onRefreshMesh,
  onMeshSafetyDecision,
  scenarios,
  skills,
  recording,
  skillsStorageDir,
  onRefreshSkills,
  sessions,
  onRefreshSessions,
  onPreviewHighlight,
  activeDrawer,
  onDrawerChange,
  onOpenQuickSetup,
  onSaveConfig,
  bannerDismissed,
  onDismissBanner,
  errorToast,
  onDismissError,
  focusTrigger,
  voiceTrigger,
  initialDiagnostic,
  initialExpandedSkill,
  initialSessionRecord,
}) => {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const lastVoiceTriggerRef = useRef<number>(voiceTrigger);

  const voice = useVoiceCommand({
    lang: 'id-ID',
    onInterim: (text) => onPromptChange(text),
    onFinal: (text) => {
      onPromptChange(text);
      inputRef.current?.focus();
    },
  });

  useEffect(() => {
    inputRef.current?.focus();
  }, [focusTrigger]);

  // Respond to global Alt+V hotkey when idle
  useEffect(() => {
    if (voiceTrigger !== lastVoiceTriggerRef.current) {
      lastVoiceTriggerRef.current = voiceTrigger;
      inputRef.current?.focus();
      voice.toggle();
    }
  }, [voiceTrigger, voice]);

  // Stop listening cleanly when hidden/unmounted or drawer switched
  const providerKey = config.provider ?? 'mock';
  const providerMeta = PROVIDER_DEFAULTS[providerKey];
  const activeModelLabel = sanitizeModelForProvider(providerKey, config.model);
  const isConnected = connection === 'connected';
  const settingsOpen = activeDrawer === 'settings';
  const skillsOpen = activeDrawer === 'skills';
  const historyOpen = activeDrawer === 'history';
  const meshOpen = activeDrawer === 'mesh';
  const meshSkillCount = mesh.available_skills.length;
  const meshStatusLabel = mesh.connected
    ? `Android Mesh: Online (${mesh.device_model || 'Android'} • ${meshSkillCount} ${meshSkillCount === 1 ? 'Skill' : 'Skills'})`
    : 'Android Mesh: Offline';

  const toggleDrawer = (tab: Exclude<CommandDrawerTab, 'none'>) => {
    onDrawerChange(activeDrawer === tab ? 'none' : tab);
  };

  const slashQuery = useMemo(() => {
    const trimmed = prompt.trimStart();
    if (!trimmed.startsWith('/') || trimmed.startsWith('//')) return null;
    const token = trimmed.slice(1).split(/\s+/)[0]?.toLowerCase() ?? '';
    return token;
  }, [prompt]);

  const showMeshSlashHint =
    slashQuery !== null && (slashQuery === '' || 'mesh'.startsWith(slashQuery));

  const matchingSkills = useMemo(() => {
    if (slashQuery === null) return [];
    if (!slashQuery) return skills.slice(0, 6);
    return skills
      .filter(
        (s) =>
          s.slug.includes(slashQuery) ||
          s.name.toLowerCase().includes(slashQuery) ||
          s.tags.some((t) => t.includes(slashQuery))
      )
      .slice(0, 6);
  }, [slashQuery, skills]);

  const showLastRunBanner =
    !bannerDismissed &&
    !state.active &&
    (state.phase === 'COMPLETED' || state.phase === 'STOPPED' || state.phase === 'ERROR');

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (voice.listening) voice.stop();
      if (prompt.trim() && isConnected) {
        onSubmit();
      }
    } else if (e.key === 'Tab') {
      e.preventDefault();
      if (slashQuery !== null && !prompt.includes(' ')) {
        if (slashQuery && 'mesh'.startsWith(slashQuery)) {
          onPromptChange('/mesh ');
          return;
        }
        if (matchingSkills.length > 0) {
          onPromptChange(`/${matchingSkills[0].slug} `);
          return;
        }
      }
      onModeChange(mode === 'AUTO_ACT' ? 'COPILOT_AR' : 'AUTO_ACT');
    } else if (e.key === 'v' && e.altKey) {
      e.preventDefault();
      voice.toggle();
    } else if (e.key === 'Escape') {
      e.preventDefault();
      if (voice.listening) {
        voice.stop();
      } else if (activeDrawer !== 'none') {
        onPreviewHighlight(null);
        onDrawerChange('none');
      } else {
        onHide();
      }
    }
  };

  const handleRunSkill = (slug: string) => {
    const cmd = `/${slug}`;
    onPromptChange(cmd);
    onDrawerChange('none');
    onSubmit(cmd, mode);
  };

  return (
    <div className="w-full p-2.5 animate-panel-in">
      <div className="obsidian-shell rounded-[12px] overflow-hidden flex flex-col max-h-[calc(100vh-20px)]">
        {/* Top ultra-thin precision registration hairline (dual-segment on Carbon Motorsport) */}
        <div className="h-[2px] w-full bg-obsidian-800 flex shrink-0">
          <div className="h-full w-32 bg-cyanice" />
          <div className="h-full w-9 bg-secondaryaccent" />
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
            {recording.recording && (
              <button
                type="button"
                onClick={() => onDrawerChange('skills')}
                className="hud-no-drag inline-flex items-center gap-1 rounded px-1.5 py-[1px] text-[9px] font-mono font-semibold uppercase bg-crimsonstop-soft text-crimsonstop border border-crimsonstop/55 shrink-0"
              >
                <span className="h-1.5 w-1.5 rounded-full bg-crimsonstop animate-pulse-subtle" />
                REC {recording.step_count}
              </button>
            )}
          </div>

          <div className="hud-no-drag flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={() => toggleDrawer('settings')}
              title={`${providerMeta.label} · ${activeModelLabel}`}
              className={[
                'hidden sm:inline-flex items-center gap-1.5 rounded-[6px] px-2 py-1 text-[10px] font-mono tracking-[0.02em] border transition-colors max-w-[188px]',
                settingsOpen
                  ? 'bg-obsidian-800 border-cyanice text-cyanice-text'
                  : 'bg-obsidian-900 border-obsidian-700 text-ink-secondary hover:text-ink-primary hover:border-obsidian-600',
              ].join(' ')}
            >
              <span className="uppercase font-semibold shrink-0">{providerMeta.label}</span>
              <span className="text-ink-muted shrink-0">·</span>
              <span className="text-ink-secondary truncate">{activeModelLabel}</span>
            </button>

            <button
              type="button"
              onClick={() => toggleDrawer('mesh')}
              title={meshStatusLabel}
              aria-expanded={meshOpen}
              className={[
                'relative inline-flex h-7 items-center gap-1 rounded-[6px] px-2 border text-[10px] font-mono transition-colors shrink-0',
                meshOpen
                  ? 'bg-obsidian-800 border-cyanice text-cyanice-text'
                  : mesh.connected
                    ? 'bg-verified-soft border-verified/45 text-verified'
                    : 'bg-obsidian-900 border-obsidian-700 text-ink-secondary hover:text-ink-primary hover:border-obsidian-600',
              ].join(' ')}
            >
              <Smartphone className="w-3.5 h-3.5" strokeWidth={1.85} />
              <span className="hidden md:inline">Mesh</span>
              <span
                className={[
                  'h-1.5 w-1.5 rounded-full shrink-0',
                  mesh.connected ? 'bg-verified' : 'bg-ink-muted',
                ].join(' ')}
              />
            </button>

            <button
              type="button"
              onClick={() => toggleDrawer('skills')}
              title="Semantic Skill Recorder & /skill Library"
              aria-expanded={skillsOpen}
              className={[
                'relative inline-flex h-7 items-center gap-1 rounded-[6px] px-2 border text-[10px] font-mono transition-colors shrink-0',
                skillsOpen
                  ? 'bg-obsidian-800 border-cyanice text-cyanice-text'
                  : recording.recording
                    ? 'bg-crimsonstop-soft border-crimsonstop/60 text-crimsonstop'
                    : 'bg-obsidian-900 border-obsidian-700 text-ink-secondary hover:text-ink-primary hover:border-obsidian-600',
              ].join(' ')}
            >
              <Bookmark className="w-3.5 h-3.5" strokeWidth={1.85} />
              <span className="hidden md:inline">Skills</span>
              {skills.length > 0 && (
                <span className="tabular-nums text-[9px] opacity-80">{skills.length}</span>
              )}
            </button>

            <button
              type="button"
              onClick={() => toggleDrawer('history')}
              title="Time-Travel Session Replay Drawer"
              aria-expanded={historyOpen}
              className={[
                'inline-flex h-7 w-7 items-center justify-center rounded-[6px] border transition-colors shrink-0',
                historyOpen
                  ? 'bg-obsidian-800 border-cyanice text-cyanice-text'
                  : 'bg-obsidian-900 border-obsidian-700 text-ink-secondary hover:text-ink-primary hover:border-obsidian-600',
              ].join(' ')}
            >
              <History className="w-3.5 h-3.5" strokeWidth={1.85} />
            </button>

            <button
              type="button"
              onClick={() => toggleDrawer('settings')}
              title="Settings (Theme / Ollama 127.0.0.1 / BYOK)"
              aria-expanded={settingsOpen}
              className={[
                'inline-flex h-7 w-7 items-center justify-center rounded-[6px] border transition-colors shrink-0',
                settingsOpen
                  ? 'bg-obsidian-800 border-cyanice text-cyanice-text'
                  : 'bg-obsidian-900 border-obsidian-700 text-ink-secondary hover:text-ink-primary hover:border-obsidian-600',
              ].join(' ')}
            >
              <Settings className="w-3.5 h-3.5" strokeWidth={1.85} />
            </button>
          </div>
        </header>

        {/* Scrollable body (keeps header + footer pinned at 100% / 125% / 150% DPI scaling) */}
        <div className="stealth-scroll overflow-y-auto min-h-0">
          {/* Primary Spotlight / Raycast Command Input */}
          <div className="px-4 py-3.5 bg-obsidian-950">
            <div className="flex items-center gap-2">
              <ChevronRight className="w-5 h-5 text-cyanice-text shrink-0" strokeWidth={2.4} />
              <input
                ref={inputRef}
                type="text"
                value={prompt}
                onChange={(e) => onPromptChange(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={
                  mode === 'AUTO_ACT'
                    ? 'Perintahkan GhostOS, /mesh <misi Android>, atau /nama-skill…'
                    : 'Tanyakan panduan Co-Pilot AR, /mesh, atau /nama-skill…'
                }
                className="hud-no-drag flex-1 min-w-0 bg-transparent text-[14.5px] font-normal text-ink-primary placeholder:text-ink-muted focus:outline-none tracking-[-0.012em]"
              />

              {/* Voice dictation mic button (Alt+V) */}
              <button
                type="button"
                onClick={voice.toggle}
                title={
                  voice.listening
                    ? 'Hentikan dikte suara (Alt+V)'
                    : 'Voice Command — dikte perintah (Alt+V)'
                }
                aria-pressed={voice.listening}
                className={[
                  'hud-no-drag inline-flex h-8 w-8 items-center justify-center rounded-[6px] border transition-colors shrink-0',
                  voice.listening
                    ? 'bg-crimsonstop-soft border-crimsonstop text-crimsonstop'
                    : 'bg-obsidian-900 border-obsidian-700 text-ink-secondary hover:text-cyanice-text hover:border-cyanice/60',
                ].join(' ')}
              >
                {voice.listening ? (
                  <MicOff className="w-3.5 h-3.5 animate-pulse-subtle" strokeWidth={2.1} />
                ) : (
                  <Mic className="w-3.5 h-3.5" strokeWidth={1.9} />
                )}
              </button>

              <button
                type="button"
                disabled={!prompt.trim() || !isConnected}
                onClick={() => {
                  if (voice.listening) voice.stop();
                  onSubmit();
                }}
                className="hud-no-drag inline-flex items-center gap-1.5 rounded-[6px] px-3 py-1.5 text-[11.5px] font-semibold bg-cyanice text-ink-onaccent hover:bg-cyanice-bright transition-colors disabled:opacity-35 disabled:cursor-not-allowed shrink-0"
              >
                <span>{mode === 'AUTO_ACT' ? 'Jalankan' : 'Pandu'}</span>
                <ArrowRight className="w-3.5 h-3.5" strokeWidth={2.4} />
              </button>
            </div>

            {/* Live Voice Telemetry / Fallback Strip */}
            {(voice.listening || voice.statusHint) && (
              <div className="mt-2 flex items-center justify-between gap-2 rounded-[6px] bg-obsidian-900 border border-obsidian-700 px-2.5 py-1.5 text-[10px] font-mono animate-card-reveal">
                <div className="flex items-center gap-2 min-w-0">
                  {voice.listening ? (
                    <span className="inline-flex items-end gap-[2px] h-3 shrink-0">
                      {[0.45, 0.9, 0.65, 1.0].map((mult, idx) => (
                        <span
                          key={idx}
                          style={{
                            height: `${Math.max(28, Math.min(100, (voice.audioLevel || 0.35) * mult * 100))}%`,
                          }}
                          className="w-[2.5px] rounded-full bg-crimsonstop transition-all duration-75"
                        />
                      ))}
                    </span>
                  ) : (
                    <Mic className="w-3 h-3 text-ink-muted shrink-0" />
                  )}
                  <span className="text-ink-secondary truncate">
                    {voice.interimText ? `“${voice.interimText}”` : voice.statusHint}
                  </span>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => voice.setLang(voice.lang === 'id-ID' ? 'en-US' : 'id-ID')}
                    className="rounded px-1.5 py-px text-[9px] bg-obsidian-950 border border-obsidian-700 text-cyanice-text hover:border-cyanice"
                    title="Ganti bahasa dikte (ID / EN)"
                  >
                    {voice.lang === 'id-ID' ? 'ID' : 'EN'}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      voice.stop();
                      voice.clearHint();
                    }}
                    className="text-ink-muted hover:text-ink-primary"
                    aria-label="Dismiss voice banner"
                  >
                    <X className="w-3 h-3" />
                  </button>
                </div>
              </div>
            )}

            {/* Slash-command `/mesh` & `/nama-skill` autocomplete suggestions */}
            {slashQuery !== null && activeDrawer === 'none' && (
              <div className="mt-2 rounded-[7px] bg-obsidian-900 border border-cyanice/45 overflow-hidden animate-card-reveal">
                <div className="flex items-center justify-between px-2.5 py-1 border-b border-obsidian-700/80 text-[9px] font-mono uppercase tracking-[0.1em] text-ink-muted">
                  <span>Slash Commands · /mesh &amp; Semantic Skills</span>
                  <span>Tab autocomplete · Enter run</span>
                </div>
                <div className="divide-y divide-obsidian-700/60">
                  {showMeshSlashHint && (
                    <button
                      type="button"
                      onClick={() => onPromptChange('/mesh ')}
                      className="w-full flex items-center justify-between gap-2 px-2.5 py-1.5 text-left hover:bg-obsidian-850 transition-colors"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="font-mono text-[10.5px] font-semibold text-cyanice-text shrink-0">
                          /mesh
                        </span>
                        <span className="text-[11px] text-ink-primary truncate">
                          Cross-Device AI Mesh (Windows ↔ Android DroidPilot)
                        </span>
                      </div>
                      <span className="inline-flex items-center gap-1 text-[9.5px] font-mono text-ink-muted shrink-0">
                        <span>{mesh.connected ? `${meshSkillCount} skills` : 'pair'}</span>
                        <Smartphone className="w-2.5 h-2.5 text-cyanice-text" />
                      </span>
                    </button>
                  )}
                  {matchingSkills.length === 0 && !showMeshSlashHint ? (
                    <div className="flex items-center justify-between px-2.5 py-2 text-[10px] font-mono text-ink-muted">
                      <span>Tidak ada skill cocok dengan &ldquo;/{slashQuery}&rdquo;.</span>
                      <button
                        type="button"
                        onClick={() => onDrawerChange('skills')}
                        className="text-cyanice-text hover:underline"
                      >
                        + Rekam skill
                      </button>
                    </div>
                  ) : (
                    matchingSkills.map((sk) => (
                      <button
                        key={sk.slug}
                        type="button"
                        disabled={!isConnected}
                        onClick={() => handleRunSkill(sk.slug)}
                        className="w-full flex items-center justify-between gap-2 px-2.5 py-1.5 text-left hover:bg-obsidian-850 transition-colors"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="font-mono text-[10.5px] font-semibold text-cyanice-text shrink-0">
                            /{sk.slug}
                          </span>
                          <span className="text-[11px] text-ink-primary truncate">{sk.name}</span>
                        </div>
                        <span className="inline-flex items-center gap-1.5 text-[9.5px] font-mono text-ink-muted shrink-0">
                          <span>{sk.step_count} step</span>
                          <Play className="w-2.5 h-2.5 text-cyanice-text" />
                        </span>
                      </button>
                    ))
                  )}
                </div>
              </div>
            )}

            <div className="mt-3 flex items-center justify-between gap-3">
              <ModeSwitch mode={mode} onChange={onModeChange} />
              <span className="text-[10px] font-mono text-ink-muted truncate min-w-0">
                {mode === 'AUTO_ACT'
                  ? 'Observe → 0-Tok / Skill → Plan → Safety → Ghost Cursor'
                  : 'Click-through AR overlay · 0 auto-clicks'}
              </span>
            </div>

            {/* Android Mesh Status Pill Strip (Synced across Obsidian / Carbon / Alabaster) */}
            <div className="mt-2.5 flex items-center justify-between gap-2 rounded-[7px] bg-obsidian-900 border border-obsidian-700 px-2.5 py-1.5">
              <button
                type="button"
                onClick={() => toggleDrawer('mesh')}
                className="hud-no-drag flex items-center gap-2 min-w-0 text-left group"
              >
                <span
                  className={[
                    'h-2 w-2 rounded-full shrink-0',
                    mesh.pending_safety
                      ? 'bg-amberwarn-solid animate-pulse-subtle'
                      : mesh.connected
                        ? 'bg-verified'
                        : 'bg-ink-muted',
                  ].join(' ')}
                />
                <Smartphone
                  className={[
                    'w-3.5 h-3.5 shrink-0',
                    mesh.connected ? 'text-verified' : 'text-ink-muted group-hover:text-cyanice-text',
                  ].join(' ')}
                />
                <span className="text-[10.5px] font-mono font-medium text-ink-primary truncate">
                  {meshStatusLabel}
                </span>
                {mesh.simulated && mesh.connected && (
                  <span className="rounded px-1 py-px text-[8.5px] font-mono uppercase bg-cyanice-soft text-cyanice-text border border-cyanice/35 shrink-0">
                    SIM
                  </span>
                )}
              </button>

              <button
                type="button"
                onClick={() => toggleDrawer('mesh')}
                className="hud-no-drag shrink-0 rounded-[5px] px-2 py-0.5 text-[9.5px] font-mono font-semibold bg-obsidian-950 border border-obsidian-700 text-cyanice-text hover:border-cyanice transition-colors"
              >
                {meshOpen ? 'Close' : mesh.connected ? 'Mesh Panel' : 'Pair / Simulate'}
              </button>
            </div>
          </div>

          {/* Remote Android Safety Gate Card when triggered while Windows is idle */}
          {mesh.pending_safety && (
            <div className="mx-4 mb-3">
              <RemoteSafetyGateCard
                event={mesh.pending_safety}
                deviceModel={mesh.device_model}
                onDecision={onMeshSafetyDecision}
              />
            </div>
          )}

          {/* Last Cross-Device Handoff & MESH_ARTIFACT Preview */}
          {activeDrawer === 'none' && mesh.last_artifact && !mesh.pending_safety && (
            <div className="mx-4 mb-3">
              <MeshHandoffBanner mesh={mesh} compact />
            </div>
          )}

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
                className="p-0.5 hover:opacity-75 transition-opacity shrink-0"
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
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  type="button"
                  onClick={() => onDrawerChange('history')}
                  className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[9.5px] font-mono bg-obsidian-950/90 border border-obsidian-700 text-cyanice-text hover:border-cyanice transition-colors"
                >
                  <History className="w-2.5 h-2.5" />
                  Replay
                </button>
                <button
                  type="button"
                  onClick={onDismissBanner}
                  className="p-0.5 text-ink-muted hover:text-ink-primary transition-colors"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>
            </div>
          )}

          {/* Quick Demo Scenarios Rail (1-click instant testing) */}
          {activeDrawer === 'none' && (
            <div className="border-t border-obsidian-700/90 bg-obsidian-900/80 px-4 py-3">
              <div className="flex items-center justify-between gap-2 mb-2">
                <span className="inline-flex items-center gap-1.5 text-[9.5px] font-mono font-semibold uppercase tracking-[0.13em] text-ink-muted">
                  <Terminal className="w-3 h-3" />
                  Quick Presets
                </span>
                <span className="text-[9.5px] font-mono text-ink-muted truncate">
                  {providerKey === 'mock' ? (
                    <span className="text-cyanice-text">Offline Mock · 0 API Quota</span>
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
                      className="hud-no-drag group flex items-center justify-between gap-2 rounded-[7px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-2 text-left hover:border-cyanice/65 hover:bg-obsidian-925 transition-all duration-150 disabled:opacity-45 disabled:cursor-not-allowed min-w-0"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="text-[11.5px] font-medium text-ink-primary group-hover:text-cyanice-text transition-colors truncate">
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
                              ? 'bg-cyanice-soft text-cyanice-text border-cyanice/40'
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

          {/* Inline Expandable Drawers */}
          {meshOpen && (
            <AndroidMeshPanel
              apiUrl={apiUrl}
              backendPort={backendPort}
              mesh={mesh}
              mode={mode}
              disabled={state.active}
              onMeshUpdated={onMeshUpdated}
              onRefreshMesh={onRefreshMesh}
              onClose={() => onDrawerChange('none')}
            />
          )}

          {settingsOpen && (
            <SettingsPanel
              apiUrl={apiUrl}
              config={config}
              theme={theme}
              onThemeChange={onThemeChange}
              onSave={onSaveConfig}
              onClose={() => onDrawerChange('none')}
              onOpenQuickSetup={onOpenQuickSetup}
              disabled={state.active}
              initialDiagnostic={initialDiagnostic}
            />
          )}

          {skillsOpen && (
            <SkillsDrawer
              apiUrl={apiUrl}
              skills={skills}
              recording={recording}
              storageDir={skillsStorageDir}
              onRefresh={onRefreshSkills}
              onRunSkill={handleRunSkill}
              onClose={() => onDrawerChange('none')}
              disabled={state.active}
              initialExpandedSkill={initialExpandedSkill}
            />
          )}

          {historyOpen && (
            <TimeTravelDrawer
              apiUrl={apiUrl}
              sessions={sessions}
              onRefresh={onRefreshSessions}
              onSkillSaved={onRefreshSkills}
              onPreviewHighlight={onPreviewHighlight}
              onClose={() => onDrawerChange('none')}
              initialRecord={initialSessionRecord}
            />
          )}
        </div>

        {/* Minimal Footer Keycap Hints (pinned) */}
        <footer className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 bg-obsidian-950 border-t border-obsidian-700/90 text-[10px] text-ink-muted shrink-0">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="inline-flex items-center gap-1 whitespace-nowrap">
              <span className="keycap">Alt</span>
              <span className="keycap">Space</span>
              <span className="ml-0.5">Toggle</span>
            </span>
            <span className="inline-flex items-center gap-1 whitespace-nowrap">
              <span className="keycap">Alt</span>
              <span className="keycap">V</span>
              <span className="ml-0.5">Voice</span>
            </span>
            <span className="inline-flex items-center gap-1 whitespace-nowrap">
              <span className="keycap">/</span>
              <span className="ml-0.5">Skills</span>
            </span>
            <span className="inline-flex items-center gap-1 whitespace-nowrap">
              <span className="keycap">Tab</span>
              <span className="ml-0.5">Mode</span>
            </span>
          </div>
          <span className="inline-flex items-center gap-1 whitespace-nowrap">
            <span className="keycap">Esc</span>
            <span className="ml-0.5">
              {activeDrawer !== 'none' ? 'Close' : 'Hide / Kill Switch'}
            </span>
          </span>
        </footer>
      </div>
    </div>
  );
};
