import React, { useEffect, useState } from 'react';
import {
  BookmarkPlus,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Eye,
  EyeOff,
  History,
  OctagonAlert,
  Pause,
  Play,
  ShieldAlert,
  Trash2,
  X,
  Zap,
} from 'lucide-react';
import { deleteSessionById, fetchSessionDetail, saveSessionAsSkill } from '@/lib/wsClient';
import {
  PHASE_LABELS,
  formatActionBadge,
  type HighlightPayload,
  type SessionRecord,
  type SessionStepSnapshot,
  type SessionSummary,
} from '@/types/protocol';

interface TimeTravelDrawerProps {
  apiUrl: string;
  sessions: SessionSummary[];
  onRefresh: () => void;
  onSkillSaved: () => void;
  onPreviewHighlight: (payload: HighlightPayload | null) => void;
  onClose: () => void;
  initialRecord?: SessionRecord | null;
}

function formatDuration(ms: number): string {
  if (!ms || ms < 1000) return `${Math.round(ms || 0)}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

function formatTimeShort(iso: string): string {
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  } catch {
    return '';
  }
}

export const TimeTravelDrawer: React.FC<TimeTravelDrawerProps> = ({
  apiUrl,
  sessions,
  onRefresh,
  onSkillSaved,
  onPreviewHighlight,
  onClose,
  initialRecord = null,
}) => {
  const [selectedId, setSelectedId] = useState<string | null>(
    initialRecord?.run_id ?? sessions[0]?.run_id ?? null
  );
  const [record, setRecord] = useState<SessionRecord | null>(initialRecord);
  const [loading, setLoading] = useState(false);
  const [cursor, setCursor] = useState(
    initialRecord ? Math.max(0, initialRecord.timeline.length - 1) : 0
  );
  const [playing, setPlaying] = useState(false);
  const [previewAr, setPreviewAr] = useState(false);

  // Convert-to-skill inline form
  const [saveOpen, setSaveOpen] = useState(false);
  const [skillName, setSkillName] = useState('');
  const [saveMsg, setSaveMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedId && sessions.length > 0) {
      setSelectedId(sessions[0].run_id);
    }
  }, [selectedId, sessions]);

  useEffect(() => {
    if (!selectedId) {
      setRecord(null);
      return;
    }
    if (initialRecord && initialRecord.run_id === selectedId) {
      setRecord(initialRecord);
      setCursor(Math.max(0, Math.min(cursor, initialRecord.timeline.length - 1)));
      return;
    }
    let cancelled = false;
    setLoading(true);
    setPlaying(false);
    void fetchSessionDetail(apiUrl, selectedId).then((rec) => {
      if (!cancelled) {
        setRecord(rec);
        setCursor(0);
        setLoading(false);
      }
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [apiUrl, selectedId]);

  const timeline = record?.timeline ?? [];
  const currentFrame: SessionStepSnapshot | null =
    timeline.length > 0 ? timeline[Math.min(cursor, timeline.length - 1)] : null;

  // Auto-scrub playback timer
  useEffect(() => {
    if (!playing || timeline.length <= 1) return;
    const timer = window.setInterval(() => {
      setCursor((prev) => {
        if (prev >= timeline.length - 1) {
          setPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, 900);
    return () => window.clearInterval(timer);
  }, [playing, timeline.length]);

  // Project selected frame onto Window 2 click-through AR Overlay when toggled on
  useEffect(() => {
    if (!previewAr || !currentFrame || !currentFrame.target_rect) {
      onPreviewHighlight(null);
      return;
    }
    onPreviewHighlight({
      visible: true,
      rect: currentFrame.target_rect,
      prev_rect: currentFrame.prev_rect ?? null,
      label: currentFrame.target_label || currentFrame.title,
      instruction: `[REPLAY #${currentFrame.step}] ${currentFrame.detail || currentFrame.title}`,
      step_index: currentFrame.step,
      total_steps: record?.steps_executed ?? null,
      variant:
        currentFrame.phase === 'SAFETY_PAUSE'
          ? 'safety'
          : currentFrame.verified === true
            ? 'verified'
            : currentFrame.verified === false
              ? 'error'
              : 'active',
      target_ref: null,
      action: currentFrame.action,
      action_badge: formatActionBadge(currentFrame.action),
      action_seq: currentFrame.index + 1,
      is_skill_replay: Boolean(record?.skill_slug),
      window_title: currentFrame.window_title,
      mode: record?.mode ?? 'AUTO_ACT',
    });
  }, [previewAr, currentFrame, record, onPreviewHighlight]);

  // Ensure AR preview clears on unmount
  useEffect(() => () => onPreviewHighlight(null), [onPreviewHighlight]);

  const handleDelete = async (runId: string) => {
    const ok = await deleteSessionById(apiUrl, runId);
    if (ok) {
      onPreviewHighlight(null);
      const next = sessions.find((s) => s.run_id !== runId);
      setSelectedId(next?.run_id ?? null);
      if (!next) setRecord(null);
      onRefresh();
    }
  };

  const handleSaveSkill = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!record || !skillName.trim()) return;
    const res = await saveSessionAsSkill(apiUrl, record.run_id, skillName.trim());
    if (res.error) {
      setSaveMsg(res.error);
    } else if (res.skill) {
      setSaveMsg(`Tersimpan sebagai /${res.skill.slug}`);
      setSaveOpen(false);
      setSkillName('');
      onSkillSaved();
    }
  };

  return (
    <section className="hud-no-drag border-t border-obsidian-700 bg-obsidian-900/98 px-4 py-3 animate-card-reveal">
      <div className="flex items-center justify-between gap-2 mb-2.5">
        <div className="flex items-center gap-2 min-w-0">
          <History className="w-3.5 h-3.5 text-cyanice-text shrink-0" strokeWidth={2} />
          <span className="text-[11px] font-semibold uppercase tracking-[0.11em] text-ink-primary truncate">
            Time-Travel Replay Drawer
          </span>
          <span className="hidden sm:inline-block rounded px-1.5 py-[1px] text-[9px] font-mono bg-obsidian-950 border border-obsidian-700 text-ink-muted shrink-0">
            {sessions.length} sesi tersimpan
          </span>
        </div>
        <button
          type="button"
          onClick={() => {
            onPreviewHighlight(null);
            onClose();
          }}
          className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-obsidian-800 transition-colors shrink-0"
          aria-label="Close time-travel replay"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      {sessions.length === 0 ? (
        <div className="rounded-[7px] bg-obsidian-950/80 border border-dashed border-obsidian-700 px-4 py-6 text-center">
          <p className="text-[11px] font-medium text-ink-secondary">
            Belum ada sesi yang direkam.
          </p>
          <p className="text-[10px] font-mono text-ink-muted mt-1">
            Jalankan perintah atau Quick Preset — setiap langkah otomatis tersimpan untuk di-scrub.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          {/* Horizontal session selector rail */}
          <div className="stealth-scroll flex items-stretch gap-1.5 overflow-x-auto pb-1">
            {sessions.slice(0, 12).map((s) => {
              const active = s.run_id === selectedId;
              return (
                <button
                  key={s.run_id}
                  type="button"
                  onClick={() => {
                    setSelectedId(s.run_id);
                    setSaveMsg(null);
                    setSaveOpen(false);
                  }}
                  className={[
                    'shrink-0 w-[192px] text-left rounded-[6px] px-2.5 py-1.5 border transition-colors',
                    active
                      ? 'bg-obsidian-950 border-cyanice text-ink-primary'
                      : 'bg-obsidian-950/60 border-obsidian-700 text-ink-secondary hover:border-obsidian-600',
                  ].join(' ')}
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="inline-flex items-center gap-1 min-w-0">
                      <span
                        className={[
                          'h-1.5 w-1.5 rounded-full shrink-0',
                          s.final_phase === 'COMPLETED'
                            ? 'bg-verified'
                            : s.final_phase === 'ERROR'
                              ? 'bg-crimsonstop'
                              : 'bg-amberwarn',
                        ].join(' ')}
                      />
                      <span className="text-[9.5px] font-mono text-ink-muted tabular-nums truncate">
                        {formatTimeShort(s.ended_at)}
                      </span>
                    </span>
                    {s.tokens_saved_estimate > 0 && (
                      <span className="text-[8.5px] font-mono tabular-nums text-cyanice-text shrink-0">
                        -{s.tokens_saved_estimate}t
                      </span>
                    )}
                  </div>
                  <p className="text-[10.5px] font-medium text-ink-primary truncate mt-0.5">
                    {s.skill_slug &&
                    !s.prompt.trimStart().toLowerCase().startsWith(`/${s.skill_slug.toLowerCase()}`)
                      ? `/${s.skill_slug} · `
                      : ''}
                    {s.prompt}
                  </p>
                  <div className="mt-0.5 flex items-center gap-1.5 text-[8.5px] font-mono text-ink-muted">
                    <span>{s.steps_executed} step</span>
                    <span>·</span>
                    <span>{formatDuration(s.duration_ms)}</span>
                    {s.replan_count > 0 && (
                      <span className="text-crimsonstop">· {s.replan_count} replan</span>
                    )}
                  </div>
                </button>
              );
            })}
          </div>

          {loading ? (
            <div className="rounded-[7px] bg-obsidian-950 border border-obsidian-700 py-6 text-center text-[10.5px] font-mono text-ink-muted">
              Memuat timeline sesi…
            </div>
          ) : record ? (
            <div className="rounded-[8px] bg-obsidian-950 border border-obsidian-700 p-3 space-y-2.5">
              {/* Session header metrics + actions */}
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-obsidian-700/80">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5 min-w-0">
                    {record.final_phase === 'COMPLETED' ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-verified shrink-0" />
                    ) : record.final_phase === 'ERROR' ? (
                      <OctagonAlert className="w-3.5 h-3.5 text-crimsonstop shrink-0" />
                    ) : (
                      <ShieldAlert className="w-3.5 h-3.5 text-amberwarn shrink-0" />
                    )}
                    <span className="text-[11px] font-semibold text-ink-primary truncate">
                      {record.prompt}
                    </span>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-[9.5px] font-mono text-ink-muted tabular-nums">
                    <span>{record.mode}</span>
                    <span>·</span>
                    <span>{record.steps_executed} steps</span>
                    <span>·</span>
                    <span className="inline-flex items-center gap-0.5 text-cyanice-text">
                      <Zap className="w-2.5 h-2.5" />-{record.metrics.tokens_saved_estimate}t saved
                    </span>
                    <span>·</span>
                    <span>{record.metrics.tokens_used}t used</span>
                    {record.replan_prompts.length > 0 && (
                      <span className="text-crimsonstop">
                        · {record.replan_prompts.length} voice replan
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-1 shrink-0">
                  <button
                    type="button"
                    onClick={() => setPreviewAr((v) => !v)}
                    title="Proyeksikan langkah ke AR Overlay Window 2"
                    className={[
                      'inline-flex items-center gap-1 rounded px-2 py-1 text-[9.5px] font-mono border transition-colors',
                      previewAr
                        ? 'bg-cyanice-soft text-cyanice-text border-cyanice/55'
                        : 'bg-obsidian-900 text-ink-secondary border-obsidian-700 hover:text-ink-primary',
                    ].join(' ')}
                  >
                    {previewAr ? <Eye className="w-3 h-3" /> : <EyeOff className="w-3 h-3" />}
                    AR
                  </button>
                  {record.recorded_skill_steps.length > 0 && (
                    <button
                      type="button"
                      onClick={() => {
                        setSaveOpen((v) => !v);
                        setSkillName(record.prompt.slice(0, 32));
                      }}
                      className="inline-flex items-center gap-1 rounded px-2 py-1 text-[9.5px] font-mono bg-obsidian-900 text-ink-secondary border border-obsidian-700 hover:text-cyanice-text hover:border-cyanice/50 transition-colors"
                    >
                      <BookmarkPlus className="w-3 h-3" />
                      Save Skill
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => void handleDelete(record.run_id)}
                    title="Hapus sesi"
                    className="p-1 rounded text-ink-muted hover:text-crimsonstop hover:bg-crimsonstop-soft transition-colors"
                  >
                    <Trash2 className="w-3 h-3" />
                  </button>
                </div>
              </div>

              {saveOpen && (
                <form
                  onSubmit={(e) => void handleSaveSkill(e)}
                  className="flex items-center gap-1.5 rounded-[5px] bg-obsidian-900 border border-obsidian-700 p-1.5"
                >
                  <input
                    type="text"
                    value={skillName}
                    onChange={(e) => setSkillName(e.target.value)}
                    placeholder="Nama skill dari sesi ini…"
                    className="flex-1 min-w-0 bg-obsidian-950 border border-obsidian-700 rounded px-2 py-1 text-[10.5px] text-ink-primary focus:outline-none focus:border-cyanice"
                  />
                  <button
                    type="submit"
                    disabled={!skillName.trim()}
                    className="rounded px-2.5 py-1 text-[10px] font-semibold bg-cyanice text-ink-onaccent disabled:opacity-40"
                  >
                    Simpan
                  </button>
                </form>
              )}

              {saveMsg && (
                <div className="text-[9.5px] font-mono text-verified">{saveMsg}</div>
              )}

              {/* Scrubber bar + step controls */}
              {timeline.length > 0 ? (
                <>
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          if (!playing && cursor >= timeline.length - 1) setCursor(0);
                          setPlaying((v) => !v);
                        }}
                        className="inline-flex h-6 w-6 items-center justify-center rounded-[5px] bg-cyanice text-ink-onaccent hover:bg-cyanice-bright transition-colors shrink-0"
                        title={playing ? 'Pause auto-scrub' : 'Play timeline'}
                      >
                        {playing ? (
                          <Pause className="w-3 h-3 fill-current" />
                        ) : (
                          <Play className="w-3 h-3 fill-current" />
                        )}
                      </button>
                      <button
                        type="button"
                        disabled={cursor <= 0}
                        onClick={() => {
                          setPlaying(false);
                          setCursor((c) => Math.max(0, c - 1));
                        }}
                        className="inline-flex h-6 w-6 items-center justify-center rounded-[5px] bg-obsidian-900 border border-obsidian-700 text-ink-secondary hover:text-ink-primary disabled:opacity-35 shrink-0"
                      >
                        <ChevronLeft className="w-3.5 h-3.5" />
                      </button>

                      <input
                        type="range"
                        min={0}
                        max={Math.max(0, timeline.length - 1)}
                        value={cursor}
                        onChange={(e) => {
                          setPlaying(false);
                          setCursor(Number(e.target.value));
                        }}
                        aria-label="Scrub session timeline"
                        className="ghost-scrubber flex-1"
                      />

                      <button
                        type="button"
                        disabled={cursor >= timeline.length - 1}
                        onClick={() => {
                          setPlaying(false);
                          setCursor((c) => Math.min(timeline.length - 1, c + 1));
                        }}
                        className="inline-flex h-6 w-6 items-center justify-center rounded-[5px] bg-obsidian-900 border border-obsidian-700 text-ink-secondary hover:text-ink-primary disabled:opacity-35 shrink-0"
                      >
                        <ChevronRight className="w-3.5 h-3.5" />
                      </button>
                      <span className="font-mono text-[9.5px] tabular-nums text-ink-secondary shrink-0 w-12 text-right">
                        {String(cursor + 1).padStart(2, '0')}/
                        {String(timeline.length).padStart(2, '0')}
                      </span>
                    </div>

                    {/* Clickable phase ticks */}
                    <div className="flex items-center gap-1">
                      {timeline.map((fr, idx) => {
                        const isCur = idx === cursor;
                        const color =
                          fr.phase === 'SAFETY_PAUSE'
                            ? 'bg-amberwarn'
                            : fr.verified === true || fr.phase === 'COMPLETED'
                              ? 'bg-verified'
                              : fr.verified === false || fr.phase === 'ERROR'
                                ? 'bg-crimsonstop'
                                : 'bg-cyanice';
                        return (
                          <button
                            key={fr.index}
                            type="button"
                            onClick={() => {
                              setPlaying(false);
                              setCursor(idx);
                            }}
                            title={`#${fr.step} · ${fr.title}`}
                            className={[
                              'h-1.5 flex-1 rounded-full transition-all',
                              color,
                              isCur ? 'opacity-100 scale-y-150' : 'opacity-30 hover:opacity-65',
                            ].join(' ')}
                          />
                        );
                      })}
                    </div>
                  </div>

                  {/* Selected Step Snapshot Card + Optional Thumbnail / Mini-Map */}
                  {currentFrame && (
                    <div className="grid grid-cols-12 gap-2.5 rounded-[6px] bg-obsidian-900 border border-obsidian-700 p-2.5">
                      <div className="col-span-12 sm:col-span-8 min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-[9.5px] font-semibold tabular-nums text-ink-muted">
                            STEP {String(currentFrame.step).padStart(2, '0')}
                          </span>
                          <span className="rounded px-1.5 py-px text-[8.5px] font-mono font-semibold uppercase bg-cyanice-soft text-cyanice-text border border-cyanice/35">
                            {PHASE_LABELS[currentFrame.phase]}
                          </span>
                          {currentFrame.action && (
                            <span className="rounded px-1 py-px text-[8px] font-mono uppercase bg-obsidian-950 text-ink-secondary border border-obsidian-700">
                              {formatActionBadge(currentFrame.action)}
                            </span>
                          )}
                          <span className="rounded px-1 py-px text-[8px] font-mono uppercase bg-obsidian-950 text-ink-muted border border-obsidian-700">
                            {currentFrame.source}
                          </span>
                        </div>
                        <div className="text-[11.5px] font-semibold text-ink-primary truncate">
                          {currentFrame.title}
                        </div>
                        {currentFrame.detail && (
                          <p className="text-[10.5px] text-ink-secondary leading-snug line-clamp-2">
                            {currentFrame.detail}
                          </p>
                        )}
                        <div className="pt-1 flex flex-wrap items-center gap-2 text-[9px] font-mono text-ink-muted tabular-nums">
                          {currentFrame.window_title && (
                            <span className="truncate max-w-[180px]">
                              {currentFrame.window_title}
                            </span>
                          )}
                          {currentFrame.tokens_saved_estimate > 0 && (
                            <span className="text-cyanice-text">
                              -{currentFrame.tokens_saved_estimate}t saved
                            </span>
                          )}
                          {currentFrame.duration_ms > 0 && (
                            <span>{Math.round(currentFrame.duration_ms)}ms</span>
                          )}
                          <span>{formatTimeShort(currentFrame.timestamp)}</span>
                        </div>
                      </div>

                      {/* Thumbnail or Schematic Coordinate Vector Mini-Map */}
                      <div className="col-span-12 sm:col-span-4 flex items-center justify-center rounded-[5px] bg-obsidian-950 border border-obsidian-700 overflow-hidden h-[84px]">
                        {currentFrame.thumbnail_data_url ? (
                          <img
                            src={currentFrame.thumbnail_data_url}
                            alt={`Step ${currentFrame.step} snapshot`}
                            className="w-full h-full object-cover"
                          />
                        ) : (
                          <CoordinateMiniMap frame={currentFrame} />
                        )}
                      </div>
                    </div>
                  )}
                </>
              ) : (
                <div className="text-[10px] font-mono text-ink-muted py-2 text-center">
                  Sesi ini tidak memiliki event timeline.
                </div>
              )}
            </div>
          ) : null}
        </div>
      )}
    </section>
  );
};

const CoordinateMiniMap: React.FC<{ frame: SessionStepSnapshot }> = ({ frame }) => {
  const rect = frame.target_rect;
  const prev = frame.prev_rect;
  const vw = 1920;
  const vh = 1080;
  const scaleX = (x: number) => Math.max(4, Math.min(156, (x / vw) * 160));
  const scaleY = (y: number) => Math.max(4, Math.min(76, (y / vh) * 80));

  return (
    <svg viewBox="0 0 160 80" className="w-full h-full">
      <rect width="160" height="80" fill="rgb(var(--g-950))" />
      <line x1="0" y1="40" x2="160" y2="40" stroke="rgb(var(--g-800))" strokeWidth="0.6" />
      <line x1="80" y1="0" x2="80" y2="80" stroke="rgb(var(--g-800))" strokeWidth="0.6" />
      {prev && rect && (
        <>
          <circle
            cx={scaleX((prev.left + prev.right) / 2)}
            cy={scaleY((prev.top + prev.bottom) / 2)}
            r="2.2"
            fill="rgb(var(--g-accent-secondary))"
          />
          <line
            x1={scaleX((prev.left + prev.right) / 2)}
            y1={scaleY((prev.top + prev.bottom) / 2)}
            x2={scaleX((rect.left + rect.right) / 2)}
            y2={scaleY((rect.top + rect.bottom) / 2)}
            stroke="rgb(var(--g-accent))"
            strokeWidth="1.1"
            strokeDasharray="3 2"
          />
        </>
      )}
      {rect ? (
        <>
          <rect
            x={scaleX(rect.left)}
            y={scaleY(rect.top)}
            width={Math.max(8, scaleX(rect.right) - scaleX(rect.left))}
            height={Math.max(6, scaleY(rect.bottom) - scaleY(rect.top))}
            fill="var(--g-accent-soft)"
            stroke="rgb(var(--g-accent))"
            strokeWidth="1.2"
            rx="1"
          />
          <text
            x="6"
            y="74"
            fontSize="7"
            fill="rgb(var(--g-ink-muted))"
            fontFamily="'JetBrains Mono Variable', Consolas, monospace"
          >
            [{rect.left},{rect.top}]
          </text>
        </>
      ) : (
        <text
          x="80"
          y="43"
          textAnchor="middle"
          fontSize="7.5"
          fill="rgb(var(--g-ink-muted))"
          fontFamily="'JetBrains Mono Variable', Consolas, monospace"
        >
          NO RECT · {frame.phase}
        </text>
      )}
    </svg>
  );
};
