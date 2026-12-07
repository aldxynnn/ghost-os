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
      className="hud-no-drag inline-flex items-center rounded-md bg-obsidian-950 p-0.5 border border-obsidian-700"
    >
      <button
        type="button"
        role="radio"
        aria-checked={mode === 'AUTO_ACT'}
        disabled={disabled}
        onClick={() => onChange('AUTO_ACT')}
        className={[
          'inline-flex items-center gap-1.5 rounded-[4px] px-2.5 py-1 text-[11px] font-medium tracking-wide transition-colors duration-150',
          mode === 'AUTO_ACT'
            ? 'bg-obsidian-800 text-cyanice border border-cyanice/40'
            : 'text-ink-secondary border border-transparent hover:text-ink-primary',
          disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer',
        ].join(' ')}
      >
        <Zap className="w-3 h-3" strokeWidth={2} />
        <span>Auto-Act</span>
      </button>

      <button
        type="button"
        role="radio"
        aria-checked={mode === 'COPILOT_AR'}
        disabled={disabled}
        onClick={() => onChange('COPILOT_AR')}
        className={[
          'inline-flex items-center gap-1.5 rounded-[4px] px-2.5 py-1 text-[11px] font-medium tracking-wide transition-colors duration-150',
          mode === 'COPILOT_AR'
            ? 'bg-obsidian-800 text-cyanice border border-cyanice/40'
            : 'text-ink-secondary border border-transparent hover:text-ink-primary',
          disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer',
        ].join(' ')}
      >
        <Crosshair className="w-3 h-3" strokeWidth={2} />
        <span>Co-Pilot AR</span>
      </button>
    </div>
  );
};
