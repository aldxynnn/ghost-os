import React from 'react';
import { Check, ChevronDown, ChevronRight, ChevronUp, OctagonX, Zap } from 'lucide-react';
import { GhostMark } from '@/components/GhostMark';
import { SafetyGateCard } from '@/components/SafetyGateCard';
import { StepTraceDrawer } from '@/components/StepTraceDrawer';
import {
  PHASE_LABELS,
  type AgentPhase,
  type StateEventMessage,
  type StepTraceEntry,
} from '@/types/protocol';

interface DynamicPillProps {
  state: StateEventMessage;
  trace: StepTraceEntry[];
  traceOpen: boolean;
  onToggleTrace: () => void;
  onEmergencyStop: () => void;
  onSafetyDecision: (confirmationId: string, decision: 'approve' | 'reject') => void;
  onCopilotAdvance: (action: 'next' | 'skip' | 'complete') => void;
}

function phaseAccent(phase: AgentPhase): {
  bar: string;
  dot: string;
  text: string;
  chipBorder: string;
  hex: string;
} {
  switch (phase) {
    case 'SAFETY_PAUSE':
      return {
        bar: 'bg-amberwarn',
        dot: 'bg-amberwarn',
        text: 'text-amberwarn',
        chipBorder: 'border-amberwarn/45 bg-amberwarn-soft',
        hex: '#F59E0B',
      };
    case 'ERROR':
    case 'STOPPED':
      return {
        bar: 'bg-crimsonstop',
        dot: 'bg-crimsonstop',
        text: 'text-crimsonstop',
        chipBorder: 'border-crimsonstop/45 bg-crimsonstop-soft',
        hex: '#EF4444',
      };
    case 'VERIFYING':
    case 'COMPLETED':
      return {
        bar: 'bg-verified',
        dot: 'bg-verified',
        text: 'text-verified',
        chipBorder: 'border-verified/40 bg-verified-soft',
        hex: '#10B981',
      };
    default:
      return {
        bar: 'bg-cyanice',
        dot: 'bg-cyanice',
        text: 'text-cyanice',
        chipBorder: 'border-obsidian-700 bg-obsidian-900',
        hex: '#38BDF8',
      };
  }
}

export const DynamicPill: React.FC<DynamicPillProps> = ({
  state,
  trace,
  traceOpen,
  onToggleTrace,
  onEmergencyStop,
  onSafetyDecision,
  onCopilotAdvance,
}) => {
  const accent = phaseAccent(state.phase);
  const isSafety = state.phase === 'SAFETY_PAUSE' && state.safety_prompt !== null;
  const isGuiding = state.mode === 'COPILOT_AR' && state.phase === 'GUIDING';
  const isBusyMotion =
    state.phase === 'OBSERVING' ||
    state.phase === 'AI_PLANNING' ||
    state.phase === 'FAST_LOCAL' ||
    state.phase === 'ACTING';

  const progressPct =
    state.max_steps > 0 ? Math.min(100, Math.max(8, (state.step / state.max_steps) * 100)) : 0;

  return (
    <div className="w-full px-2 pt-1.5 pb-1 animate-pill-morph">
      {/* Compact Top-Edge Dynamic Pill HUD */}
      <div
        className={[
          'hud-drag relative h-[48px] w-full rounded-[10px] obsidian-pill overflow-hidden flex items-center gap-2.5 px-3 transition-colors duration-200',
          isSafety ? 'border-amberwarn/65' : 'border-obsidian-700',
        ].join(' ')}
      >
        {/* Top precision step-progress hairline + subtle active scanning bar */}
        <div className="absolute inset-x-0 top-0 h-[1.5px] bg-obsidian-800 overflow-hidden">
          <div
            style={{ width: isSafety ? '100%' : `${progressPct}%` }}
            className={`h-full ${accent.bar} opacity-45 transition-all duration-300 ease-out`}
          />
          {isBusyMotion && (
            <div className={`absolute inset-y-0 left-0 w-1/3 ${accent.bar} animate-scan-line`} />
          )}
        </div>

        {/* Left: Emblem + Phase Badge */}
        <div className="flex items-center gap-2 shrink-0">
          <GhostMark className="w-[19px] h-[19px] shrink-0" accent={accent.hex} />
          <div
            className={`inline-flex items-center gap-1.5 rounded-[5px] border px-2 py-[3px] transition-colors duration-150 ${accent.chipBorder}`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full shrink-0 ${accent.dot} ${isBusyMotion || isSafety ? 'animate-pulse-subtle' : ''}`}
            />
            <span
              className={`text-[10px] font-mono font-semibold uppercase tracking-[0.09em] whitespace-nowrap ${accent.text}`}
            >
              {PHASE_LABELS[state.phase]}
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
        <div className="min-w-0 flex-1">
          <p className="text-[11.5px] font-normal text-ink-primary truncate leading-none tracking-[-0.005em]">
            {state.status_text || state.prompt}
          </p>
        </div>

        {/* Zero-Token Savings Chip (when local engine acted) */}
        {state.metrics.tokens_saved_estimate > 0 && !isGuiding && (
          <span
            title={`${state.metrics.local_zero_token_actions} local 0-token action(s)`}
            className="hidden sm:inline-flex shrink-0 items-center gap-1 rounded-[5px] px-1.5 py-[3px] text-[9.5px] font-mono font-medium tabular-nums bg-cyanice-soft text-cyanice border border-cyanice/35"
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
              className="inline-flex items-center gap-1 rounded-[5px] px-2.5 py-1 text-[10.5px] font-semibold bg-cyanice text-obsidian-950 hover:bg-cyanice-bright transition-colors whitespace-nowrap"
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

      {/* Conditional Safety Gate Confirmation Card */}
      {isSafety && state.safety_prompt && (
        <SafetyGateCard prompt={state.safety_prompt} onDecision={onSafetyDecision} />
      )}

      {/* Optional Collapsible Live Execution Trace */}
      {!isSafety && traceOpen && <StepTraceDrawer entries={trace} />}
    </div>
  );
};
