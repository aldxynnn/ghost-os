import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Check,
  CheckCircle2,
  KeyRound,
  Lock,
  Palette,
  RefreshCw,
  Server,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
  XCircle,
} from 'lucide-react';
import { THEME_LIST } from '@/lib/themes';
import { fetchOllamaModels, testOllamaConnection } from '@/lib/wsClient';
import {
  DEFAULT_OLLAMA_BASE_URL,
  MOCK_MODEL_ID,
  PROVIDER_DEFAULTS,
  formatBytesCompact,
  sanitizeModelForProvider,
  type ConfigUpdatePayload,
  type OllamaConnectionTestResponse,
  type OllamaDiscoveryResponse,
  type ProviderName,
  type PublicConfig,
  type ThemeId,
} from '@/types/protocol';

interface SettingsPanelProps {
  apiUrl: string;
  config: Partial<PublicConfig>;
  theme: ThemeId;
  onThemeChange: (theme: ThemeId) => void;
  onSave: (patch: ConfigUpdatePayload) => void;
  onClose: () => void;
  onOpenQuickSetup?: () => void;
  disabled?: boolean;
  initialDiagnostic?: OllamaConnectionTestResponse | null;
}

const PROVIDERS: ProviderName[] = ['mock', 'ollama', 'gemini', 'openai'];
const CUSTOM_MODEL_VALUE = '__custom__';

export const SettingsPanel: React.FC<SettingsPanelProps> = ({
  apiUrl,
  config,
  theme,
  onThemeChange,
  onSave,
  onClose,
  onOpenQuickSetup,
  disabled = false,
  initialDiagnostic = null,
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
  const [testingConn, setTestingConn] = useState<boolean>(false);
  const [connResult, setConnResult] = useState<OllamaConnectionTestResponse | null>(
    initialDiagnostic
  );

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
          const autoPicked = matchedExisting?.name ?? res.recommended ?? chatList[0].name;
          setModel(autoPicked);
          setCustomOllamaMode(false);
        }
      }
      setOllamaLoading(false);
    },
    [apiUrl]
  );

  const handleTestConnection = async (urlOverride?: string, modelOverride?: string) => {
    setTestingConn(true);
    setConnResult(null);

    if (provider === 'mock') {
      setConnResult({
        ok: true,
        diagnostic_code: 'ok',
        title: 'Mock AI siap (Offline · 0 Quota)',
        detail: 'Deterministic offline planner aktif tanpa koneksi jaringan atau API key.',
        hint: null,
        root_url: 'local://mock',
        requested_model: MOCK_MODEL_ID,
        recommended: MOCK_MODEL_ID,
        available_models: [MOCK_MODEL_ID],
        latency_ms: 0.2,
        ipv6_warning: false,
      });
      setTestingConn(false);
      return;
    }

    if (provider === 'ollama') {
      const targetUrl = (urlOverride ?? baseUrl).trim() || DEFAULT_OLLAMA_BASE_URL;
      const targetModel = sanitizeModelForProvider('ollama', modelOverride ?? model);
      const report = await testOllamaConnection(apiUrl, targetUrl, targetModel);
      setConnResult(report);
      if (report.available_models.length > 0 && !ollamaInfo?.available) {
        void probeOllama(targetUrl, targetModel);
      }
      setTestingConn(false);
      return;
    }

    const hasKey = Boolean(apiKeyInput.trim()) || (Boolean(config.has_api_key) && !clearKey);
    setConnResult({
      ok: hasKey,
      diagnostic_code: hasKey ? 'ok' : 'invalid_url',
      title: hasKey
        ? `Konfigurasi ${PROVIDER_DEFAULTS[provider].label} siap`
        : `API key ${PROVIDER_DEFAULTS[provider].label} belum diisi`,
      detail: hasKey
        ? `Endpoint ${(baseUrl || PROVIDER_DEFAULTS[provider].baseUrl).trim()} · model ${model.trim() || PROVIDER_DEFAULTS[provider].model}.`
        : 'Masukkan BYOK API key terlebih dahulu atau gunakan Ollama Lokal / Mock AI.',
      hint: hasKey ? 'Klik Simpan untuk menerapkan ke runtime aktif.' : null,
      root_url: baseUrl || PROVIDER_DEFAULTS[provider].baseUrl,
      requested_model: model,
      recommended: null,
      available_models: [],
      latency_ms: null,
      ipv6_warning: false,
    });
    setTestingConn(false);
  };

  // Automatically probe local Ollama models whenever provider is switched to `ollama`
  useEffect(() => {
    if (provider !== 'ollama') return;
    const targetUrl =
      baseUrl.startsWith('http://') || baseUrl.startsWith('https://')
        ? baseUrl
        : DEFAULT_OLLAMA_BASE_URL;
    void probeOllama(targetUrl, model);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [provider]);

  const handleSelectProvider = (next: ProviderName) => {
    setProvider(next);
    setConnResult(null);
    const defaultUrl = PROVIDER_DEFAULTS[next].baseUrl;
    setBaseUrl(defaultUrl);
    setCustomOllamaMode(false);
    if (next === 'mock') {
      setModel(MOCK_MODEL_ID);
    } else if (next === 'ollama') {
      setModel(
        ollamaInfo?.recommended ? ollamaInfo.recommended : PROVIDER_DEFAULTS.ollama.model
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
          <Server className="w-3.5 h-3.5 text-cyanice-text shrink-0" strokeWidth={1.9} />
          <span className="text-[11px] font-semibold uppercase tracking-[0.11em] text-ink-primary truncate">
            Planner, Ollama &amp; Theme Settings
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

      {/* Real-Time Multi-Theme Precision Instrument Switcher (synced W1 + W2) */}
      <div className="mb-3">
        <div className="flex items-center justify-between gap-2 mb-1.5">
          <span className="inline-flex items-center gap-1.5 text-[9.5px] font-mono uppercase tracking-[0.1em] text-ink-muted">
            <Palette className="w-3 h-3 text-cyanice-text" />
            Instrument Theme
          </span>
          <span className="text-[9px] font-mono text-ink-muted">
            Sinkron Window 1 HUD + Window 2 AR Overlay
          </span>
        </div>
        <div className="grid grid-cols-3 gap-1.5" role="radiogroup" aria-label="UI Theme">
          {THEME_LIST.map((preset) => {
            const active = theme === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                role="radio"
                aria-checked={active}
                onClick={() => onThemeChange(preset.id)}
                className={[
                  'text-left rounded-[6px] px-2.5 py-1.5 border transition-all duration-150 min-w-0',
                  active
                    ? 'bg-obsidian-950 border-cyanice text-ink-primary shadow-[inset_0_1px_0_var(--g-accent-soft)]'
                    : 'bg-obsidian-950/65 border-obsidian-700 text-ink-secondary hover:border-obsidian-600 hover:text-ink-primary',
                ].join(' ')}
              >
                <div className="flex items-center justify-between gap-1.5">
                  <span className="text-[10.5px] font-semibold truncate">{preset.name}</span>
                  <span className="inline-flex items-center gap-[3px] shrink-0">
                    {preset.swatches.map((hex, i) => (
                      <span
                        key={`${preset.id}-${i}`}
                        style={{ backgroundColor: hex }}
                        className="h-2.5 w-2.5 rounded-[2px] border border-obsidian-600/80"
                      />
                    ))}
                  </span>
                </div>
                <div className="text-[9px] font-mono text-ink-muted truncate mt-0.5">
                  {preset.subtitle}
                </div>
              </button>
            );
          })}
        </div>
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
                  ? 'bg-obsidian-950 border-cyanice text-ink-primary shadow-[inset_0_1px_0_var(--g-accent-soft)]'
                  : 'bg-obsidian-950/65 border-obsidian-700 text-ink-secondary hover:border-obsidian-600 hover:text-ink-primary',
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

      {/* Ollama Live Auto-Detect + Test Connection Status Strip */}
      {provider === 'ollama' && (
        <div className="mb-2.5 space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-[6px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[10px]">
            <div className="flex items-center gap-2 min-w-0 flex-1">
              <span
                className={[
                  'h-1.5 w-1.5 rounded-full shrink-0',
                  ollamaLoading || testingConn
                    ? 'bg-cyanice animate-pulse-subtle'
                    : ollamaInfo?.available && chatModels.length > 0
                      ? 'bg-verified'
                      : 'bg-amberwarn',
                ].join(' ')}
              />
              <span className="font-mono text-ink-secondary truncate">
                {ollamaLoading
                  ? 'Memindai 127.0.0.1:11434/api/tags…'
                  : ollamaInfo?.available && chatModels.length > 0
                    ? `${chatModels.length} model lokal terdeteksi · IPv4 aman`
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
                  className="text-[9.5px] font-mono text-cyanice-text hover:underline"
                >
                  Pilih daftar
                </button>
              )}
              <button
                type="button"
                disabled={disabled || ollamaLoading}
                onClick={() => void probeOllama(baseUrl || DEFAULT_OLLAMA_BASE_URL, model)}
                title="Refresh daftar model Ollama lokal"
                className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono text-[9.5px] text-ink-secondary bg-obsidian-900 border border-obsidian-700 hover:text-cyanice-text hover:border-cyanice/50 transition-colors disabled:opacity-45"
              >
                <RefreshCw className={`w-2.5 h-2.5 ${ollamaLoading ? 'animate-spin' : ''}`} />
                Refresh
              </button>
              <button
                type="button"
                disabled={disabled || testingConn}
                onClick={() => void handleTestConnection()}
                title="Uji koneksi Ollama & diagnosa ketersediaan model"
                className="inline-flex items-center gap-1 rounded px-2 py-0.5 font-mono text-[9.5px] font-medium text-cyanice-text bg-cyanice-soft border border-cyanice/45 hover:bg-cyanice hover:text-ink-onaccent transition-colors disabled:opacity-45"
              >
                <Activity className={`w-2.5 h-2.5 ${testingConn ? 'animate-pulse' : ''}`} />
                {testingConn ? 'Testing…' : 'Test Connection'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Actionable Connection Diagnostic Card */}
      {connResult && (
        <div
          role="status"
          className={[
            'mb-2.5 rounded-[6px] border px-2.5 py-2 text-[10.5px] animate-card-reveal',
            connResult.ok
              ? 'bg-verified-soft border-verified/45'
              : connResult.diagnostic_code === 'model_not_pulled' ||
                  connResult.diagnostic_code === 'no_models_installed' ||
                  connResult.diagnostic_code === 'model_is_embedding'
                ? 'bg-amberwarn-soft border-amberwarn/50'
                : 'bg-crimsonstop-soft border-crimsonstop/50',
          ].join(' ')}
        >
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-start gap-2 min-w-0">
              {connResult.ok ? (
                <CheckCircle2 className="w-3.5 h-3.5 text-verified shrink-0 mt-0.5" />
              ) : connResult.diagnostic_code === 'model_not_pulled' ||
                connResult.diagnostic_code === 'no_models_installed' ||
                connResult.diagnostic_code === 'model_is_embedding' ? (
                <AlertTriangle className="w-3.5 h-3.5 text-amberwarn shrink-0 mt-0.5" />
              ) : (
                <XCircle className="w-3.5 h-3.5 text-crimsonstop shrink-0 mt-0.5" />
              )}
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-semibold text-ink-primary">{connResult.title}</span>
                  <span className="rounded px-1 py-px text-[8.5px] font-mono uppercase bg-obsidian-950/80 border border-obsidian-700 text-ink-secondary">
                    {connResult.diagnostic_code}
                  </span>
                  {connResult.latency_ms !== null && (
                    <span className="text-[9.5px] font-mono tabular-nums text-ink-muted">
                      {Math.round(connResult.latency_ms)} ms
                    </span>
                  )}
                </div>
                <p className="text-[10px] text-ink-secondary mt-0.5 leading-snug">
                  {connResult.detail}
                </p>
                {connResult.hint && (
                  <p className="text-[9.5px] font-mono text-ink-primary/90 mt-1 leading-snug">
                    → {connResult.hint}
                  </p>
                )}
                {(connResult.ipv6_warning ||
                  ((connResult.diagnostic_code === 'model_not_pulled' ||
                    connResult.diagnostic_code === 'model_is_embedding') &&
                    connResult.recommended)) && (
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    {connResult.ipv6_warning && (
                      <button
                        type="button"
                        onClick={() => {
                          setBaseUrl(DEFAULT_OLLAMA_BASE_URL);
                          void handleTestConnection(DEFAULT_OLLAMA_BASE_URL, model);
                        }}
                        className="rounded px-2 py-0.5 text-[9.5px] font-mono font-medium bg-obsidian-950 text-cyanice-text border border-cyanice/50 hover:bg-cyanice hover:text-ink-onaccent transition-colors"
                      >
                        Pakai 127.0.0.1:11434/v1
                      </button>
                    )}
                    {(connResult.diagnostic_code === 'model_not_pulled' ||
                      connResult.diagnostic_code === 'model_is_embedding') &&
                      connResult.recommended && (
                        <button
                          type="button"
                          onClick={() => {
                            const rec = connResult.recommended!;
                            setModel(rec);
                            setCustomOllamaMode(false);
                            void handleTestConnection(baseUrl, rec);
                          }}
                          className="rounded px-2 py-0.5 text-[9.5px] font-mono font-medium bg-obsidian-950 text-verified border border-verified/50 hover:bg-verified hover:text-ink-onaccent transition-colors"
                        >
                          Pakai {connResult.recommended}
                        </button>
                      )}
                  </div>
                )}
              </div>
            </div>
            <button
              type="button"
              onClick={() => setConnResult(null)}
              className="p-0.5 text-ink-muted hover:text-ink-primary shrink-0"
              aria-label="Dismiss diagnostic"
            >
              <X className="w-3 h-3" />
            </button>
          </div>
        </div>
      )}

      {/* Endpoint & Model row */}
      <div className="grid grid-cols-12 gap-2 mb-2">
        <label className="col-span-12 sm:col-span-6 block min-w-0">
          <span className="flex items-center justify-between text-[9.5px] font-mono uppercase tracking-wider text-ink-muted mb-1">
            <span>Base URL</span>
            {provider === 'ollama' && baseUrl.includes('localhost') && (
              <span className="text-amberwarn normal-case tracking-normal">IPv6 ::1 risk</span>
            )}
          </span>
          <input
            type="text"
            value={baseUrl}
            disabled={disabled || provider === 'mock'}
            onChange={(e) => {
              setBaseUrl(e.target.value);
              setConnResult(null);
            }}
            onBlur={() => {
              if (provider === 'ollama' && baseUrl.trim()) {
                void probeOllama(baseUrl.trim(), model);
              }
            }}
            placeholder={meta.baseUrl}
            className="w-full rounded-[6px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11px] font-mono text-ink-primary placeholder:text-ink-muted/60 focus:outline-none focus:border-cyanice disabled:opacity-50"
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
                setConnResult(null);
                if (e.target.value === CUSTOM_MODEL_VALUE) {
                  setCustomOllamaMode(true);
                  return;
                }
                setModel(e.target.value);
              }}
              className="w-full rounded-[6px] bg-obsidian-950 border border-obsidian-700 px-2 py-1.5 text-[11px] font-mono text-ink-primary focus:outline-none focus:border-cyanice disabled:opacity-50"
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
              onChange={(e) => {
                setModel(e.target.value);
                setConnResult(null);
              }}
              placeholder={meta.model}
              className="w-full rounded-[6px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11px] font-mono text-ink-primary placeholder:text-ink-muted/60 focus:outline-none focus:border-cyanice disabled:opacity-50"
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
                  ? 'Kosongkan untuk Ollama lokal (127.0.0.1:11434)'
                  : config.has_api_key
                    ? 'Tersimpan di memori (isi untuk mengganti)'
                    : 'Masukkan BYOK API key (tidak dicatat di log)'
            }
            className="w-full rounded-[6px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11px] font-mono text-ink-primary placeholder:text-ink-muted/60 focus:outline-none focus:border-cyanice disabled:opacity-50"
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
            className="w-full rounded-[6px] bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11px] font-mono tabular-nums text-ink-primary focus:outline-none focus:border-cyanice"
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
              className="inline-flex items-center gap-1 text-[10px] font-mono text-ink-secondary hover:text-cyanice-text transition-colors shrink-0"
            >
              <Sparkles className="w-2.5 h-2.5" />
              Quick Setup
            </button>
          )}
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          {provider !== 'ollama' && (
            <button
              type="button"
              disabled={disabled || testingConn}
              onClick={() => void handleTestConnection()}
              className="inline-flex items-center gap-1 rounded-[6px] px-2.5 py-1 text-[10.5px] font-mono text-ink-secondary border border-obsidian-700 hover:text-cyanice-text hover:border-cyanice/55 transition-colors"
            >
              <Activity className="w-3 h-3" />
              Test Connection
            </button>
          )}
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
            className="inline-flex items-center gap-1.5 rounded-[6px] px-3 py-1 text-[11px] font-semibold bg-cyanice text-ink-onaccent hover:bg-cyanice-bright transition-colors disabled:opacity-50"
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
          ? 'bg-cyanice/20 border-cyanice justify-end'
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
