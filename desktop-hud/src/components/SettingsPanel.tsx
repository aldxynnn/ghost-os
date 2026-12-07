import React, { useCallback, useEffect, useState } from 'react';
import {
  Check,
  KeyRound,
  Lock,
  RefreshCw,
  Server,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { fetchOllamaModels } from '@/lib/wsClient';
import {
  MOCK_MODEL_ID,
  PROVIDER_DEFAULTS,
  formatBytesCompact,
  sanitizeModelForProvider,
  type ConfigUpdatePayload,
  type OllamaDiscoveryResponse,
  type ProviderName,
  type PublicConfig,
} from '@/types/protocol';

interface SettingsPanelProps {
  apiUrl: string;
  config: Partial<PublicConfig>;
  onSave: (patch: ConfigUpdatePayload) => void;
  onClose: () => void;
  onOpenQuickSetup?: () => void;
  disabled?: boolean;
}

const PROVIDERS: ProviderName[] = ['mock', 'ollama', 'gemini', 'openai'];
const CUSTOM_MODEL_VALUE = '__custom__';

export const SettingsPanel: React.FC<SettingsPanelProps> = ({
  apiUrl,
  config,
  onSave,
  onClose,
  onOpenQuickSetup,
  disabled = false,
}) => {
  const initialProvider: ProviderName = config.provider ?? 'mock';
  const [provider, setProvider] = useState<ProviderName>(initialProvider);
  const [baseUrl, setBaseUrl] = useState<string>(
    config.base_url ?? PROVIDER_DEFAULTS[initialProvider].baseUrl
  );
  const [model, setModel] = useState<string>(
    sanitizeModelForProvider(initialProvider, config.model)
  );
  const [customOllamaMode, setCustomOllamaMode] = useState<boolean>(false);
  const [ollamaInfo, setOllamaInfo] = useState<OllamaDiscoveryResponse | null>(null);
  const [ollamaLoading, setOllamaLoading] = useState<boolean>(false);

  const [apiKeyInput, setApiKeyInput] = useState<string>('');
  const [clearKey, setClearKey] = useState<boolean>(false);
  const [maxSteps, setMaxSteps] = useState<number>(config.max_steps ?? 15);
  const [visionFallback, setVisionFallback] = useState<boolean>(
    config.enable_vision_fallback ?? true
  );
  const [popupInterceptor, setPopupInterceptor] = useState<boolean>(
    config.enable_local_popup_interceptor ?? true
  );
  const [startNormalizer, setStartNormalizer] = useState<boolean>(
    config.enable_start_state_normalizer ?? true
  );
  const [dryRun, setDryRun] = useState<boolean>(config.dry_run ?? false);
  const [savedFlash, setSavedFlash] = useState<boolean>(false);

  useEffect(() => {
    const nextProvider = config.provider ?? 'mock';
    setProvider(nextProvider);
    setBaseUrl(config.base_url ?? PROVIDER_DEFAULTS[nextProvider].baseUrl);
    setModel(sanitizeModelForProvider(nextProvider, config.model));
    setMaxSteps(config.max_steps ?? 15);
    setVisionFallback(config.enable_vision_fallback ?? true);
    setPopupInterceptor(config.enable_local_popup_interceptor ?? true);
    setStartNormalizer(config.enable_start_state_normalizer ?? true);
    setDryRun(config.dry_run ?? false);
  }, [config]);

  const probeOllama = useCallback(
    async (targetBaseUrl: string, currentModel?: string) => {
      setOllamaLoading(true);
      const safePreferred =
        currentModel && currentModel !== MOCK_MODEL_ID ? currentModel : undefined;
      const res = await fetchOllamaModels(apiUrl, targetBaseUrl, safePreferred);
      setOllamaInfo(res);

      if (res.available) {
        const chatList = res.models.filter((m) => !m.is_embedding);
        if (chatList.length > 0) {
          const matchedExisting = safePreferred
            ? chatList.find((m) => m.name.toLowerCase() === safePreferred.toLowerCase())
            : undefined;
          const autoPicked =
            matchedExisting?.name ?? res.recommended ?? chatList[0].name;
          setModel(autoPicked);
          setCustomOllamaMode(false);
        }
      }
      setOllamaLoading(false);
    },
    [apiUrl]
  );

  // Automatically probe local Ollama models whenever provider is switched to `ollama`
  useEffect(() => {
    if (provider !== 'ollama') return;
    const targetUrl =
      baseUrl.startsWith('http://') || baseUrl.startsWith('https://')
        ? baseUrl
        : PROVIDER_DEFAULTS.ollama.baseUrl;
    void probeOllama(targetUrl, model);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [provider]);

  const handleSelectProvider = (next: ProviderName) => {
    setProvider(next);
    const defaultUrl = PROVIDER_DEFAULTS[next].baseUrl;
    setBaseUrl(defaultUrl);
    setCustomOllamaMode(false);
    if (next === 'mock') {
      setModel(MOCK_MODEL_ID);
    } else if (next === 'ollama') {
      // Immediately clear ghost-mock-v1 so it never shows or submits under Ollama
      setModel(
        ollamaInfo?.recommended
          ? ollamaInfo.recommended
          : PROVIDER_DEFAULTS.ollama.model
      );
    } else {
      setModel(PROVIDER_DEFAULTS[next].model);
    }
    setClearKey(false);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const safeModel = sanitizeModelForProvider(
      provider,
      model,
      provider === 'ollama' ? ollamaInfo?.recommended : undefined
    );
    const patch: ConfigUpdatePayload = {
      provider,
      base_url: baseUrl.trim() || PROVIDER_DEFAULTS[provider].baseUrl,
      model: safeModel,
      max_steps: maxSteps,
      enable_vision_fallback: visionFallback,
      enable_local_popup_interceptor: popupInterceptor,
      enable_start_state_normalizer: startNormalizer,
      dry_run: dryRun,
    };
    if (clearKey) {
      patch.clear_api_key = true;
    } else if (apiKeyInput.trim()) {
      patch.api_key = apiKeyInput.trim();
    }
    onSave(patch);
    setApiKeyInput('');
    setClearKey(false);
    setSavedFlash(true);
    window.setTimeout(() => setSavedFlash(false), 1200);
  };

  const meta = PROVIDER_DEFAULTS[provider];
  const chatModels = ollamaInfo?.models.filter((m) => !m.is_embedding) ?? [];
  const embedModels = ollamaInfo?.models.filter((m) => m.is_embedding) ?? [];
  const showOllamaDropdown =
    provider === 'ollama' &&
    ollamaInfo?.available === true &&
    chatModels.length > 0 &&
    !customOllamaMode;

  return (
    <form
      onSubmit={handleSubmit}
      className="hud-no-drag border-t border-obsidian-700 bg-obsidian-900/98 px-4 py-3 animate-card-reveal"
    >
      <div className="flex items-center justify-between gap-2 mb-2.5">
        <div className="flex items-center gap-2 min-w-0">
          <Server className="w-3.5 h-3.5 text-cyanice shrink-0" strokeWidth={1.9} />
          <span className="text-[11px] font-semibold uppercase tracking-[0.11em] text-ink-primary truncate">
            Planner &amp; Engine Settings
          </span>
          <span className="hidden sm:inline-block text-[9.5px] font-mono text-ink-muted border border-obsidian-700 rounded px-1.5 py-[1px] bg-obsidian-950 shrink-0">
            127.0.0.1 only
          </span>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-obsidian-800 transition-colors shrink-0"
          aria-label="Close settings"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Provider selector grid */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5 mb-2.5">
        {PROVIDERS.map((key) => {
          const item = PROVIDER_DEFAULTS[key];
          const active = provider === key;
          return (
            <button
              key={key}
              type="button"
              disabled={disabled}
              onClick={() => handleSelectProvider(key)}
              className={[
                'text-left rounded-[6px] px-2.5 py-2 border transition-all duration-150 min-w-0',
                active
                  ? 'bg-obsidian-950 border-cyanice/75 text-ink-primary shadow-[inset_0_1px_0_rgba(56,189,248,0.16)]'
                  : 'bg-obsidian-950/60 border-obsidian-700 text-ink-secondary hover:border-obsidian-600 hover:text-ink-primary',
              ].join(' ')}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-semibold truncate">{item.label}</span>
                {active && <span className="w-1.5 h-1.5 rounded-full bg-cyanice shrink-0" />}
              </div>
              <div className="text-[9.5px] font-mono text-ink-muted mt-0.5 truncate">
                {item.subtitle}
              </div>
            </button>
          );
        })}
      </div>

      {/* Ollama Live Auto-Detect Status Strip */}
      {provider === 'ollama' && (
        <div className="mb-2.5 flex items-center justify-between gap-2 rounded-[6px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[10px]">
          <div className="flex items-center gap-2 min-w-0">
            <span
              className={[
                'h-1.5 w-1.5 rounded-full shrink-0',
                ollamaLoading
                  ? 'bg-cyanice animate-pulse-subtle'
                  : ollamaInfo?.available && chatModels.length > 0
                    ? 'bg-verified'
                    : 'bg-amberwarn',
              ].join(' ')}
            />
            <span className="font-mono text-ink-secondary truncate">
              {ollamaLoading
                ? 'Memindai model Ollama lokal (/api/tags)…'
                : ollamaInfo?.available && chatModels.length > 0
                  ? `${chatModels.length} model lokal terdeteksi · aktif otomatis`
                  : ollamaInfo?.error || 'Ollama belum terdeteksi — jalankan `ollama serve`'}
            </span>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            {customOllamaMode && chatModels.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  setCustomOllamaMode(false);
                  if (ollamaInfo?.recommended) setModel(ollamaInfo.recommended);
                }}
                className="text-[9.5px] font-mono text-cyanice hover:underline"
              >
                Pilih daftar
              </button>
            )}
            <button
              type="button"
              disabled={disabled || ollamaLoading}
              onClick={() => void probeOllama(baseUrl || PROVIDER_DEFAULTS.ollama.baseUrl, model)}
              title="Refresh daftar model Ollama lokal"
              className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono text-[9.5px] text-ink-secondary bg-obsidian-900 border border-obsidian-700 hover:text-cyanice hover:border-cyanice/50 transition-colors disabled:opacity-45"
            >
              <RefreshCw className={`w-2.5 h-2.5 ${ollamaLoading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>
        </div>
      )}

      {/* Endpoint & Model row */}
      <div className="grid grid-cols-12 gap-2 mb-2">
        <label className="col-span-12 sm:col-span-6 block min-w-0">
          <span className="block text-[9.5px] font-mono uppercase tracking-wider text-ink-muted mb-1">
            Base URL
          </span>
          <input
            type="text"
            value={baseUrl}
            disabled={disabled || provider === 'mock'}
            onChange={(e) => setBaseUrl(e.target.value)}
            onBlur={() => {
              if (provider === 'ollama' && baseUrl.trim()) {
                void probeOllama(baseUrl.trim(), model);
              }
            }}
            placeholder={meta.baseUrl}
            className="w-full rounded-[6px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11px] font-mono text-ink-primary placeholder:text-ink-muted/60 focus:outline-none focus:border-cyanice/75 disabled:opacity-50"
          />
        </label>

        <label className="col-span-12 sm:col-span-6 block min-w-0">
          <span className="flex items-center justify-between text-[9.5px] font-mono uppercase tracking-wider text-ink-muted mb-1">
            <span>Model</span>
            {showOllamaDropdown && (
              <span className="text-verified normal-case tracking-normal">auto-detect</span>
            )}
          </span>

          {showOllamaDropdown ? (
            <select
              value={chatModels.some((m) => m.name === model) ? model : chatModels[0].name}
              disabled={disabled}
              onChange={(e) => {
                if (e.target.value === CUSTOM_MODEL_VALUE) {
                  setCustomOllamaMode(true);
                  return;
                }
                setModel(e.target.value);
              }}
              className="w-full rounded-[6px] bg-obsidian-950 border border-obsidian-700 px-2 py-1.5 text-[11px] font-mono text-ink-primary focus:outline-none focus:border-cyanice/75 disabled:opacity-50"
            >
              {chatModels.map((m) => {
                const specs = [m.parameter_size, m.quantization, formatBytesCompact(m.size_bytes)]
                  .filter(Boolean)
                  .join(' · ');
                return (
                  <option key={m.name} value={m.name}>
                    {m.name}
                    {m.name === ollamaInfo?.recommended ? ' ★' : ''}
                    {specs ? ` (${specs})` : ''}
                  </option>
                );
              })}
              {embedModels.length > 0 && (
                <optgroup label="Embedding (non-chat)">
                  {embedModels.map((m) => (
                    <option key={m.name} value={m.name} disabled>
                      {m.name} — embedding
                    </option>
                  ))}
                </optgroup>
              )}
              <option value={CUSTOM_MODEL_VALUE}>+ Masukkan nama model manual…</option>
            </select>
          ) : (
            <input
              type="text"
              value={model}
              disabled={disabled || provider === 'mock'}
              onChange={(e) => setModel(e.target.value)}
              placeholder={meta.model}
              className="w-full rounded-[6px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11px] font-mono text-ink-primary placeholder:text-ink-muted/60 focus:outline-none focus:border-cyanice/75 disabled:opacity-50"
            />
          )}
        </label>
      </div>

      {/* API Key + Max steps */}
      <div className="grid grid-cols-12 gap-2 mb-2.5">
        <div className="col-span-9 min-w-0">
          <div className="flex items-center justify-between gap-2 mb-1">
            <span className="inline-flex items-center gap-1 text-[9.5px] font-mono uppercase tracking-wider text-ink-muted truncate">
              <KeyRound className="w-2.5 h-2.5 shrink-0" />
              API Key {meta.requiresKey ? '(BYOK)' : '(Opsional)'}
            </span>
            {config.has_api_key && !clearKey && (
              <span className="inline-flex items-center gap-1 text-[9.5px] font-mono text-verified shrink-0">
                <Lock className="w-2.5 h-2.5" />
                {config.api_key_preview ?? 'Configured'}
                <button
                  type="button"
                  onClick={() => setClearKey(true)}
                  className="text-ink-muted hover:text-crimsonstop transition-colors ml-0.5"
                  title="Hapus API key tersimpan"
                >
                  <Trash2 className="w-2.5 h-2.5" />
                </button>
              </span>
            )}
            {clearKey && (
              <span className="text-[9.5px] font-mono text-amberwarn shrink-0">Akan dihapus</span>
            )}
          </div>
          <input
            type="password"
            value={apiKeyInput}
            disabled={disabled || provider === 'mock'}
            onChange={(e) => {
              setApiKeyInput(e.target.value);
              setClearKey(false);
            }}
            autoComplete="off"
            placeholder={
              provider === 'mock'
                ? 'Offline mock — tidak memerlukan API key'
                : provider === 'ollama'
                  ? 'Kosongkan untuk Ollama lokal (tanpa API key)'
                  : config.has_api_key
                    ? 'Tersimpan di memori (isi untuk mengganti)'
                    : 'Masukkan BYOK API key (tidak dicatat di log)'
            }
            className="w-full rounded-[6px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11px] font-mono text-ink-primary placeholder:text-ink-muted/60 focus:outline-none focus:border-cyanice/75 disabled:opacity-50"
          />
        </div>

        <label className="col-span-3 block min-w-0">
          <span className="block text-[9.5px] font-mono uppercase tracking-wider text-ink-muted mb-1 truncate">
            Max Steps
          </span>
          <input
            type="number"
            min={1}
            max={50}
            value={maxSteps}
            disabled={disabled}
            onChange={(e) => setMaxSteps(Math.max(1, Math.min(50, Number(e.target.value) || 15)))}
            className="w-full rounded-[6px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11px] font-mono tabular-nums text-ink-primary focus:outline-none focus:border-cyanice/75"
          />
        </label>
      </div>

      {/* Zero-token reliability toggles */}
      <div className="grid grid-cols-2 gap-1.5 mb-2.5">
        <ToggleChip
          label="Start-State Normalizer"
          hint="0-tok focus/open"
          checked={startNormalizer}
          onChange={setStartNormalizer}
          disabled={disabled}
        />
        <ToggleChip
          label="Local Popup Interceptor"
          hint="0-tok benign close"
          checked={popupInterceptor}
          onChange={setPopupInterceptor}
          disabled={disabled}
        />
        <ToggleChip
          label="Vision Fallback (mss)"
          hint="Canvas / WebView"
          checked={visionFallback}
          onChange={setVisionFallback}
          disabled={disabled}
        />
        <ToggleChip
          label="Safe Dry-Run Mode"
          hint="Simulate OS input"
          checked={dryRun}
          onChange={setDryRun}
          disabled={disabled}
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-obsidian-700/90">
        <div className="flex items-center gap-2.5 min-w-0">
          <span className="inline-flex items-center gap-1.5 text-[10px] text-ink-muted truncate">
            <ShieldCheck className="w-3.5 h-3.5 text-amberwarn shrink-0" />
            <span className="truncate">Safety Gate aktif permanen</span>
          </span>
          {onOpenQuickSetup && (
            <button
              type="button"
              onClick={onOpenQuickSetup}
              className="inline-flex items-center gap-1 text-[10px] font-mono text-ink-secondary hover:text-cyanice transition-colors shrink-0"
            >
              <Sparkles className="w-2.5 h-2.5" />
              Quick Setup
            </button>
          )}
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={onClose}
            className="rounded-[6px] px-2.5 py-1 text-[11px] font-medium text-ink-secondary border border-obsidian-700 hover:text-ink-primary hover:bg-obsidian-800 transition-colors"
          >
            Tutup
          </button>
          <button
            type="submit"
            disabled={disabled}
            className="inline-flex items-center gap-1.5 rounded-[6px] px-3 py-1 text-[11px] font-semibold bg-cyanice text-obsidian-950 hover:bg-cyanice-bright transition-colors disabled:opacity-50"
          >
            <Check className="w-3 h-3" strokeWidth={2.5} />
            {savedFlash ? 'Tersimpan' : 'Simpan'}
          </button>
        </div>
      </div>
    </form>
  );
};

interface ToggleChipProps {
  label: string;
  hint: string;
  checked: boolean;
  onChange: (value: boolean) => void;
  disabled?: boolean;
}

const ToggleChip: React.FC<ToggleChipProps> = ({ label, hint, checked, onChange, disabled }) => (
  <button
    type="button"
    role="switch"
    aria-checked={checked}
    disabled={disabled}
    onClick={() => onChange(!checked)}
    className="flex items-center justify-between gap-2 rounded-[6px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-left hover:border-obsidian-600 transition-colors min-w-0"
  >
    <div className="min-w-0">
      <div className="text-[10.5px] font-medium text-ink-primary truncate">{label}</div>
      <div className="text-[9px] font-mono text-ink-muted truncate">{hint}</div>
    </div>
    <span
      className={[
        'inline-flex h-4 w-7 shrink-0 items-center rounded-full border transition-all duration-150',
        checked
          ? 'bg-cyanice/20 border-cyanice/75 justify-end'
          : 'bg-obsidian-900 border-obsidian-600 justify-start',
      ].join(' ')}
    >
      <span
        className={[
          'mx-0.5 h-2.5 w-2.5 rounded-full transition-colors',
          checked ? 'bg-cyanice' : 'bg-ink-muted',
        ].join(' ')}
      />
    </span>
  </button>
);
