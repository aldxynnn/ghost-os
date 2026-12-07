import React from 'react';
import { Crosshair, Zap } from 'lucide-react';
import type { AgentMode } from '@/types/protocol';

interface ModeSwitchProps {
  mode: AgentMode;
  onChange: (mode: AgentMode) => void;
  disabled?: boolean;
}

export const ModeSwitch: React.FC<ModeSwitchProps> = ({ mode, onChange, disabled = false }) => {
  return (
    <div
      role="radiogroup"
      aria-label="Execution mode"
      className="hud-no-drag inline-flex shrink-0 items-center rounded-[7px] bg-obsidian-900 p-[2.5px] border border-obsidian-700"
    >
      <button
        type="button"
        role="radio"
        aria-checked={mode === 'AUTO_ACT'}
        disabled={disabled}
        onClick={() => onChange('AUTO_ACT')}
        className={[
          'inline-flex items-center gap-1.5 rounded-[5px] px-2.5 py-1 text-[11px] font-medium tracking-[0.01em] whitespace-nowrap transition-all duration-150 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-cyanice/70',
          mode === 'AUTO_ACT'
            ? 'bg-obsidian-950 text-cyanice-text border border-cyanice/55 shadow-[inset_0_1px_0_var(--g-accent-soft)]'
            : 'text-ink-secondary border border-transparent hover:text-ink-primary',
          disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer',
        ].join(' ')}
      >
        <Zap className="w-3 h-3 shrink-0" strokeWidth={2.1} />
        <span>Auto-Act</span>
      </button>

      <button
        type="button"
        role="radio"
        aria-checked={mode === 'COPILOT_AR'}
        disabled={disabled}
        onClick={() => onChange('COPILOT_AR')}
        className={[
          'inline-flex items-center gap-1.5 rounded-[5px] px-2.5 py-1 text-[11px] font-medium tracking-[0.01em] whitespace-nowrap transition-all duration-150 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-cyanice/70',
          mode === 'COPILOT_AR'
            ? 'bg-obsidian-950 text-cyanice-text border border-cyanice/55 shadow-[inset_0_1px_0_var(--g-accent-soft)]'
            : 'text-ink-secondary border border-transparent hover:text-ink-primary',
          disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer',
        ].join(' ')}
      >
        <Crosshair className="w-3 h-3 shrink-0" strokeWidth={2.1} />
        <span>Co-Pilot AR</span>
      </button>
    </div>
  );
};
