import React from 'react';
import {
  BookmarkCheck,
  CheckCircle2,
  Mic,
  ShieldAlert,
  Smartphone,
  Sparkles,
  Terminal,
  XCircle,
  Zap,
} from 'lucide-react';
import type { StepTraceEntry } from '@/types/protocol';

interface StepTraceDrawerProps {
  entries: StepTraceEntry[];
  maxHeightClass?: string;
}

export const StepTraceDrawer: React.FC<StepTraceDrawerProps> = ({
  entries,
  maxHeightClass = 'max-h-[min(248px,calc(100vh-110px))]',
}) => {
  if (entries.length === 0) {
    return (
      <div className="hud-no-drag mt-2 rounded-[10px] obsidian-shell px-3.5 py-4 text-center text-[11px] font-mono text-ink-muted animate-card-reveal">
        Belum ada jejak langkah untuk sesi ini.
      </div>
    );
  }

  return (
    <div className="hud-no-drag mt-2 rounded-[10px] obsidian-shell overflow-hidden animate-card-reveal">
      <div className="flex items-center justify-between px-3 py-1.5 bg-obsidian-900 border-b border-obsidian-700">
        <span className="text-[9.5px] font-mono font-semibold uppercase tracking-[0.13em] text-ink-secondary">
          Live Execution Trace
        </span>
        <span className="text-[9.5px] font-mono tabular-nums text-ink-muted">
          {entries.length} events
        </span>
      </div>

      <div
        className={`stealth-scroll overflow-y-auto divide-y divide-obsidian-700/65 ${maxHeightClass}`}
      >
        {entries.map((entry, idx) => (
          <div
            key={`${entry.step}-${entry.phase}-${idx}`}
            className="flex items-start gap-2.5 px-3 py-2 text-[11px] hover:bg-obsidian-900/65 transition-colors"
          >
            <span className="mt-0.5 shrink-0 font-mono text-[10px] tabular-nums text-ink-muted w-6">
              #{String(entry.step).padStart(2, '0')}
            </span>

            <span className="mt-0.5 shrink-0">{renderIcon(entry)}</span>

            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-1.5 min-w-0">
                <span className="font-medium text-ink-primary truncate">{entry.title}</span>
                {entry.source === 'local' && (
                  <span className="shrink-0 rounded px-1 py-px text-[8.5px] font-mono font-semibold uppercase bg-cyanice-soft text-cyanice-text border border-cyanice/35">
                    0-tok
                  </span>
                )}
                {entry.source === 'skill' && (
                  <span className="shrink-0 rounded px-1 py-px text-[8.5px] font-mono font-semibold uppercase bg-verified-soft text-verified border border-verified/40">
                    skill
                  </span>
                )}
                {entry.source === 'user' && (
                  <span className="shrink-0 rounded px-1 py-px text-[8.5px] font-mono font-semibold uppercase bg-crimsonstop-soft text-crimsonstop border border-crimsonstop/40">
                    user
                  </span>
                )}
                {entry.source === 'safety' && (
                  <span className="shrink-0 rounded px-1 py-px text-[8.5px] font-mono font-semibold uppercase bg-amberwarn-soft text-amberwarn border border-amberwarn/40">
                    gate
                  </span>
                )}
                {entry.source === 'mock' && (
                  <span className="shrink-0 rounded px-1 py-px text-[8.5px] font-mono uppercase bg-obsidian-800 text-ink-secondary border border-obsidian-700">
                    mock
                  </span>
                )}
                {entry.source === 'mesh' && (
                  <span className="shrink-0 rounded px-1 py-px text-[8.5px] font-mono font-semibold uppercase bg-cyanice-soft text-cyanice-text border border-cyanice/45">
                    mesh
                  </span>
                )}
              </div>
              {entry.detail && (
                <p className="text-[10.5px] text-ink-secondary truncate mt-0.5 leading-snug">
                  {entry.detail}
                </p>
              )}
            </div>

            <div className="shrink-0 text-right font-mono text-[9.5px] tabular-nums text-ink-muted pl-1">
              {entry.tokens_saved_estimate > 0 ? (
                <span className="text-cyanice-text font-medium">
                  -{entry.tokens_saved_estimate}t
                </span>
              ) : entry.tokens_used > 0 ? (
                <span>{entry.tokens_used}t</span>
              ) : entry.duration_ms > 0 ? (
                <span>{Math.round(entry.duration_ms)}ms</span>
              ) : null}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

function renderIcon(entry: StepTraceEntry): React.ReactNode {
  if (entry.phase === 'SAFETY_PAUSE') {
    return <ShieldAlert className="w-3.5 h-3.5 text-amberwarn" strokeWidth={2} />;
  }
  if (entry.verified === true || entry.phase === 'COMPLETED') {
    return <CheckCircle2 className="w-3.5 h-3.5 text-verified" strokeWidth={2} />;
  }
  if (entry.verified === false || entry.phase === 'ERROR') {
    return <XCircle className="w-3.5 h-3.5 text-crimsonstop" strokeWidth={2} />;
  }
  if (entry.source === 'skill') {
    return <BookmarkCheck className="w-3.5 h-3.5 text-verified" strokeWidth={2} />;
  }
  if (entry.source === 'user') {
    return <Mic className="w-3.5 h-3.5 text-crimsonstop" strokeWidth={2} />;
  }
  if (entry.source === 'mesh') {
    return <Smartphone className="w-3.5 h-3.5 text-cyanice-text" strokeWidth={2} />;
  }
  if (entry.source === 'local') {
    return <Zap className="w-3.5 h-3.5 text-cyanice-text" strokeWidth={2} />;
  }
  if (entry.source === 'llm' || entry.source === 'mock') {
    return <Sparkles className="w-3.5 h-3.5 text-ink-secondary" strokeWidth={1.8} />;
  }
  return <Terminal className="w-3.5 h-3.5 text-ink-muted" strokeWidth={1.8} />;
}
