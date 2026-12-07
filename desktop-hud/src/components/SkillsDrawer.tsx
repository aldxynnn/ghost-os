import React, { useState } from 'react';
import {
  Bookmark,
  ChevronDown,
  ChevronRight,
  Circle,
  Crosshair,
  FolderOpen,
  Play,
  Plus,
  Square,
  Trash2,
  Undo2,
  X,
} from 'lucide-react';
import {
  appendSkillStep,
  deleteSkillBySlug,
  fetchSkillDetail,
  startSkillRecording,
  stopSkillRecording,
  undoSkillRecordingStep,
} from '@/lib/wsClient';
import {
  formatActionBadge,
  type ActionType,
  type RecordingStatus,
  type SkillDefinition,
  type SkillSummary,
} from '@/types/protocol';

interface SkillsDrawerProps {
  apiUrl: string;
  skills: SkillSummary[];
  recording: RecordingStatus;
  storageDir: string;
  onRefresh: () => void;
  onRunSkill: (slug: string) => void;
  onClose: () => void;
  disabled?: boolean;
  initialExpandedSkill?: SkillDefinition | null;
}

const STEP_ACTIONS: ActionType[] = ['click', 'type', 'hotkey', 'open_app', 'scroll', 'wait'];

export const SkillsDrawer: React.FC<SkillsDrawerProps> = ({
  apiUrl,
  skills,
  recording,
  storageDir,
  onRefresh,
  onRunSkill,
  onClose,
  disabled = false,
  initialExpandedSkill = null,
}) => {
  const [nameInput, setNameInput] = useState('');
  const [descInput, setDescInput] = useState('');
  const [watchOs, setWatchOs] = useState(true);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  // Manual step composer when recording
  const [stepAction, setStepAction] = useState<ActionType>('click');
  const [stepTarget, setStepTarget] = useState('');
  const [stepText, setStepText] = useState('');
  const [stepKeys, setStepKeys] = useState('ctrl+s');

  // Expanded skill detail viewer
  const [expandedSlug, setExpandedSlug] = useState<string | null>(
    initialExpandedSkill?.slug ?? null
  );
  const [expandedDetail, setExpandedDetail] = useState<SkillDefinition | null>(
    initialExpandedSkill
  );

  const handleStartRecord = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!nameInput.trim()) return;
    setBusy(true);
    setFeedback(null);
    const res = await startSkillRecording(apiUrl, {
      name: nameInput.trim(),
      description: descInput.trim(),
      tags: ['recorded'],
      watch_os: watchOs,
    });
    if (res.error) {
      setFeedback(res.error);
    } else {
      setNameInput('');
      setDescInput('');
      onRefresh();
    }
    setBusy(false);
  };

  const handleCaptureFocus = async () => {
    setBusy(true);
    setFeedback(null);
    const res = await appendSkillStep(apiUrl, {
      action: stepAction === 'type' ? 'type' : 'click',
      text: stepAction === 'type' ? stepText || '{{args}}' : undefined,
      capture_focused: true,
    });
    if (res.error) setFeedback(res.error);
    else onRefresh();
    setBusy(false);
  };

  const handleAddManualStep = async () => {
    setBusy(true);
    setFeedback(null);
    const keys =
      stepAction === 'hotkey'
        ? stepKeys
            .split('+')
            .map((k) => k.trim().toLowerCase())
            .filter(Boolean)
        : undefined;
    const res = await appendSkillStep(apiUrl, {
      action: stepAction,
      target_label: stepTarget.trim() || (stepAction === 'hotkey' ? stepKeys.toUpperCase() : ''),
      text: stepAction === 'type' ? stepText || '{{args}}' : undefined,
      keys,
      app_name: stepAction === 'open_app' ? stepTarget.trim() || 'notepad.exe' : undefined,
    });
    if (res.error) {
      setFeedback(res.error);
    } else {
      setStepTarget('');
      setStepText('');
      onRefresh();
    }
    setBusy(false);
  };

  const handleUndo = async () => {
    setBusy(true);
    await undoSkillRecordingStep(apiUrl);
    onRefresh();
    setBusy(false);
  };

  const handleStop = async (save: boolean) => {
    setBusy(true);
    setFeedback(null);
    const res = await stopSkillRecording(apiUrl, save);
    if (res.error) {
      setFeedback(res.error);
    } else {
      if (res.skill) {
        setFeedback(`Tersimpan sebagai /${res.skill.slug} (${res.skill.steps.length} langkah).`);
      }
      onRefresh();
    }
    setBusy(false);
  };

  const handleDelete = async (slug: string) => {
    setBusy(true);
    const ok = await deleteSkillBySlug(apiUrl, slug);
    if (ok) {
      if (expandedSlug === slug) {
        setExpandedSlug(null);
        setExpandedDetail(null);
      }
      onRefresh();
    }
    setBusy(false);
  };

  const handleToggleExpand = async (slug: string) => {
    if (expandedSlug === slug) {
      setExpandedSlug(null);
      setExpandedDetail(null);
      return;
    }
    setExpandedSlug(slug);
    const detail = await fetchSkillDetail(apiUrl, slug);
    setExpandedDetail(detail);
  };

  return (
    <section className="hud-no-drag border-t border-obsidian-700 bg-obsidian-900/98 px-4 py-3 animate-card-reveal">
      {/* Header */}
      <div className="flex items-center justify-between gap-2 mb-2.5">
        <div className="flex items-center gap-2 min-w-0">
          <Bookmark className="w-3.5 h-3.5 text-cyanice-text shrink-0" strokeWidth={2} />
          <span className="text-[11px] font-semibold uppercase tracking-[0.11em] text-ink-primary truncate">
            Semantic Skill Recorder &amp; Replay
          </span>
          <span className="hidden sm:inline-flex items-center gap-1 rounded px-1.5 py-[1px] text-[9px] font-mono bg-obsidian-950 border border-obsidian-700 text-ink-muted shrink-0">
            0-token · UIA + coords
          </span>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-obsidian-800 transition-colors shrink-0"
          aria-label="Close skills drawer"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Recorder control panel */}
      {!recording.recording ? (
        <form
          onSubmit={(e) => void handleStartRecord(e)}
          className="rounded-[7px] bg-obsidian-950 border border-obsidian-700 p-2.5 mb-2.5"
        >
          <div className="flex flex-wrap items-center gap-1.5">
            <input
              type="text"
              value={nameInput}
              disabled={disabled || busy}
              onChange={(e) => setNameInput(e.target.value)}
              placeholder="Nama skill baru (mis: Draft Release Notes)"
              className="flex-1 min-w-[170px] rounded-[5px] bg-obsidian-900 border border-obsidian-700 px-2.5 py-1.5 text-[11px] text-ink-primary placeholder:text-ink-muted focus:outline-none focus:border-cyanice"
            />
            <input
              type="text"
              value={descInput}
              disabled={disabled || busy}
              onChange={(e) => setDescInput(e.target.value)}
              placeholder="Deskripsi singkat (opsional)"
              className="w-44 rounded-[5px] bg-obsidian-900 border border-obsidian-700 px-2 py-1.5 text-[10.5px] text-ink-primary placeholder:text-ink-muted focus:outline-none focus:border-cyanice"
            />
            <button
              type="submit"
              disabled={disabled || busy || !nameInput.trim()}
              className="inline-flex items-center gap-1.5 rounded-[5px] px-2.5 py-1.5 text-[10.5px] font-semibold bg-crimsonstop-soft text-crimsonstop border border-crimsonstop/55 hover:bg-crimsonstop hover:text-white transition-colors disabled:opacity-40 shrink-0"
            >
              <Circle className="w-2.5 h-2.5 fill-current" />
              Rekam Skill
            </button>
          </div>
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[9.5px] font-mono text-ink-muted">
            <label className="inline-flex items-center gap-1.5 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={watchOs}
                onChange={(e) => setWatchOs(e.target.checked)}
                className="accent-cyanice rounded"
              />
              <span>Auto-capture klik Windows (UIA + fallback koordinat)</span>
            </label>
            <span className="truncate">
              Panggil cepat: <code className="text-cyanice-text">/nama-skill</code>
            </span>
          </div>
        </form>
      ) : (
        <div className="rounded-[7px] bg-obsidian-950 border border-crimsonstop/60 p-2.5 mb-2.5 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <span className="h-2 w-2 rounded-full bg-crimsonstop animate-pulse-subtle shrink-0" />
              <span className="text-[11px] font-semibold text-ink-primary truncate">
                REC · {recording.name}
              </span>
              <span className="font-mono text-[9.5px] text-cyanice-text bg-cyanice-soft border border-cyanice/35 rounded px-1.5 py-px shrink-0">
                /{recording.slug}
              </span>
              <span className="font-mono text-[9.5px] tabular-nums text-ink-muted shrink-0">
                {recording.step_count} step
              </span>
            </div>
            <div className="flex items-center gap-1 shrink-0">
              <button
                type="button"
                disabled={busy || recording.step_count === 0}
                onClick={() => void handleUndo()}
                title="Undo langkah terakhir"
                className="inline-flex items-center gap-1 rounded px-1.5 py-1 text-[9.5px] font-mono text-ink-secondary bg-obsidian-900 border border-obsidian-700 hover:text-ink-primary disabled:opacity-35"
              >
                <Undo2 className="w-2.5 h-2.5" />
                Undo
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleStop(false)}
                className="rounded px-2 py-1 text-[9.5px] font-mono text-ink-secondary bg-obsidian-900 border border-obsidian-700 hover:text-crimsonstop hover:border-crimsonstop/50"
              >
                Batal
              </button>
              <button
                type="button"
                disabled={busy || recording.step_count === 0}
                onClick={() => void handleStop(true)}
                className="inline-flex items-center gap-1 rounded px-2.5 py-1 text-[10px] font-semibold bg-cyanice text-ink-onaccent hover:bg-cyanice-bright disabled:opacity-40"
              >
                <Square className="w-2.5 h-2.5 fill-current" />
                Simpan JSON
              </button>
            </div>
          </div>

          {/* Step composer (manual or live UIA focus capture) */}
          <div className="flex flex-wrap items-center gap-1.5">
            <select
              value={stepAction}
              onChange={(e) => setStepAction(e.target.value as ActionType)}
              className="rounded-[5px] bg-obsidian-900 border border-obsidian-700 px-2 py-1 text-[10px] font-mono text-ink-primary focus:outline-none focus:border-cyanice"
            >
              {STEP_ACTIONS.map((a) => (
                <option key={a} value={a}>
                  {formatActionBadge(a)}
                </option>
              ))}
            </select>

            {stepAction === 'hotkey' ? (
              <input
                type="text"
                value={stepKeys}
                onChange={(e) => setStepKeys(e.target.value)}
                placeholder="ctrl+s"
                className="flex-1 min-w-[120px] rounded-[5px] bg-obsidian-900 border border-obsidian-700 px-2 py-1 text-[10.5px] font-mono text-ink-primary focus:outline-none focus:border-cyanice"
              />
            ) : (
              <input
                type="text"
                value={stepTarget}
                onChange={(e) => setStepTarget(e.target.value)}
                placeholder={
                  stepAction === 'open_app'
                    ? 'notepad.exe'
                    : 'Label kontrol UIA (mis: Save Draft)'
                }
                className="flex-1 min-w-[130px] rounded-[5px] bg-obsidian-900 border border-obsidian-700 px-2 py-1 text-[10.5px] text-ink-primary placeholder:text-ink-muted focus:outline-none focus:border-cyanice"
              />
            )}

            {stepAction === 'type' && (
              <input
                type="text"
                value={stepText}
                onChange={(e) => setStepText(e.target.value)}
                placeholder="Teks atau {{args}}"
                className="w-36 rounded-[5px] bg-obsidian-900 border border-obsidian-700 px-2 py-1 text-[10.5px] font-mono text-ink-primary placeholder:text-ink-muted focus:outline-none focus:border-cyanice"
              />
            )}

            <button
              type="button"
              disabled={busy}
              onClick={() => void handleAddManualStep()}
              className="inline-flex items-center gap-1 rounded-[5px] px-2 py-1 text-[10px] font-mono text-ink-primary bg-obsidian-900 border border-obsidian-700 hover:border-cyanice"
            >
              <Plus className="w-3 h-3" />
              Step
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleCaptureFocus()}
              title="Tangkap elemen UIA yang sedang fokus di Windows"
              className="inline-flex items-center gap-1 rounded-[5px] px-2 py-1 text-[10px] font-mono text-cyanice-text bg-cyanice-soft border border-cyanice/40 hover:bg-cyanice hover:text-ink-onaccent transition-colors"
            >
              <Crosshair className="w-3 h-3" />
              UIA Focus
            </button>
          </div>

          {recording.steps.length > 0 && (
            <div className="stealth-scroll max-h-28 overflow-y-auto divide-y divide-obsidian-700/60 rounded-[5px] border border-obsidian-700 bg-obsidian-900/80">
              {recording.steps.map((s) => (
                <div
                  key={s.index}
                  className="flex items-center justify-between gap-2 px-2.5 py-1 text-[10px] font-mono"
                >
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span className="text-ink-muted tabular-nums">
                      #{String(s.index).padStart(2, '0')}
                    </span>
                    <span className="rounded px-1 py-px text-[8.5px] font-semibold bg-cyanice-soft text-cyanice-text border border-cyanice/35">
                      {formatActionBadge(s.action)}
                    </span>
                    <span className="text-ink-primary truncate">
                      {s.target_label || s.app_name || s.keys.join('+')}
                    </span>
                  </div>
                  <span className="text-[9px] text-ink-muted shrink-0 truncate max-w-[160px]">
                    {s.selector?.automation_id
                      ? `#${s.selector.automation_id}`
                      : s.selector?.role
                        ? `${s.selector.role}[${s.selector.name}]`
                        : s.fallback_point
                          ? `${s.fallback_point[0]},${s.fallback_point[1]}`
                          : 'direct'}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {feedback && (
        <div className="mb-2 rounded-[5px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-1 text-[10px] font-mono text-cyanice-text">
          {feedback}
        </div>
      )}

      {/* Saved skills library */}
      <div className="stealth-scroll max-h-[220px] overflow-y-auto space-y-1.5">
        {skills.length === 0 ? (
          <div className="rounded-[7px] bg-obsidian-950/80 border border-dashed border-obsidian-700 px-4 py-5 text-center">
            <p className="text-[11px] font-medium text-ink-secondary">
              Belum ada skill tersimpan.
            </p>
            <p className="text-[10px] font-mono text-ink-muted mt-1">
              Klik <strong>Rekam Skill</strong> di atas atau simpan dari riwayat Time-Travel Replay.
            </p>
          </div>
        ) : (
          skills.map((skill) => {
            const isExpanded = expandedSlug === skill.slug;
            return (
              <div
                key={skill.slug}
                className="rounded-[7px] bg-obsidian-950 border border-obsidian-700 overflow-hidden"
              >
                <div className="flex items-center justify-between gap-2 px-2.5 py-2">
                  <button
                    type="button"
                    onClick={() => void handleToggleExpand(skill.slug)}
                    className="flex items-center gap-2 min-w-0 flex-1 text-left"
                  >
                    {isExpanded ? (
                      <ChevronDown className="w-3.5 h-3.5 text-ink-muted shrink-0" />
                    ) : (
                      <ChevronRight className="w-3.5 h-3.5 text-ink-muted shrink-0" />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span className="font-mono text-[10.5px] font-semibold text-cyanice-text shrink-0">
                          /{skill.slug}
                        </span>
                        <span className="text-[11px] font-medium text-ink-primary truncate">
                          {skill.name}
                        </span>
                      </div>
                      {skill.description && (
                        <p className="text-[10px] text-ink-muted truncate mt-0.5">
                          {skill.description}
                        </p>
                      )}
                    </div>
                  </button>

                  <div className="flex items-center gap-1.5 shrink-0">
                    <span className="rounded px-1.5 py-[2px] text-[9px] font-mono tabular-nums text-ink-secondary bg-obsidian-900 border border-obsidian-700">
                      {skill.step_count} step · {skill.run_count}×
                    </span>
                    <button
                      type="button"
                      disabled={disabled || busy}
                      onClick={() => onRunSkill(skill.slug)}
                      title={`Jalankan /${skill.slug} (0 LLM tokens)`}
                      className="inline-flex items-center gap-1 rounded-[5px] px-2 py-1 text-[10px] font-semibold bg-cyanice text-ink-onaccent hover:bg-cyanice-bright transition-colors disabled:opacity-40"
                    >
                      <Play className="w-2.5 h-2.5 fill-current" />
                      Run
                    </button>
                    <button
                      type="button"
                      disabled={disabled || busy}
                      onClick={() => void handleDelete(skill.slug)}
                      title={`Hapus /${skill.slug}`}
                      className="p-1 rounded text-ink-muted hover:text-crimsonstop hover:bg-crimsonstop-soft transition-colors"
                    >
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </div>
                </div>

                {isExpanded && expandedDetail && expandedDetail.slug === skill.slug && (
                  <div className="border-t border-obsidian-700/80 bg-obsidian-900/70 px-3 py-2 space-y-1">
                    {expandedDetail.steps.map((st) => (
                      <div
                        key={st.index}
                        className="flex items-center justify-between gap-2 text-[9.5px] font-mono"
                      >
                        <div className="flex items-center gap-1.5 min-w-0">
                          <span className="text-ink-muted tabular-nums">
                            {String(st.index).padStart(2, '0')}
                          </span>
                          <span className="rounded px-1 py-px text-[8px] font-semibold bg-obsidian-950 border border-obsidian-700 text-cyanice-text">
                            {formatActionBadge(st.action)}
                          </span>
                          <span className="text-ink-primary truncate">
                            {st.target_label || st.app_name || st.keys.join('+')}
                          </span>
                          {st.text && (
                            <span className="text-ink-muted truncate max-w-[120px]">
                              &ldquo;{st.text}&rdquo;
                            </span>
                          )}
                        </div>
                        <span className="text-[8.5px] text-ink-muted shrink-0">
                          {st.selector?.automation_id
                            ? `UIA #${st.selector.automation_id}`
                            : st.selector?.role
                              ? `UIA ${st.selector.role}`
                              : 'COORDS'}
                          {st.fallback_point
                            ? ` · (${st.fallback_point[0]},${st.fallback_point[1]})`
                            : ''}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* Footer storage path */}
      <div className="mt-2.5 pt-2 border-t border-obsidian-700/80 flex items-center justify-between gap-2 text-[9.5px] font-mono text-ink-muted">
        <span className="inline-flex items-center gap-1.5 truncate">
          <FolderOpen className="w-3 h-3 shrink-0" />
          <span className="truncate">{storageDir || '%APPDATA%\\GhostOS\\skills'}</span>
        </span>
        <span className="shrink-0 tabular-nums">{skills.length} skill</span>
      </div>
    </section>
  );
};
