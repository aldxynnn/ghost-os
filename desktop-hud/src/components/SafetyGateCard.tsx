import React from 'react';
import { ShieldAlert, ShieldCheck, ShieldOff } from 'lucide-react';
import type { SafetyPromptPayload } from '@/types/protocol';

interface SafetyGateCardProps {
  prompt: SafetyPromptPayload;
  onDecision: (confirmationId: string, decision: 'approve' | 'reject') => void;
}

export const SafetyGateCard: React.FC<SafetyGateCardProps> = ({ prompt, onDecision }) => {
  return (
    <section
      role="alertdialog"
      aria-labelledby="safety-gate-title"
      className="hud-no-drag mt-2 rounded-lg bg-obsidian-950/98 border border-amberwarn/60 shadow-safety overflow-hidden animate-panel-in"
    >
      {/* Top amber hairline bar */}
      <div className="h-[2px] w-full bg-amberwarn" />

      <div className="px-4 py-3">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2 min-w-0">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-amberwarn-soft border border-amberwarn/40 text-amberwarn">
              <ShieldAlert className="w-4 h-4" strokeWidth={2} />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h2
                  id="safety-gate-title"
                  className="text-[12px] font-semibold tracking-wide text-ink-primary"
                >
                  Safety Gate · Konfirmasi Diperlukan
                </h2>
                <span className="rounded px-1.5 py-px text-[9.5px] font-mono font-semibold uppercase tracking-wider bg-amberwarn-soft text-amberwarn border border-amberwarn/45">
                  {prompt.risk_level}
                </span>
              </div>
              <p className="text-[10.5px] font-mono text-ink-muted truncate mt-0.5">
                {prompt.category.replace(/_/g, ' ')}
                {prompt.window_title ? ` · ${prompt.window_title}` : ''}
              </p>
            </div>
          </div>

          <span className="shrink-0 font-mono text-[10px] tabular-nums text-ink-muted border border-obsidian-700 rounded px-1.5 py-0.5 bg-obsidian-900">
            STEP {String(prompt.step).padStart(2, '0')}
          </span>
        </div>

        <p className="mt-2.5 text-[12px] leading-relaxed text-ink-secondary">{prompt.reason}</p>

        {/* Monospace action/command inspection well */}
        <div className="mt-2.5 rounded-md bg-obsidian-900 border border-obsidian-700 px-3 py-2">
          <div className="flex items-center justify-between text-[9.5px] font-mono uppercase tracking-wider text-ink-muted mb-1">
            <span>Aksi Tertunda ({prompt.action})</span>
            {prompt.target_rect && (
              <span className="tabular-nums">
                [{prompt.target_rect.left}, {prompt.target_rect.top}]
              </span>
            )}
          </div>
          <code className="block font-mono text-[11.5px] text-amberwarn break-all leading-snug">
            {prompt.command_preview || prompt.summary}
          </code>
        </div>

        {/* Matched rules pills */}
        {prompt.matched_rules.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1">
            {prompt.matched_rules.slice(0, 4).map((rule) => (
              <span
                key={rule}
                className="rounded px-1.5 py-0.5 text-[9.5px] font-mono text-ink-secondary bg-obsidian-900 border border-obsidian-700"
              >
                {rule}
              </span>
            ))}
          </div>
        )}

        {/* Decision action row */}
        <div className="mt-3 pt-2.5 border-t border-obsidian-700 flex items-center justify-between gap-2">
          <span className="text-[10px] font-mono text-ink-muted">
            Eksekusi dijeda hingga Anda memilih · <span className="keycap">Esc</span> batalkan
          </span>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => onDecision(prompt.confirmation_id, 'reject')}
              className="inline-flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-[11.5px] font-semibold bg-obsidian-900 text-ink-primary border border-obsidian-600 hover:border-crimsonstop/70 hover:text-crimsonstop hover:bg-crimsonstop-soft transition-colors"
            >
              <ShieldOff className="w-3.5 h-3.5" strokeWidth={2} />
              Tolak
            </button>
            <button
              type="button"
              onClick={() => onDecision(prompt.confirmation_id, 'approve')}
              className="inline-flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-[11.5px] font-semibold bg-amberwarn text-obsidian-950 hover:bg-amber-400 transition-colors"
            >
              <ShieldCheck className="w-3.5 h-3.5" strokeWidth={2.2} />
              Izinkan
            </button>
          </div>
        </div>
      </div>
    </section>
  );
};
