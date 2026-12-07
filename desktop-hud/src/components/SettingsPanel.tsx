import React, { useEffect, useState } from 'react';
import { Check, KeyRound, Lock, Server, ShieldCheck, Trash2, X } from 'lucide-react';
import {
  PROVIDER_DEFAULTS,
  type ConfigUpdatePayload,
  type ProviderName,
  type PublicConfig,
} from '@/types/protocol';

interface SettingsPanelProps {
  config: Partial<PublicConfig>;
  onSave: (patch: ConfigUpdatePayload) => void;
  onClose: () => void;
  disabled?: boolean;
}

const PROVIDERS: ProviderName[] = ['mock', 'ollama', 'gemini', 'openai'];

export const SettingsPanel: React.FC<SettingsPanelProps> = ({
  config,
  onSave,
  onClose,
  disabled = false,
}) => {
  const [provider, setProvider] = useState<ProviderName>(config.provider ?? 'mock');
  const [baseUrl, setBaseUrl] = useState<string>(
    config.base_url ?? PROVIDER_DEFAULTS[config.provider ?? 'mock'].baseUrl
  );
  const [model, setModel] = useState<string>(
    config.model ?? PROVIDER_DEFAULTS[config.provider ?? 'mock'].model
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
    setModel(config.model ?? PROVIDER_DEFAULTS[nextProvider].model);
    setMaxSteps(config.max_steps ?? 15);
    setVisionFallback(config.enable_vision_fallback ?? true);
    setPopupInterceptor(config.enable_local_popup_interceptor ?? true);
    setStartNormalizer(config.enable_start_state_normalizer ?? true);
    setDryRun(config.dry_run ?? false);
  }, [config]);

  const handleSelectProvider = (next: ProviderName) => {
    setProvider(next);
    setBaseUrl(PROVIDER_DEFAULTS[next].baseUrl);
    setModel(PROVIDER_DEFAULTS[next].model);
    setClearKey(false);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const patch: ConfigUpdatePayload = {
      provider,
      base_url: baseUrl.trim(),
      model: model.trim() || PROVIDER_DEFAULTS[provider].model,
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

  return (
    <form
      onSubmit={handleSubmit}
      className="hud-no-drag border-t border-obsidian-700 bg-obsidian-900/95 px-4 py-3.5 animate-panel-in"
    >
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <Server className="w-3.5 h-3.5 text-cyanice" strokeWidth={1.8} />
          <span className="text-[11px] font-semibold uppercase tracking-[0.12em] text-ink-primary">
            Planner &amp; Engine Settings
          </span>
          <span className="text-[10px] font-mono text-ink-muted border border-obsidian-700 rounded px-1.5 py-0.5 bg-obsidian-950">
            127.0.0.1 local-only
          </span>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="p-1 rounded text-ink-muted hover:text-ink-primary hover:bg-obsidian-800 transition-colors"
          aria-label="Close settings"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Provider selector grid */}
      <div className="grid grid-cols-4 gap-1.5 mb-3">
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
                'text-left rounded-md px-2.5 py-2 border transition-colors duration-150',
                active
                  ? 'bg-obsidian-950 border-cyanice/70 text-ink-primary'
                  : 'bg-obsidian-950/60 border-obsidian-700 text-ink-secondary hover:border-obsidian-600 hover:text-ink-primary',
              ].join(' ')}
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold">{item.label}</span>
                {active && <span className="w-1.5 h-1.5 rounded-full bg-cyanice" />}
              </div>
              <div className="text-[9.5px] font-mono text-ink-muted mt-0.5 truncate">
                {item.subtitle}
              </div>
            </button>
          );
        })}
      </div>

      {/* Endpoint & Model row */}
      <div className="grid grid-cols-12 gap-2 mb-2.5">
        <label className="col-span-7 block">
          <span className="block text-[10px] font-mono uppercase tracking-wider text-ink-muted mb-1">
            Base URL
          </span>
          <input
            type="text"
            value={baseUrl}
            disabled={disabled || provider === 'mock'}
            onChange={(e) => setBaseUrl(e.target.value)}
            placeholder={meta.baseUrl}
            className="w-full rounded-md bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11.5px] font-mono text-ink-primary placeholder:text-ink-muted/60 focus:outline-none focus:border-cyanice/70 disabled:opacity-50"
          />
        </label>

        <label className="col-span-5 block">
          <span className="block text-[10px] font-mono uppercase tracking-wider text-ink-muted mb-1">
            Model
          </span>
          <input
            type="text"
            value={model}
            disabled={disabled || provider === 'mock'}
            onChange={(e) => setModel(e.target.value)}
            placeholder={meta.model}
            className="w-full rounded-md bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11.5px] font-mono text-ink-primary placeholder:text-ink-muted/60 focus:outline-none focus:border-cyanice/70 disabled:opacity-50"
          />
        </label>
      </div>

      {/* API Key + Max steps */}
      <div className="grid grid-cols-12 gap-2 mb-3">
        <div className="col-span-9">
          <div className="flex items-center justify-between mb-1">
            <span className="inline-flex items-center gap-1 text-[10px] font-mono uppercase tracking-wider text-ink-muted">
              <KeyRound className="w-2.5 h-2.5" />
              API Key {meta.requiresKey ? '(BYOK)' : '(Opsional — tidak wajib)'}
            </span>
            {config.has_api_key && !clearKey && (
              <span className="inline-flex items-center gap-1.5 text-[10px] font-mono text-verified">
                <Lock className="w-2.5 h-2.5" />
                {config.api_key_preview ?? 'Configured'}
                <button
                  type="button"
                  onClick={() => setClearKey(true)}
                  className="text-ink-muted hover:text-crimsonstop transition-colors"
                  title="Remove stored key"
                >
                  <Trash2 className="w-2.5 h-2.5" />
                </button>
              </span>
            )}
            {clearKey && (
              <span className="text-[10px] font-mono text-amberwarn">Key will be cleared</span>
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
                    ? 'Tersimpan aman di memori (isi untuk mengganti)'
                    : 'Masukkan BYOK API key (tidak pernah dicatat di log)'
            }
            className="w-full rounded-md bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11.5px] font-mono text-ink-primary placeholder:text-ink-muted/60 focus:outline-none focus:border-cyanice/70 disabled:opacity-50"
          />
        </div>

        <label className="col-span-3 block">
          <span className="block text-[10px] font-mono uppercase tracking-wider text-ink-muted mb-1">
            Max Steps
          </span>
          <input
            type="number"
            min={1}
            max={50}
            value={maxSteps}
            disabled={disabled}
            onChange={(e) => setMaxSteps(Math.max(1, Math.min(50, Number(e.target.value) || 15)))}
            className="w-full rounded-md bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-[11.5px] font-mono tabular-nums text-ink-primary focus:outline-none focus:border-cyanice/70"
          />
        </label>
      </div>

      {/* Zero-token reliability toggles */}
      <div className="grid grid-cols-2 gap-1.5 mb-3">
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

      <div className="flex items-center justify-between pt-2 border-t border-obsidian-700/80">
        <span className="inline-flex items-center gap-1.5 text-[10px] text-ink-muted">
          <ShieldCheck className="w-3.5 h-3.5 text-amberwarn" />
          Safety Gate aktif permanen untuk aksi destruktif &amp; shell.
        </span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md px-2.5 py-1 text-[11px] font-medium text-ink-secondary border border-obsidian-700 hover:text-ink-primary hover:bg-obsidian-800 transition-colors"
          >
            Tutup
          </button>
          <button
            type="submit"
            disabled={disabled}
            className="inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-[11px] font-semibold bg-cyanice text-obsidian-950 hover:bg-sky-300 transition-colors disabled:opacity-50"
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
    className="flex items-center justify-between rounded-md bg-obsidian-950 border border-obsidian-700 px-2.5 py-1.5 text-left hover:border-obsidian-600 transition-colors"
  >
    <div className="min-w-0">
      <div className="text-[11px] font-medium text-ink-primary truncate">{label}</div>
      <div className="text-[9.5px] font-mono text-ink-muted truncate">{hint}</div>
    </div>
    <span
      className={[
        'ml-2 inline-flex h-4 w-7 shrink-0 items-center rounded-full border transition-colors duration-150',
        checked ? 'bg-cyanice/25 border-cyanice/70 justify-end' : 'bg-obsidian-900 border-obsidian-600 justify-start',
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
