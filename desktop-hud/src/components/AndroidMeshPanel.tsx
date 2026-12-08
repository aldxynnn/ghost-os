import React, { useState } from 'react';
import {
  CheckCircle2,
  Eye,
  EyeOff,
  Link2,
  OctagonAlert,
  Play,
  PlugZap,
  RefreshCw,
  Shield,
  ShieldCheck,
  Smartphone,
  Unplug,
  X,
} from 'lucide-react';
import { MeshHandoffBanner } from '@/components/MeshHandoffBanner';
import {
  connectAndroidMesh,
  disconnectAndroidMesh,
  runAndroidMeshMission,
  runAndroidMeshSimulation,
} from '@/lib/wsClient';
import type { AgentMode, DroidPilotSkillSpec, MeshStatusPayload } from '@/types/protocol';

interface AndroidMeshPanelProps {
  apiUrl: string;
  backendPort: number;
  mesh: MeshStatusPayload;
  mode: AgentMode;
  disabled?: boolean;
  onMeshUpdated: (next: MeshStatusPayload) => void;
  onRefreshMesh: () => void;
  onClose: () => void;
}

export const AndroidMeshPanel: React.FC<AndroidMeshPanelProps> = ({
  apiUrl,
  backendPort,
  mesh,
  mode,
  disabled = false,
  onMeshUpdated,
  onRefreshMesh,
  onClose,
}) => {
  const [portInput, setPortInput] = useState<string>(String(mesh.port || 8765));
  const [tokenInput, setTokenInput] = useState<string>('');
  const [showToken, setShowToken] = useState<boolean>(false);
  const [includeSafetyDemo, setIncludeSafetyDemo] = useState<boolean>(false);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null);

  const parsedPort = Math.max(1024, Math.min(65535, Number(portInput) || 8765));
  const portMatchesGhost = parsedPort === backendPort;

  const handleConnect = async (autoAdbForward: boolean) => {
    setBusyAction(autoAdbForward ? 'adb_connect' : 'connect');
    setFeedback(null);
    const res = await connectAndroidMesh(apiUrl, {
      host: '127.0.0.1',
      port: parsedPort,
      remote_port: 8765,
      token: tokenInput.trim() || undefined,
      auto_adb_forward: autoAdbForward,
    });
    setBusyAction(null);
    if (res.error) {
      setFeedback({ kind: 'error', text: res.error });
      return;
    }
    if (res.status) {
      onMeshUpdated(res.status);
      setTokenInput('');
      setFeedback({
        kind: 'ok',
        text: `Paired with ${res.status.device_model || 'Android'} (v${res.status.protocol_version} · ${res.status.available_skills.length} skills).`,
      });
    }
  };

  const handleDisconnect = async () => {
    setBusyAction('disconnect');
    setFeedback(null);
    const next = await disconnectAndroidMesh(apiUrl);
    setBusyAction(null);
    if (next) {
      onMeshUpdated(next);
      setFeedback({ kind: 'ok', text: 'Disconnected from Android Mesh.' });
    }
  };

  const handleRunSimulation = async () => {
    setBusyAction('simulate');
    setFeedback(null);
    const prompt = includeSafetyDemo
      ? '/mesh Checkout best SSD NVMe 1TB deal on Android -> Open Notepad and record {{android_top_pick}}'
      : '/mesh Compare top NVMe SSD 1TB prices on Android marketplace -> Open Notepad and record Android Mesh top pick: {{android_top_pick}}';
    const res = await runAndroidMeshSimulation(apiUrl, {
      prompt,
      mode,
      trigger_safety: includeSafetyDemo,
      connect_only: false,
    });
    setBusyAction(null);
    if (res.error) {
      setFeedback({ kind: 'error', text: res.error });
      return;
    }
    if (res.mesh) {
      onMeshUpdated(res.mesh);
      onClose();
    }
  };

  const handleRunAndroidSkill = async (skill: DroidPilotSkillSpec) => {
    setBusyAction(`skill_${skill.id}`);
    setFeedback(null);
    const defaultParams: Record<string, string> = {};
    if (skill.parameterKeys.length > 0) {
      defaultParams[skill.parameterKeys[0]] = 'NVMe SSD 1TB';
    }
    const res = await runAndroidMeshMission(apiUrl, {
      prompt: `/mesh Run skill:${skill.id} ${skill.name} -> Open Notepad and record Android Mesh top pick: {{android_top_pick}}`,
      mode,
      skill_id: skill.id,
      skill_name: skill.name,
      parameters: defaultParams,
    });
    setBusyAction(null);
    if (res.error) {
      setFeedback({ kind: 'error', text: res.error });
      return;
    }
    if (res.mesh) {
      onMeshUpdated(res.mesh);
      onClose();
    }
  };

  return (
    <section className="border-t border-obsidian-700/90 bg-obsidian-900/90 px-4 py-3 animate-card-reveal">
      {/* Header Row */}
      <div className="flex items-center justify-between gap-2 mb-2.5">
        <div className="flex items-center gap-2 min-w-0">
          <div
            className={[
              'flex h-6 w-6 shrink-0 items-center justify-center rounded-[5px] border',
              mesh.connected
                ? 'bg-verified-soft border-verified/45 text-verified'
                : 'bg-obsidian-950 border-obsidian-700 text-ink-secondary',
            ].join(' ')}
          >
            <Smartphone className="w-3.5 h-3.5" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <h3 className="text-[11.5px] font-semibold text-ink-primary truncate">
                Android Mesh Pairing · DroidPilot v{mesh.protocol_version || '3.1'}
              </h3>
              <span
                className={[
                  'rounded px-1.5 py-px text-[8.5px] font-mono font-semibold uppercase border shrink-0',
                  mesh.connected
                    ? 'bg-verified-soft text-verified border-verified/40'
                    : 'bg-obsidian-950 text-ink-muted border-obsidian-700',
                ].join(' ')}
              >
                {mesh.connected ? (mesh.simulated ? 'SIM ONLINE' : 'ONLINE') : 'OFFLINE'}
              </span>
            </div>
            <p className="text-[9.5px] font-mono text-ink-muted truncate">
              {mesh.connected
                ? `${mesh.device_model || 'Android'} · ${mesh.endpoint} · ${mesh.available_skills.length} skills`
                : 'Loopback-only ws://127.0.0.1 tunnel via adb forward · 192-bit token'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            onClick={onRefreshMesh}
            title="Refresh Mesh Status"
            className="inline-flex h-6 w-6 items-center justify-center rounded-[5px] bg-obsidian-950 border border-obsidian-700 text-ink-secondary hover:text-cyanice-text hover:border-cyanice/60 transition-colors"
          >
            <RefreshCw className="w-3 h-3" />
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close Android Mesh panel"
            className="inline-flex h-6 w-6 items-center justify-center rounded-[5px] bg-obsidian-950 border border-obsidian-700 text-ink-muted hover:text-ink-primary transition-colors"
          >
            <X className="w-3 h-3" />
          </button>
        </div>
      </div>

      {/* Loopback Pairing Form */}
      <div className="rounded-[8px] bg-obsidian-950 border border-obsidian-700 p-2.5 space-y-2">
        <div className="grid grid-cols-1 sm:grid-cols-12 gap-2">
          <div className="sm:col-span-3">
            <label className="block text-[9px] font-mono uppercase tracking-[0.08em] text-ink-muted mb-1">
              ADB Port
            </label>
            <input
              type="number"
              min={1024}
              max={65535}
              value={portInput}
              disabled={disabled || busyAction !== null}
              onChange={(e) => setPortInput(e.target.value)}
              className="w-full rounded-[5px] bg-obsidian-900 border border-obsidian-700 px-2 py-1 text-[11px] font-mono text-ink-primary focus:outline-none focus:border-cyanice"
            />
          </div>

          <div className="sm:col-span-9">
            <label className="flex items-center justify-between text-[9px] font-mono uppercase tracking-[0.08em] text-ink-muted mb-1">
              <span>192-bit DroidPilot Pairing Token</span>
              <span className="inline-flex items-center gap-1 text-verified">
                <Shield className="w-2.5 h-2.5" />
                127.0.0.1 only
              </span>
            </label>
            <div className="flex items-center gap-1.5">
              <input
                type={showToken ? 'text' : 'password'}
                value={tokenInput}
                disabled={disabled || busyAction !== null}
                onChange={(e) => setTokenInput(e.target.value)}
                placeholder="Paste 192-bit token from DroidPilot Mesh screen…"
                className="flex-1 min-w-0 rounded-[5px] bg-obsidian-900 border border-obsidian-700 px-2.5 py-1 text-[11px] font-mono text-ink-primary placeholder:text-ink-muted focus:outline-none focus:border-cyanice"
              />
              <button
                type="button"
                onClick={() => setShowToken((v) => !v)}
                title={showToken ? 'Hide token' : 'Show token'}
                className="inline-flex h-[26px] w-[26px] shrink-0 items-center justify-center rounded-[5px] bg-obsidian-900 border border-obsidian-700 text-ink-secondary hover:text-ink-primary"
              >
                {showToken ? <EyeOff className="w-3 h-3" /> : <Eye className="w-3 h-3" />}
              </button>
            </div>
          </div>
        </div>

        {portMatchesGhost && !mesh.connected && (
          <p className="text-[9.5px] font-mono text-ink-muted leading-snug">
            Tip: DroidPilot listens on Android <code className="text-ink-secondary">tcp:8765</code>.
            If GhostOS uses local port {backendPort}, you can set ADB Port to{' '}
            <button
              type="button"
              onClick={() => setPortInput(String(backendPort + 1))}
              className="text-cyanice-text hover:underline"
            >
              {backendPort + 1}
            </button>{' '}
            to forward <code className="text-ink-secondary">tcp:{backendPort + 1} → tcp:8765</code>.
          </p>
        )}

        {/* Primary Action Buttons */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              disabled={disabled || busyAction !== null}
              onClick={() => void handleConnect(true)}
              className="inline-flex items-center gap-1.5 rounded-[6px] px-2.5 py-1.5 text-[10.5px] font-semibold bg-cyanice text-ink-onaccent hover:bg-cyanice-bright transition-colors disabled:opacity-45"
            >
              <PlugZap className="w-3.5 h-3.5" />
              <span>
                {busyAction === 'adb_connect' ? 'Forwarding…' : 'Auto ADB Forward & Connect'}
              </span>
            </button>

            <button
              type="button"
              disabled={disabled || busyAction !== null}
              onClick={() => void handleConnect(false)}
              className="inline-flex items-center gap-1 rounded-[6px] px-2 py-1.5 text-[10.5px] font-medium bg-obsidian-900 text-ink-primary border border-obsidian-700 hover:border-cyanice/60 hover:text-cyanice-text transition-colors disabled:opacity-45"
            >
              <Link2 className="w-3 h-3" />
              <span>{busyAction === 'connect' ? 'Connecting…' : 'Connect'}</span>
            </button>

            {mesh.connected && (
              <button
                type="button"
                disabled={disabled || busyAction !== null}
                onClick={() => void handleDisconnect()}
                className="inline-flex items-center gap-1 rounded-[6px] px-2 py-1.5 text-[10.5px] font-medium bg-crimsonstop-soft text-crimsonstop border border-crimsonstop/45 hover:bg-crimsonstop hover:text-white transition-colors disabled:opacity-45"
              >
                <Unplug className="w-3 h-3" />
                <span>Disconnect</span>
              </button>
            )}
          </div>

          <div className="flex items-center gap-2">
            <label className="inline-flex items-center gap-1 text-[9.5px] font-mono text-ink-muted cursor-pointer select-none">
              <input
                type="checkbox"
                checked={includeSafetyDemo}
                onChange={(e) => setIncludeSafetyDemo(e.target.checked)}
                className="rounded border-obsidian-600 bg-obsidian-900 accent-[rgb(var(--g-accent))]"
              />
              <span>Safety Gate</span>
            </label>
            <button
              type="button"
              disabled={disabled || busyAction !== null}
              onClick={() => void handleRunSimulation()}
              className="inline-flex items-center gap-1.5 rounded-[6px] px-2.5 py-1.5 text-[10.5px] font-semibold bg-obsidian-900 text-cyanice-text border border-cyanice/50 hover:bg-cyanice-soft transition-colors disabled:opacity-45"
            >
              <Play className="w-3 h-3" />
              <span>{busyAction === 'simulate' ? 'Running…' : 'Run Mesh Simulation'}</span>
            </button>
          </div>
        </div>
      </div>

      {/* Inline Status / Diagnostic Feedback */}
      {feedback && (
        <div
          className={[
            'mt-2 flex items-center gap-1.5 rounded-[6px] border px-2.5 py-1.5 text-[10.5px]',
            feedback.kind === 'ok'
              ? 'bg-verified-soft border-verified/40 text-verified'
              : 'bg-crimsonstop-soft border-crimsonstop/50 text-crimsonstop',
          ].join(' ')}
        >
          {feedback.kind === 'ok' ? (
            <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
          ) : (
            <OctagonAlert className="w-3.5 h-3.5 shrink-0" />
          )}
          <span className="min-w-0 truncate">{feedback.text}</span>
        </div>
      )}

      {/* Connected Capabilities + Available Android Skills */}
      {mesh.connected && (
        <div className="mt-2.5 space-y-2">
          <div className="flex flex-wrap items-center gap-1.5 text-[9.5px] font-mono">
            <span className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 bg-obsidian-950 border border-obsidian-700 text-ink-secondary">
              App v{mesh.app_version || '3.0.0'}
            </span>
            <span
              className={[
                'inline-flex items-center gap-1 rounded px-1.5 py-0.5 border',
                mesh.accessibility_ready
                  ? 'bg-verified-soft border-verified/35 text-verified'
                  : 'bg-amberwarn-soft border-amberwarn/40 text-amberwarn',
              ].join(' ')}
            >
              Accessibility: {mesh.accessibility_ready ? 'Ready' : 'Off'}
            </span>
            <span
              className={[
                'inline-flex items-center gap-1 rounded px-1.5 py-0.5 border',
                mesh.guardian_enabled
                  ? 'bg-verified-soft border-verified/35 text-verified'
                  : 'bg-obsidian-950 border-obsidian-700 text-ink-muted',
              ].join(' ')}
            >
              <ShieldCheck className="w-3 h-3" />
              Guardian: {mesh.guardian_enabled ? 'Enabled' : 'Off'}
            </span>
          </div>

          {mesh.available_skills.length > 0 && (
            <div className="rounded-[7px] bg-obsidian-950 border border-obsidian-700 overflow-hidden">
              <div className="flex items-center justify-between px-2.5 py-1 bg-obsidian-925 border-b border-obsidian-700/80 text-[9px] font-mono uppercase tracking-[0.09em] text-ink-muted">
                <span>Available Android Skills ({mesh.available_skills.length})</span>
                <span>1-click Android → Windows</span>
              </div>
              <div className="divide-y divide-obsidian-700/60 max-h-[124px] overflow-y-auto stealth-scroll">
                {mesh.available_skills.map((sk) => (
                  <div
                    key={sk.id}
                    className="flex items-center justify-between gap-2 px-2.5 py-1.5 hover:bg-obsidian-900/70 transition-colors"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono text-[9.5px] text-cyanice-text shrink-0">
                          #{sk.id}
                        </span>
                        <span className="text-[11px] font-medium text-ink-primary truncate">
                          {sk.name}
                        </span>
                      </div>
                      {sk.parameterKeys.length > 0 && (
                        <div className="text-[9px] font-mono text-ink-muted truncate">
                          params: {sk.parameterKeys.join(', ')}
                        </div>
                      )}
                    </div>
                    <button
                      type="button"
                      disabled={disabled || busyAction !== null}
                      onClick={() => void handleRunAndroidSkill(sk)}
                      className="inline-flex items-center gap-1 rounded-[5px] px-2 py-1 text-[9.5px] font-mono font-semibold bg-cyanice-soft text-cyanice-text border border-cyanice/40 hover:bg-cyanice hover:text-ink-onaccent transition-colors shrink-0 disabled:opacity-45"
                    >
                      <Play className="w-2.5 h-2.5" />
                      Run
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Last Cross-Device Handoff / Artifact Summary */}
      {(mesh.last_artifact || mesh.handoff_stage !== 'idle') && (
        <div className="mt-2">
          <MeshHandoffBanner mesh={mesh} compact />
        </div>
      )}
    </section>
  );
};
