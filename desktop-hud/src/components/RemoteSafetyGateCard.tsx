import React from 'react';
import { ShieldAlert, ShieldCheck, ShieldOff, Smartphone } from 'lucide-react';
import type { RemoteSafetyEvent } from '@/types/protocol';

interface RemoteSafetyGateCardProps {
  event: RemoteSafetyEvent;
  deviceModel?: string;
  onDecision: (decision: 'approve' | 'reject', confirmationId?: string) => void;
  busy?: boolean;
}

export const RemoteSafetyGateCard: React.FC<RemoteSafetyGateCardProps> = ({
  event,
  deviceModel,
  onDecision,
  busy = false,
}) => {
  const isCritical = event.risk_level === 'CRITICAL';

  return (
    <section
      role="alertdialog"
      aria-labelledby="remote-safety-gate-title"
      className="hud-no-drag mt-2 rounded-[10px] bg-obsidian-950/[0.985] border border-amberwarn/65 shadow-safety overflow-hidden animate-card-reveal max-h-[calc(100vh-84px)] flex flex-col"
    >
      {/* Top amber safety hairline */}
      <div className="h-[2px] w-full bg-amberwarn-solid shrink-0" />

      <div className="stealth-scroll overflow-y-auto px-4 py-3">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-2.5 min-w-0">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[7px] bg-amberwarn-soft border border-amberwarn/45 text-amberwarn mt-px">
              <ShieldAlert className="w-4 h-4" strokeWidth={2.1} />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-1.5">
                <h2
                  id="remote-safety-gate-title"
                  className="text-[12.5px] font-semibold tracking-[-0.01em] text-ink-primary"
                >
                  Remote Android Safety Gate
                </h2>
                <span
                  className={[
                    'rounded px-1.5 py-[1px] text-[9px] font-mono font-semibold uppercase tracking-[0.08em] border',
                    isCritical
                      ? 'bg-crimsonstop-soft text-crimsonstop border-crimsonstop/50'
                      : 'bg-amberwarn-soft text-amberwarn border-amberwarn/50',
                  ].join(' ')}
                >
                  {event.risk_level}
                </span>
                <span className="inline-flex items-center gap-1 rounded px-1.5 py-[1px] text-[9px] font-mono uppercase bg-obsidian-900 text-cyanice-text border border-obsidian-700">
                  <Smartphone className="w-2.5 h-2.5" />
                  {event.event_type === 'GUARDIAN_ALERT' ? 'GUARDIAN' : 'SAFETY PAUSE'}
                </span>
              </div>
              <p className="text-[10px] font-mono uppercase tracking-[0.05em] text-ink-muted truncate mt-0.5">
                {deviceModel || 'DroidPilot Android'}
                {event.package_name ? ` · ${event.package_name}` : ''}
              </p>
            </div>
          </div>

          <span className="shrink-0 font-mono text-[9.5px] font-medium text-ink-secondary border border-obsidian-700 rounded px-1.5 py-0.5 bg-obsidian-900">
            MESH v3.1
          </span>
        </div>

        <p className="mt-2 text-[11.5px] leading-[1.5] text-ink-secondary">{event.reason}</p>

        {/* Monospace Android action preview */}
        {(event.action_summary || event.target_label) && (
          <div className="mt-2.5 rounded-[7px] bg-obsidian-900 border border-obsidian-700 overflow-hidden">
            <div className="flex items-center justify-between gap-2 px-3 py-1 bg-obsidian-925 border-b border-obsidian-700/80 text-[9.5px] font-mono uppercase tracking-[0.08em] text-ink-muted">
              <span className="truncate">
                Android Action Pending
                {event.target_label ? ` · ${event.target_label}` : ''}
              </span>
              <span className="shrink-0 text-amberwarn">SAFETYGUARD ACTIVE</span>
            </div>
            <div className="px-3 py-2">
              <code className="block font-mono text-[11.5px] font-medium text-amberwarn break-all leading-snug">
                {event.action_summary || event.target_label}
              </code>
            </div>
          </div>
        )}
      </div>

      {/* Pinned Decision Action Footer (visible across 100/125/150% DPI scaling) */}
      <div className="px-4 py-2.5 bg-obsidian-900 border-t border-obsidian-700 flex flex-wrap items-center justify-between gap-2 shrink-0">
        <span className="inline-flex items-center gap-1.5 text-[10px] font-mono text-ink-muted min-w-0">
          <span className="truncate">Mirrored from DroidPilot ·</span>
          <span className="keycap shrink-0">Esc</span>
          <span className="shrink-0">STOP</span>
        </span>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            disabled={busy}
            onClick={() => onDecision('reject', event.confirmation_id)}
            className="inline-flex items-center gap-1.5 rounded-[6px] px-3 py-1.5 text-[11.5px] font-semibold bg-obsidian-950 text-ink-primary border border-obsidian-600 hover:border-crimsonstop/75 hover:text-crimsonstop hover:bg-crimsonstop-soft transition-colors disabled:opacity-45"
          >
            <ShieldOff className="w-3.5 h-3.5" strokeWidth={2.1} />
            Cancel (STOP)
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onDecision('approve', event.confirmation_id)}
            className="inline-flex items-center gap-1.5 rounded-[6px] px-3 py-1.5 text-[11.5px] font-semibold bg-amberwarn-solid text-[#0B0D11] hover:opacity-90 transition-opacity disabled:opacity-45"
          >
            <ShieldCheck className="w-3.5 h-3.5" strokeWidth={2.3} />
            Approve Android
          </button>
        </div>
      </div>
    </section>
  );
};
