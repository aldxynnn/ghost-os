import React, { useCallback, useEffect, useState } from 'react';
import {
  ArrowRight,
  Cpu,
  KeyRound,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { GhostMark } from '@/components/GhostMark';
import { fetchOllamaModels } from '@/lib/wsClient';
import {
  MOCK_MODEL_ID,
  PROVIDER_DEFAULTS,
  formatBytesCompact,
  sanitizeModelForProvider,
  type ConfigUpdatePayload,
  type OllamaDiscoveryResponse,
  type ProviderName,
} from '@/types/protocol';

interface FirstRunSetupProps {
  apiUrl: string;
  backendConnected: boolean;
  onComplete: (patch: ConfigUpdatePayload) => void;
  onSkip: () => void;
}

type SetupChoice = 'mock' | 'ollama' | 'byok';
type ByokProvider = 'gemini' | 'openai';

export const FirstRunSetup: React.FC<FirstRunSetupProps> = ({
  apiUrl,
  backendConnected,
  onComplete,
  onSkip,
}) => {
  const [choice, setChoice] = useState<SetupChoice>('mock');
  const [ollamaInfo, setOllamaInfo] = useState<OllamaDiscoveryResponse | null>(null);
  const [ollamaLoading, setOllamaLoading] = useState<boolean>(false);
  const [ollamaModel, setOllamaModel] = useState<string>(PROVIDER_DEFAULTS.ollama.model);

  const [byokProvider, setByokProvider] = useState<ByokProvider>('gemini');
  const [byokModel, setByokModel] = useState<string>(PROVIDER_DEFAULTS.gemini.model);
  const [byokKey, setByokKey] = useState<string>('');

  const probeOllama = useCallback(async () => {
    setOllamaLoading(true);
    const res = await fetchOllamaModels(apiUrl, PROVIDER_DEFAULTS.ollama.baseUrl);
    setOllamaInfo(res);
    if (res.available && res.recommended) {
      setOllamaModel(res.recommended);
    }
    setOllamaLoading(false);
  }, [apiUrl]);

  // Auto-probe local Ollama silently when backend connects
  useEffect(() => {
    if (!backendConnected) return;
    void probeOllama();
  }, [backendConnected, probeOllama]);

  const handleSelectByokProvider = (next: ByokProvider) => {
    setByokProvider(next);
    setByokModel(PROVIDER_DEFAULTS[next].model);
  };

  const handleStart = (e: React.FormEvent) => {
    e.preventDefault();
    if (choice === 'mock') {
      onComplete({
        provider: 'mock',
        base_url: PROVIDER_DEFAULTS.mock.baseUrl,
        model: MOCK_MODEL_ID,
        dry_run: true,
      });
      return;
    }

    if (choice === 'ollama') {
      const safeModel = sanitizeModelForProvider(
        'ollama',
        ollamaModel,
        ollamaInfo?.recommended ?? PROVIDER_DEFAULTS.ollama.model
      );
      onComplete({
        provider: 'ollama',
        base_url: PROVIDER_DEFAULTS.ollama.baseUrl,
        model: safeModel,
        dry_run: false,
      });
      return;
    }

    const provider: ProviderName = byokProvider;
    const safeModel = sanitizeModelForProvider(provider, byokModel);
    const patch: ConfigUpdatePayload = {
      provider,
      base_url: PROVIDER_DEFAULTS[provider].baseUrl,
      model: safeModel,
      dry_run: false,
    };
    if (byokKey.trim()) {
      patch.api_key = byokKey.trim();
    }
    onComplete(patch);
  };

  const chatModels = ollamaInfo?.models.filter((m) => !m.is_embedding) ?? [];
  const embedModels = ollamaInfo?.models.filter((m) => m.is_embedding) ?? [];

  return (
    <div className="w-full p-2.5 animate-panel-in">
      <form
        onSubmit={handleStart}
        className="obsidian-shell rounded-[12px] overflow-hidden flex flex-col max-h-[calc(100vh-20px)]"
      >
        {/* Top precision registration hairline (dual-segment on Carbon Motorsport) */}
        <div className="h-[2px] w-full bg-obsidian-800 flex shrink-0">
          <div className="h-full w-36 bg-cyanice" />
          <div className="h-full w-10 bg-secondaryaccent" />
        </div>

        {/* Draggable header */}
        <header className="hud-drag flex items-center justify-between gap-2 px-4 py-3 border-b border-obsidian-700 bg-obsidian-950 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <GhostMark className="w-6 h-6 shrink-0" />
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="text-[12px] font-semibold tracking-[0.16em] text-ink-primary uppercase">
                  GhostOS
                </span>
                <span className="rounded px-1.5 py-[1px] text-[9.5px] font-mono text-cyanice-text bg-cyanice-soft border border-cyanice/35">
                  v2.5.0
                </span>
              </div>
              <p className="text-[10.5px] text-ink-muted truncate">
                Quick Setup · Pilih mesin AI awal (bisa diubah kapan saja di Settings)
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onSkip}
            className="hud-no-drag shrink-0 rounded-md px-2.5 py-1 text-[10.5px] font-medium text-ink-secondary hover:text-ink-primary border border-transparent hover:border-obsidian-700 hover:bg-obsidian-900 transition-colors"
          >
            Lewati
          </button>
        </header>

        {/* Scrollable body — safe at Windows 100%, 125%, and 150% DPI scaling */}
        <div className="hud-no-drag stealth-scroll overflow-y-auto px-4 py-3.5 bg-obsidian-950 space-y-3">
          <div className="grid grid-cols-3 gap-2">
            {/* Option 1: Mock Demo */}
            <button
              type="button"
              onClick={() => setChoice('mock')}
              className={[
                'text-left rounded-[8px] p-3 border transition-all duration-150 flex flex-col justify-between min-w-0',
                choice === 'mock'
                  ? 'bg-obsidian-900 border-cyanice/75 shadow-[inset_0_1px_0_rgba(56,189,248,0.18)]'
                  : 'bg-obsidian-925 border-obsidian-700 hover:border-obsidian-600',
              ].join(' ')}
            >
              <div>
                <div className="flex items-center justify-between gap-1 mb-2">
                  <span
                    className={[
                      'inline-flex h-6 w-6 items-center justify-center rounded-md border',
                      choice === 'mock'
                        ? 'bg-cyanice-soft border-cyanice/45 text-cyanice'
                        : 'bg-obsidian-950 border-obsidian-700 text-ink-secondary',
                    ].join(' ')}
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                  </span>
                  <span className="rounded px-1.5 py-px text-[9px] font-mono uppercase bg-obsidian-950 text-ink-secondary border border-obsidian-700">
                    0 Kuota
                  </span>
                </div>
                <div className="text-[12px] font-semibold text-ink-primary">Mock Demo</div>
                <p className="mt-0.5 text-[10.5px] leading-snug text-ink-secondary">
                  Offline instan untuk coba Auto-Act, Co-Pilot AR &amp; Safety Gate tanpa API key.
                </p>
              </div>
              <div className="mt-2.5 text-[9.5px] font-mono text-ink-muted truncate">
                Dry-run · aman 100%
              </div>
            </button>

            {/* Option 2: Ollama Local */}
            <button
              type="button"
              onClick={() => {
                setChoice('ollama');
                if (!ollamaInfo && !ollamaLoading && backendConnected) {
                  void probeOllama();
                }
              }}
              className={[
                'text-left rounded-[8px] p-3 border transition-all duration-150 flex flex-col justify-between min-w-0',
                choice === 'ollama'
                  ? 'bg-obsidian-900 border-cyanice/75 shadow-[inset_0_1px_0_rgba(56,189,248,0.18)]'
                  : 'bg-obsidian-925 border-obsidian-700 hover:border-obsidian-600',
              ].join(' ')}
            >
              <div>
                <div className="flex items-center justify-between gap-1 mb-2">
                  <span
                    className={[
                      'inline-flex h-6 w-6 items-center justify-center rounded-md border',
                      choice === 'ollama'
                        ? 'bg-cyanice-soft border-cyanice/45 text-cyanice'
                        : 'bg-obsidian-950 border-obsidian-700 text-ink-secondary',
                    ].join(' ')}
                  >
                    <Cpu className="w-3.5 h-3.5" />
                  </span>
                  {ollamaInfo?.available && chatModels.length > 0 ? (
                    <span className="inline-flex items-center gap-1 rounded px-1.5 py-px text-[9px] font-mono bg-verified-soft text-verified border border-verified/35">
                      <span className="h-1.5 w-1.5 rounded-full bg-verified" />
                      {chatModels.length} model
                    </span>
                  ) : (
                    <span className="rounded px-1.5 py-px text-[9px] font-mono uppercase bg-obsidian-950 text-ink-secondary border border-obsidian-700">
                      Lokal
                    </span>
                  )}
                </div>
                <div className="text-[12px] font-semibold text-ink-primary">Ollama Lokal</div>
                <p className="mt-0.5 text-[10.5px] leading-snug text-ink-secondary">
                  Privat di PC Anda, tanpa API key. Auto-deteksi model terpasang di port 11434.
                </p>
              </div>
              <div className="mt-2.5 text-[9.5px] font-mono text-ink-muted truncate">
                {ollamaLoading
                  ? 'Mendeteksi model…'
                  : ollamaInfo?.recommended
                    ? `Rekomendasi: ${ollamaInfo.recommended}`
                    : '127.0.0.1:11434/v1'}
              </div>
            </button>

            {/* Option 3: BYOK Cloud */}
            <button
              type="button"
              onClick={() => setChoice('byok')}
              className={[
                'text-left rounded-[8px] p-3 border transition-all duration-150 flex flex-col justify-between min-w-0',
                choice === 'byok'
                  ? 'bg-obsidian-900 border-cyanice/75 shadow-[inset_0_1px_0_rgba(56,189,248,0.18)]'
                  : 'bg-obsidian-925 border-obsidian-700 hover:border-obsidian-600',
              ].join(' ')}
            >
              <div>
                <div className="flex items-center justify-between gap-1 mb-2">
                  <span
                    className={[
                      'inline-flex h-6 w-6 items-center justify-center rounded-md border',
                      choice === 'byok'
                        ? 'bg-cyanice-soft border-cyanice/45 text-cyanice'
                        : 'bg-obsidian-950 border-obsidian-700 text-ink-secondary',
                    ].join(' ')}
                  >
                    <KeyRound className="w-3.5 h-3.5" />
                  </span>
                  <span className="rounded px-1.5 py-px text-[9px] font-mono uppercase bg-obsidian-950 text-ink-secondary border border-obsidian-700">
                    BYOK
                  </span>
                </div>
                <div className="text-[12px] font-semibold text-ink-primary">API Key Cloud</div>
                <p className="mt-0.5 text-[10.5px] leading-snug text-ink-secondary">
                  Gunakan Gemini atau OpenAI dengan kunci sendiri (hanya disimpan di memori).
                </p>
              </div>
              <div className="mt-2.5 text-[9.5px] font-mono text-ink-muted truncate">
                Gemini · OpenAI
              </div>
            </button>
          </div>

          {/* Contextual inline configuration for Ollama */}
          {choice === 'ollama' && (
            <div className="rounded-[8px] obsidian-surface p-3 animate-card-reveal">
              <div className="flex items-center justify-between gap-2 mb-2">
                <div className="flex items-center gap-2 min-w-0">
                  <span
                    className={[
                      'h-2 w-2 rounded-full shrink-0',
                      ollamaLoading
                        ? 'bg-cyanice animate-pulse-subtle'
                        : ollamaInfo?.available && chatModels.length > 0
                          ? 'bg-verified'
                          : 'bg-amberwarn',
                    ].join(' ')}
                  />
                  <span className="text-[11px] font-medium text-ink-primary truncate">
                    {ollamaLoading
                      ? 'Memindai http://127.0.0.1:11434/api/tags…'
                      : ollamaInfo?.available && chatModels.length > 0
                        ? `${chatModels.length} model chat Ollama terdeteksi`
                        : ollamaInfo?.error || 'Ollama belum terdeteksi di 127.0.0.1:11434'}
                  </span>
                </div>
                <button
                  type="button"
                  disabled={ollamaLoading || !backendConnected}
                  onClick={() => void probeOllama()}
                  className="inline-flex items-center gap-1 rounded px-2 py-1 text-[10px] font-mono text-ink-secondary bg-obsidian-950 border border-obsidian-700 hover:text-cyanice hover:border-cyanice/50 transition-colors disabled:opacity-50 shrink-0"
                >
                  <RefreshCw className={`w-3 h-3 ${ollamaLoading ? 'animate-spin' : ''}`} />
                  Scan
                </button>
              </div>

              {ollamaInfo?.available && chatModels.length > 0 ? (
                <select
                  value={ollamaModel}
                  onChange={(e) => setOllamaModel(e.target.value)}
                  className="w-full rounded-md bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11.5px] font-mono text-ink-primary focus:outline-none focus:border-cyanice/75"
                >
                  {chatModels.map((m) => {
                    const meta = [
                      m.parameter_size,
                      m.quantization,
                      formatBytesCompact(m.size_bytes),
                    ]
                      .filter(Boolean)
                      .join(' · ');
                    return (
                      <option key={m.name} value={m.name}>
                        {m.name}
                        {m.name === ollamaInfo.recommended ? '  ★ Rekomendasi' : ''}
                        {meta ? `  (${meta})` : ''}
                      </option>
                    );
                  })}
                  {embedModels.length > 0 && (
                    <optgroup label="Embedding only (tidak untuk chat/agent)">
                      {embedModels.map((m) => (
                        <option key={m.name} value={m.name} disabled>
                          {m.name} (embedding)
                        </option>
                      ))}
                    </optgroup>
                  )}
                </select>
              ) : (
                <div className="space-y-1.5">
                  <input
                    type="text"
                    value={ollamaModel}
                    onChange={(e) => setOllamaModel(e.target.value)}
                    placeholder="qwen2.5:7b-instruct"
                    className="w-full rounded-md bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11.5px] font-mono text-ink-primary placeholder:text-ink-muted focus:outline-none focus:border-cyanice/75"
                  />
                  <p className="text-[10px] font-mono text-ink-muted">
                    Tips: jalankan <code className="text-ink-secondary">ollama serve</code> &amp;{' '}
                    <code className="text-ink-secondary">ollama pull qwen2.5:7b-instruct</code>.
                  </p>
                </div>
              )}
            </div>
          )}

          {/* Contextual inline configuration for BYOK */}
          {choice === 'byok' && (
            <div className="rounded-[8px] obsidian-surface p-3 space-y-2.5 animate-card-reveal">
              <div className="flex items-center justify-between gap-2">
                <div className="inline-flex items-center rounded-md bg-obsidian-950 p-0.5 border border-obsidian-700">
                  {(['gemini', 'openai'] as const).map((prov) => (
                    <button
                      key={prov}
                      type="button"
                      onClick={() => handleSelectByokProvider(prov)}
                      className={[
                        'rounded px-2.5 py-1 text-[10.5px] font-medium transition-colors',
                        byokProvider === prov
                          ? 'bg-obsidian-800 text-cyanice border border-cyanice/40'
                          : 'text-ink-secondary border border-transparent hover:text-ink-primary',
                      ].join(' ')}
                    >
                      {PROVIDER_DEFAULTS[prov].label}
                    </button>
                  ))}
                </div>
                <input
                  type="text"
                  value={byokModel}
                  onChange={(e) => setByokModel(e.target.value)}
                  aria-label="Model identifier"
                  className="w-48 rounded-md bg-obsidian-950 border border-obsidian-700 px-2.5 py-1 text-[11px] font-mono text-ink-primary focus:outline-none focus:border-cyanice/75"
                />
              </div>

              <input
                type="password"
                value={byokKey}
                onChange={(e) => setByokKey(e.target.value)}
                autoComplete="off"
                placeholder={`Masukkan ${PROVIDER_DEFAULTS[byokProvider].label} API key (tidak pernah dicatat di log)`}
                className="w-full rounded-md bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11.5px] font-mono text-ink-primary placeholder:text-ink-muted focus:outline-none focus:border-cyanice/75"
              />
            </div>
          )}
        </div>

        {/* Footer action bar */}
        <footer className="hud-no-drag flex items-center justify-between gap-3 px-4 py-2.5 bg-obsidian-900 border-t border-obsidian-700 shrink-0">
          <span className="inline-flex items-center gap-1.5 text-[10px] text-ink-muted min-w-0 truncate">
            <ShieldCheck className="w-3.5 h-3.5 text-amberwarn shrink-0" />
            <span className="truncate">
              127.0.0.1 local-only · Human-in-the-Loop Safety Gate aktif
            </span>
          </span>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={onSkip}
              className="rounded-md px-2.5 py-1.5 text-[11px] font-medium text-ink-secondary hover:text-ink-primary border border-obsidian-700 hover:bg-obsidian-800 transition-colors"
            >
              Skip (Mock)
            </button>
            <button
              type="submit"
              disabled={choice === 'byok' && !byokKey.trim()}
              className="inline-flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-[11.5px] font-semibold bg-cyanice text-ink-onaccent hover:bg-cyanice-bright transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
            >
              <span>Mulai GhostOS</span>
              <ArrowRight className="w-3.5 h-3.5" strokeWidth={2.4} />
            </button>
          </div>
        </footer>
      </form>
    </div>
  );
};
