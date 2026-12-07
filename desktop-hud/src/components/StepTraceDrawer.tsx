import React from 'react';
import { CheckCircle2, ShieldAlert, Sparkles, Terminal, XCircle, Zap } from 'lucide-react';
import type { StepTraceEntry } from '@/types/protocol';

interface StepTraceDrawerProps {
  entries: StepTraceEntry[];
  maxHeightClass?: string;
}

export const StepTraceDrawer: React.FC<StepTraceDrawerProps> = ({
  entries,
  maxHeightClass = 'max-h-[248px]',
}) => {
  if (entries.length === 0) {
    return (
      <div className="hud-no-drag mt-2 rounded-lg obsidian-shell px-3.5 py-4 text-center text-[11px] font-mono text-ink-muted animate-panel-in">
        Belum ada jejak langkah untuk sesi ini.
      </div>
    );
  }

  return (
    <div className="hud-no-drag mt-2 rounded-lg obsidian-shell overflow-hidden animate-panel-in">
      <div className="flex items-center justify-between px-3 py-1.5 bg-obsidian-900 border-b border-obsidian-700">
        <span className="text-[10px] font-mono uppercase tracking-[0.12em] text-ink-secondary">
          Live Execution Trace
        </span>
        <span className="text-[10px] font-mono tabular-nums text-ink-muted">
          {entries.length} events
        </span>
      </div>

      <div className={`stealth-scroll overflow-y-auto divide-y divide-obsidian-700/60 ${maxHeightClass}`}>
        {entries.map((entry, idx) => (
          <div
            key={`${entry.step}-${entry.phase}-${idx}`}
            className="flex items-start gap-2.5 px-3 py-2 text-[11px] hover:bg-obsidian-900/60 transition-colors"
          >
            <span className="mt-0.5 shrink-0 font-mono text-[10px] tabular-nums text-ink-muted w-6">
              #{String(entry.step).padStart(2, '0')}
            </span>

            <span className="mt-0.5 shrink-0">{renderIcon(entry)}</span>

            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-1.5">
                <span className="font-medium text-ink-primary truncate">{entry.title}</span>
                {entry.source === 'local' && (
                  <span className="shrink-0 rounded px-1 py-px text-[9px] font-mono uppercase bg-cyanice-soft text-cyanice border border-cyanice/30">
                    0-tok
                  </span>
                )}
                {entry.source === 'safety' && (
                  <span className="shrink-0 rounded px-1 py-px text-[9px] font-mono uppercase bg-amberwarn-soft text-amberwarn border border-amberwarn/35">
                    gate
                  </span>
                )}
                {entry.source === 'mock' && (
                  <span className="shrink-0 rounded px-1 py-px text-[9px] font-mono uppercase bg-obsidian-800 text-ink-secondary border border-obsidian-700">
                    mock
                  </span>
                )}
              </div>
              {entry.detail && (
                <p className="text-[10.5px] text-ink-secondary truncate mt-0.5">{entry.detail}</p>
              )}
            </div>

            <div className="shrink-0 text-right font-mono text-[9.5px] tabular-nums text-ink-muted">
              {entry.tokens_saved_estimate > 0 ? (
                <span className="text-cyanice">-{entry.tokens_saved_estimate}t</span>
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
  if (entry.source === 'local') {
    return <Zap className="w-3.5 h-3.5 text-cyanice" strokeWidth={2} />;
  }
  if (entry.source === 'llm' || entry.source === 'mock') {
    return <Sparkles className="w-3.5 h-3.5 text-ink-secondary" strokeWidth={1.8} />;
  }
  return <Terminal className="w-3.5 h-3.5 text-ink-muted" strokeWidth={1.8} />;
}
