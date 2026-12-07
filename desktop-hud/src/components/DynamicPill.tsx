import React from 'react';
import {
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Check,
  OctagonX,
  Zap,
} from 'lucide-react';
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
  hex: string;
} {
  switch (phase) {
    case 'SAFETY_PAUSE':
      return {
        bar: 'bg-amberwarn',
        dot: 'bg-amberwarn',
        text: 'text-amberwarn',
        hex: '#F59E0B',
      };
    case 'ERROR':
    case 'STOPPED':
      return {
        bar: 'bg-crimsonstop',
        dot: 'bg-crimsonstop',
        text: 'text-crimsonstop',
        hex: '#EF4444',
      };
    case 'VERIFYING':
    case 'COMPLETED':
      return {
        bar: 'bg-verified',
        dot: 'bg-verified',
        text: 'text-verified',
        hex: '#10B981',
      };
    default:
      return {
        bar: 'bg-cyanice',
        dot: 'bg-cyanice',
        text: 'text-cyanice',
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

  return (
    <div className="w-full px-2 pt-1 animate-panel-in">
      {/* Compact Top-Edge Dynamic Pill HUD */}
      <div
        className={[
          'hud-drag relative h-[48px] w-full rounded-[10px] obsidian-shell overflow-hidden flex items-center gap-2.5 px-3',
          isSafety ? 'border-amberwarn/60' : 'border-obsidian-700',
        ].join(' ')}
      >
        {/* Top ultra-thin scanning progress hairline */}
        <div className="absolute inset-x-0 top-0 h-[1.5px] bg-obsidian-800 overflow-hidden">
          {isBusyMotion ? (
            <div className={`h-full w-1/3 ${accent.bar} animate-scan-line`} />
          ) : (
            <div className={`h-full w-full ${accent.bar} opacity-80`} />
          )}
        </div>

        {/* Left: Emblem + Phase Badge */}
        <div className="flex items-center gap-2 shrink-0">
          <GhostMark className="w-[18px] h-[18px]" accent={accent.hex} />
          <div className="inline-flex items-center gap-1.5 rounded-md bg-obsidian-900 border border-obsidian-700 px-2 py-0.5">
            <span
              className={`h-1.5 w-1.5 rounded-full ${accent.dot} ${isBusyMotion || isSafety ? 'animate-pulse-subtle' : ''}`}
            />
            <span className={`text-[10.5px] font-mono font-semibold uppercase tracking-wider ${accent.text}`}>
              {PHASE_LABELS[state.phase]}
            </span>
          </div>
        </div>

        {/* Step Counter */}
        <span className="shrink-0 font-mono text-[10.5px] tabular-nums text-ink-secondary">
          {String(state.step).padStart(2, '0')}
          <span className="text-ink-muted">/{String(state.max_steps).padStart(2, '0')}</span>
        </span>

        <span className="h-3.5 w-px bg-obsidian-700 shrink-0" />

        {/* Live Status Ticker */}
        <div className="min-w-0 flex-1">
          <p className="text-[11.5px] text-ink-primary truncate leading-none">
            {state.status_text || state.prompt}
          </p>
        </div>

        {/* Zero-Token Savings Chip (when local engine acted) */}
        {state.metrics.tokens_saved_estimate > 0 && !isGuiding && (
          <span
            title={`${state.metrics.local_zero_token_actions} local 0-token action(s)`}
            className="hidden sm:inline-flex shrink-0 items-center gap-1 rounded px-1.5 py-0.5 text-[9.5px] font-mono tabular-nums bg-cyanice-soft text-cyanice border border-cyanice/30"
          >
            <Zap className="w-2.5 h-2.5" />-{state.metrics.tokens_saved_estimate}t
          </span>
        )}

        {/* Co-Pilot AR manual advance controls (zero auto-clicks) */}
        {isGuiding && (
          <div className="hud-no-drag flex items-center gap-1 shrink-0">
            <button
              type="button"
              onClick={() => onCopilotAdvance('next')}
              className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[10.5px] font-semibold bg-cyanice text-obsidian-950 hover:bg-sky-300 transition-colors"
            >
              Lanjut
              <ChevronRight className="w-3 h-3" strokeWidth={2.5} />
            </button>
            <button
              type="button"
              onClick={() => onCopilotAdvance('complete')}
              title="Selesaikan panduan"
              className="inline-flex items-center justify-center rounded-md p-1 text-ink-secondary bg-obsidian-900 border border-obsidian-700 hover:text-verified hover:border-verified/50 transition-colors"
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
            title="Toggle step trace"
            className="hud-no-drag shrink-0 inline-flex items-center justify-center h-7 w-7 rounded-md text-ink-secondary bg-obsidian-900 border border-obsidian-700 hover:text-ink-primary hover:border-obsidian-600 transition-colors"
          >
            {traceOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>
        )}

        {/* Emergency Kill Switch (Esc) */}
        <button
          type="button"
          onClick={onEmergencyStop}
          title="Emergency Kill Switch (Global Esc)"
          className="hud-no-drag shrink-0 inline-flex items-center gap-1.5 h-7 rounded-md px-2.5 text-[10.5px] font-mono font-semibold uppercase tracking-wider bg-crimsonstop-soft text-crimsonstop border border-crimsonstop/55 hover:bg-crimsonstop hover:text-white transition-colors"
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
