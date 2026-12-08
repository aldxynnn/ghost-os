import React, { useEffect, useRef, useState } from 'react';
import {
  Check,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  CornerDownLeft,
  Mic,
  MicOff,
  OctagonX,
  X,
  Zap,
} from 'lucide-react';
import { GhostMark } from '@/components/GhostMark';
import { MeshHandoffBanner } from '@/components/MeshHandoffBanner';
import { RemoteSafetyGateCard } from '@/components/RemoteSafetyGateCard';
import { SafetyGateCard } from '@/components/SafetyGateCard';
import { StepTraceDrawer } from '@/components/StepTraceDrawer';
import { useVoiceCommand } from '@/lib/useVoiceCommand';
import {
  PHASE_LABELS,
  type AgentPhase,
  type MeshStatusPayload,
  type StateEventMessage,
  type StepTraceEntry,
} from '@/types/protocol';

interface DynamicPillProps {
  state: StateEventMessage;
  mesh: MeshStatusPayload;
  trace: StepTraceEntry[];
  traceOpen: boolean;
  onToggleTrace: () => void;
  interruptOpen: boolean;
  onToggleInterrupt: () => void;
  onReplan: (instruction: string, source: 'voice' | 'text') => void;
  onEmergencyStop: () => void;
  onSafetyDecision: (confirmationId: string, decision: 'approve' | 'reject') => void;
  onMeshSafetyDecision: (decision: 'approve' | 'reject', confirmationId?: string) => void;
  onCopilotAdvance: (action: 'next' | 'skip' | 'complete') => void;
  voiceTrigger: number;
}

function phaseAccent(phase: AgentPhase): {
  bar: string;
  dot: string;
  text: string;
  chipBorder: string;
  cssColor: string;
} {
  switch (phase) {
    case 'SAFETY_PAUSE':
      return {
        bar: 'bg-amberwarn-solid',
        dot: 'bg-amberwarn-solid',
        text: 'text-amberwarn',
        chipBorder: 'border-amberwarn/45 bg-amberwarn-soft',
        cssColor: 'rgb(var(--g-amber))',
      };
    case 'ERROR':
    case 'STOPPED':
      return {
        bar: 'bg-crimsonstop',
        dot: 'bg-crimsonstop',
        text: 'text-crimsonstop',
        chipBorder: 'border-crimsonstop/45 bg-crimsonstop-soft',
        cssColor: 'rgb(var(--g-crimson))',
      };
    case 'VERIFYING':
    case 'COMPLETED':
      return {
        bar: 'bg-verified',
        dot: 'bg-verified',
        text: 'text-verified',
        chipBorder: 'border-verified/40 bg-verified-soft',
        cssColor: 'rgb(var(--g-verified))',
      };
    default:
      return {
        bar: 'bg-cyanice',
        dot: 'bg-cyanice',
        text: 'text-cyanice-text',
        chipBorder: 'border-obsidian-700 bg-obsidian-900',
        cssColor: 'rgb(var(--g-accent))',
      };
  }
}

export const DynamicPill: React.FC<DynamicPillProps> = ({
  state,
  mesh,
  trace,
  traceOpen,
  onToggleTrace,
  interruptOpen,
  onToggleInterrupt,
  onReplan,
  onEmergencyStop,
  onSafetyDecision,
  onMeshSafetyDecision,
  onCopilotAdvance,
  voiceTrigger,
}) => {
  const [draft, setDraft] = useState('');
  const [sentFlash, setSentFlash] = useState(false);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const lastVoiceTriggerRef = useRef<number>(voiceTrigger);

  const submitReplan = (text: string, source: 'voice' | 'text') => {
    const cleaned = text.trim();
    if (!cleaned) return;
    onReplan(cleaned, source);
    setDraft('');
    setSentFlash(true);
    window.setTimeout(() => setSentFlash(false), 1100);
  };

  const voice = useVoiceCommand({
    lang: 'id-ID',
    onInterim: (text) => setDraft(text),
    onFinal: (text) => {
      submitReplan(text, 'voice');
    },
  });

  useEffect(() => {
    if (interruptOpen) {
      inputRef.current?.focus();
    } else if (voice.listening) {
      voice.stop();
    }
  }, [interruptOpen, voice]);

  useEffect(() => {
    if (voiceTrigger !== lastVoiceTriggerRef.current) {
      lastVoiceTriggerRef.current = voiceTrigger;
      voice.toggle();
    }
  }, [voiceTrigger, voice]);

  const isRemoteSafety = mesh.pending_safety !== null;
  const effectivePhase: AgentPhase = isRemoteSafety ? 'SAFETY_PAUSE' : state.phase;
  const accent = phaseAccent(effectivePhase);
  const isSafety = state.phase === 'SAFETY_PAUSE' && state.safety_prompt !== null;
  const anySafety = isSafety || isRemoteSafety;
  const showMeshHandoff = mesh.active || (mesh.connected && mesh.handoff_stage !== 'idle');
  const isGuiding = state.mode === 'COPILOT_AR' && state.phase === 'GUIDING';
  const isBusyMotion =
    !isRemoteSafety &&
    (state.phase === 'OBSERVING' ||
      state.phase === 'AI_PLANNING' ||
      state.phase === 'FAST_LOCAL' ||
      state.phase === 'ACTING');

  const progressPct =
    state.max_steps > 0 ? Math.min(100, Math.max(8, (state.step / state.max_steps) * 100)) : 0;

  return (
    <div className="w-full px-2 pt-1.5 pb-1 animate-pill-morph">
      {/* Compact Top-Edge Dynamic Pill HUD */}
      <div
        className={[
          'hud-drag relative h-[48px] w-full rounded-[10px] obsidian-pill overflow-hidden flex items-center gap-2 px-3 transition-colors duration-200',
          anySafety ? 'border-amberwarn/65' : 'border-obsidian-700',
        ].join(' ')}
      >
        {/* Top precision step-progress hairline + subtle active scanning bar */}
        <div className="absolute inset-x-0 top-0 h-[2px] bg-obsidian-800 overflow-hidden">
          <div
            style={{ width: anySafety ? '100%' : `${progressPct}%` }}
            className={`h-full ${accent.bar} opacity-50 transition-all duration-300 ease-out`}
          />
          {isBusyMotion && (
            <div className={`absolute inset-y-0 left-0 w-1/3 ${accent.bar} animate-scan-line`} />
          )}
        </div>

        {/* Left: Emblem + Phase Badge */}
        <div className="flex items-center gap-2 shrink-0">
          <GhostMark className="w-[19px] h-[19px] shrink-0" accent={accent.cssColor} />
          <div
            className={`inline-flex items-center gap-1.5 rounded-[5px] border px-2 py-[3px] transition-colors duration-150 ${accent.chipBorder}`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full shrink-0 ${accent.dot} ${isBusyMotion || anySafety ? 'animate-pulse-subtle' : ''}`}
            />
            <span
              className={`text-[10px] font-mono font-semibold uppercase tracking-[0.09em] whitespace-nowrap ${accent.text}`}
            >
              {PHASE_LABELS[effectivePhase]}
            </span>
          </div>
        </div>

        {/* Step Counter */}
        <span className="shrink-0 font-mono text-[10.5px] font-medium tabular-nums text-ink-secondary">
          {String(state.step).padStart(2, '0')}
          <span className="text-ink-muted">/{String(state.max_steps).padStart(2, '0')}</span>
        </span>

        <span className="h-3.5 w-px bg-obsidian-700 shrink-0" />

        {/* Live Status Ticker */}
        <div className="min-w-0 flex-1 flex items-center gap-1.5">
          {state.skill_slug && (
            <span className="shrink-0 rounded px-1 py-px text-[8.5px] font-mono font-semibold bg-verified-soft text-verified border border-verified/35">
              /{state.skill_slug}
            </span>
          )}
          <p className="text-[11.5px] font-normal text-ink-primary truncate leading-none tracking-[-0.005em]">
            {state.status_text || state.prompt}
          </p>
        </div>

        {/* Zero-Token Savings Chip (when local engine / skill acted) */}
        {state.metrics.tokens_saved_estimate > 0 && !isGuiding && (
          <span
            title={`${state.metrics.local_zero_token_actions} local 0-token action(s)`}
            className="hidden sm:inline-flex shrink-0 items-center gap-1 rounded-[5px] px-1.5 py-[3px] text-[9.5px] font-mono font-medium tabular-nums bg-cyanice-soft text-cyanice-text border border-cyanice/35"
          >
            <Zap className="w-2.5 h-2.5" strokeWidth={2.2} />-{state.metrics.tokens_saved_estimate}t
          </span>
        )}

        {/* Co-Pilot AR manual advance controls (zero auto-clicks) */}
        {isGuiding && (
          <div className="hud-no-drag flex items-center gap-1 shrink-0">
            <button
              type="button"
              onClick={() => onCopilotAdvance('next')}
              className="inline-flex items-center gap-1 rounded-[5px] px-2.5 py-1 text-[10.5px] font-semibold bg-cyanice text-ink-onaccent hover:bg-cyanice-bright transition-colors whitespace-nowrap"
            >
              Lanjut
              <ChevronRight className="w-3 h-3" strokeWidth={2.5} />
            </button>
            <button
              type="button"
              onClick={() => onCopilotAdvance('complete')}
              title="Selesaikan panduan"
              className="inline-flex items-center justify-center rounded-[5px] h-7 w-7 text-ink-secondary bg-obsidian-900 border border-obsidian-700 hover:text-verified hover:border-verified/55 transition-colors"
            >
              <Check className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {/* Mid-Flight Voice Interrupt / Replan button (Alt+V) */}
        <button
          type="button"
          onClick={onToggleInterrupt}
          title="Mid-Flight Voice Interrupt / Replan (Alt+V)"
          aria-expanded={interruptOpen}
          className={[
            'hud-no-drag shrink-0 inline-flex items-center justify-center h-7 w-7 rounded-[5px] border transition-colors',
            voice.listening
              ? 'bg-crimsonstop-soft border-crimsonstop text-crimsonstop'
              : interruptOpen
                ? 'bg-obsidian-800 border-cyanice text-cyanice-text'
                : 'bg-obsidian-900 border-obsidian-700 text-ink-secondary hover:text-cyanice-text hover:border-cyanice/55',
          ].join(' ')}
        >
          {voice.listening ? (
            <MicOff className="w-3.5 h-3.5 animate-pulse-subtle" />
          ) : (
            <Mic className="w-3.5 h-3.5" />
          )}
        </button>

        {/* Trace toggle */}
        {!isSafety && (
          <button
            type="button"
            onClick={onToggleTrace}
            title="Toggle live execution trace"
            aria-expanded={traceOpen}
            className="hud-no-drag shrink-0 inline-flex items-center justify-center h-7 w-7 rounded-[5px] text-ink-secondary bg-obsidian-900 border border-obsidian-700 hover:text-ink-primary hover:border-obsidian-600 transition-colors"
          >
            {traceOpen ? (
              <ChevronUp className="w-3.5 h-3.5" />
            ) : (
              <ChevronDown className="w-3.5 h-3.5" />
            )}
          </button>
        )}

        {/* Emergency Kill Switch (Esc) */}
        <button
          type="button"
          onClick={onEmergencyStop}
          title="Emergency Kill Switch (Global Esc)"
          className="hud-no-drag shrink-0 inline-flex items-center gap-1.5 h-7 rounded-[5px] px-2.5 text-[10px] font-mono font-semibold uppercase tracking-[0.08em] bg-crimsonstop-soft text-crimsonstop border border-crimsonstop/60 hover:bg-crimsonstop hover:text-white transition-colors"
        >
          <OctagonX className="w-3.5 h-3.5" strokeWidth={2.2} />
          <span>Esc</span>
        </button>
      </div>

      {/* Inline Mid-Flight Voice Interrupt / Replan Bar */}
      {interruptOpen && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (voice.listening) voice.stop();
            submitReplan(draft, 'text');
          }}
          className="hud-no-drag mt-1.5 rounded-[9px] obsidian-shell px-3 py-2 animate-card-reveal"
        >
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={voice.toggle}
              className={[
                'inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-[5px] border transition-colors',
                voice.listening
                  ? 'bg-crimsonstop text-white border-crimsonstop'
                  : 'bg-obsidian-900 text-cyanice-text border-cyanice/45 hover:bg-cyanice hover:text-ink-onaccent',
              ].join(' ')}
              title="Mulai / hentikan dikte suara (Alt+V)"
            >
              {voice.listening ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
            </button>
            <input
              ref={inputRef}
              type="text"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') {
                  e.stopPropagation();
                  voice.stop();
                  onToggleInterrupt();
                }
              }}
              placeholder="Sela sesi (mid-flight replan): mis. 'Simpan sebagai draft-v2 saja'…"
              className="flex-1 min-w-0 bg-obsidian-900 border border-obsidian-700 rounded-[5px] px-2.5 py-1 text-[11.5px] text-ink-primary placeholder:text-ink-muted focus:outline-none focus:border-cyanice"
            />
            <button
              type="button"
              onClick={() => voice.setLang(voice.lang === 'id-ID' ? 'en-US' : 'id-ID')}
              className="rounded px-1.5 py-1 text-[9px] font-mono bg-obsidian-900 border border-obsidian-700 text-ink-secondary hover:text-cyanice-text shrink-0"
            >
              {voice.lang === 'id-ID' ? 'ID' : 'EN'}
            </button>
            <button
              type="submit"
              disabled={!draft.trim()}
              className="inline-flex items-center gap-1 rounded-[5px] px-2.5 py-1 text-[10.5px] font-semibold bg-cyanice text-ink-onaccent hover:bg-cyanice-bright disabled:opacity-40 shrink-0"
            >
              <span>{sentFlash ? 'Terkirim' : 'Replan'}</span>
              <CornerDownLeft className="w-3 h-3" />
            </button>
            <button
              type="button"
              onClick={() => {
                voice.stop();
                onToggleInterrupt();
              }}
              className="p-1 text-ink-muted hover:text-ink-primary shrink-0"
              aria-label="Close replan bar"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="mt-1 flex items-center justify-between gap-2 text-[9.5px] font-mono text-ink-muted">
            <span className="truncate">
              {voice.statusHint ||
                'Ubah arah agen secara langsung tanpa restart sesi (Web Speech / teks fallback).'}
            </span>
            {(state.replan_count ?? 0) > 0 && (
              <span className="text-cyanice-text shrink-0">
                {state.replan_count}× replanned
              </span>
            )}
          </div>
        </form>
      )}

      {/* Cross-Device Handoff Indicator (Windows -> Android -> Windows) */}
      {showMeshHandoff && <MeshHandoffBanner mesh={mesh} />}

      {/* Conditional Local Windows Safety Gate Confirmation Card */}
      {isSafety && state.safety_prompt && (
        <SafetyGateCard prompt={state.safety_prompt} onDecision={onSafetyDecision} />
      )}

      {/* Conditional Remote Android Safety Gate Card (Mirrored from DroidPilot) */}
      {isRemoteSafety && mesh.pending_safety && (
        <RemoteSafetyGateCard
          event={mesh.pending_safety}
          deviceModel={mesh.device_model}
          onDecision={onMeshSafetyDecision}
        />
      )}

      {/* Optional Collapsible Live Execution Trace */}
      {!anySafety && traceOpen && <StepTraceDrawer entries={trace} />}
    </div>
  );
};
