import React from 'react';
import { ShieldAlert, ShieldCheck, ShieldOff } from 'lucide-react';
import type { SafetyPromptPayload } from '@/types/protocol';

interface SafetyGateCardProps {
  prompt: SafetyPromptPayload;
  onDecision: (confirmationId: string, decision: 'approve' | 'reject') => void;
}

export const SafetyGateCard: React.FC<SafetyGateCardProps> = ({ prompt, onDecision }) => {
  const isCritical = prompt.risk_level === 'CRITICAL';

  return (
    <section
      role="alertdialog"
      aria-labelledby="safety-gate-title"
      className="hud-no-drag mt-2 rounded-[10px] bg-obsidian-950/[0.985] border border-amberwarn/65 shadow-safety overflow-hidden animate-card-reveal max-h-[calc(100vh-76px)] flex flex-col"
    >
      {/* Top amber hairline bar */}
      <div className="h-[2px] w-full bg-amberwarn-solid shrink-0" />

      <div className="stealth-scroll overflow-y-auto px-4 py-3.5">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-2.5 min-w-0">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[7px] bg-amberwarn-soft border border-amberwarn/45 text-amberwarn mt-px">
              <ShieldAlert className="w-4 h-4" strokeWidth={2.1} />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-1.5">
                <h2
                  id="safety-gate-title"
                  className="text-[12.5px] font-semibold tracking-[-0.01em] text-ink-primary"
                >
                  Safety Gate · Konfirmasi Diperlukan
                </h2>
                <span
                  className={[
                    'rounded px-1.5 py-[1px] text-[9px] font-mono font-semibold uppercase tracking-[0.08em] border',
                    isCritical
                      ? 'bg-crimsonstop-soft text-crimsonstop border-crimsonstop/50'
                      : 'bg-amberwarn-soft text-amberwarn border-amberwarn/50',
                  ].join(' ')}
                >
                  {prompt.risk_level}
                </span>
              </div>
              <p className="text-[10px] font-mono uppercase tracking-[0.05em] text-ink-muted truncate mt-0.5">
                {prompt.category.replace(/_/g, ' ')}
                {prompt.window_title ? ` · ${prompt.window_title}` : ''}
              </p>
            </div>
          </div>

          <span className="shrink-0 font-mono text-[9.5px] font-medium tabular-nums text-ink-secondary border border-obsidian-700 rounded px-1.5 py-0.5 bg-obsidian-900">
            STEP {String(prompt.step).padStart(2, '0')}
          </span>
        </div>

        <p className="mt-2.5 text-[11.5px] leading-[1.55] text-ink-secondary">{prompt.reason}</p>

        {/* Monospace action/command inspection well */}
        <div className="mt-2.5 rounded-[7px] bg-obsidian-900 border border-obsidian-700 overflow-hidden">
          <div className="flex items-center justify-between gap-2 px-3 py-1.5 bg-obsidian-925 border-b border-obsidian-700/80 text-[9.5px] font-mono uppercase tracking-[0.08em] text-ink-muted">
            <span className="truncate">
              Aksi Tertunda · <span className="text-ink-secondary">{prompt.action}</span>
            </span>
            {prompt.target_rect && (
              <span className="tabular-nums shrink-0 text-ink-muted">
                RECT [{prompt.target_rect.left}, {prompt.target_rect.top}]
              </span>
            )}
          </div>
          <div className="px-3 py-2">
            <code className="block font-mono text-[11.5px] font-medium text-amberwarn break-all leading-snug">
              {prompt.command_preview || prompt.summary}
            </code>
          </div>
        </div>

        {/* Matched rules pills */}
        {prompt.matched_rules.length > 0 && (
          <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
            <span className="text-[9px] font-mono uppercase tracking-wider text-ink-muted mr-0.5">
              Rules:
            </span>
            {prompt.matched_rules.slice(0, 4).map((rule) => (
              <span
                key={rule}
                className="rounded px-1.5 py-[2px] text-[9.5px] font-mono text-ink-secondary bg-obsidian-900 border border-obsidian-700"
              >
                {rule}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Pinned Decision Action Footer (always visible even at 150% scaling) */}
      <div className="px-4 py-2.5 bg-obsidian-900 border-t border-obsidian-700 flex flex-wrap items-center justify-between gap-2 shrink-0">
        <span className="inline-flex items-center gap-1.5 text-[10px] font-mono text-ink-muted min-w-0">
          <span className="truncate">Dijeda sampai disetujui ·</span>
          <span className="keycap shrink-0">Esc</span>
          <span className="shrink-0">batalkan</span>
        </span>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => onDecision(prompt.confirmation_id, 'reject')}
            className="inline-flex items-center gap-1.5 rounded-[6px] px-3.5 py-1.5 text-[11.5px] font-semibold bg-obsidian-950 text-ink-primary border border-obsidian-600 hover:border-crimsonstop/75 hover:text-crimsonstop hover:bg-crimsonstop-soft transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-crimsonstop"
          >
            <ShieldOff className="w-3.5 h-3.5" strokeWidth={2.1} />
            Tolak
          </button>
          <button
            type="button"
            onClick={() => onDecision(prompt.confirmation_id, 'approve')}
            className="inline-flex items-center gap-1.5 rounded-[6px] px-3.5 py-1.5 text-[11.5px] font-semibold bg-amberwarn-solid text-[#0B0D11] hover:opacity-90 transition-opacity focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-amberwarn"
          >
            <ShieldCheck className="w-3.5 h-3.5" strokeWidth={2.3} />
            Izinkan
          </button>
        </div>
      </div>
    </section>
  );
};
