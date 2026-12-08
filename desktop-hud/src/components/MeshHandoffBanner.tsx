import React from 'react';
import {
  ArrowRight,
  CheckCircle2,
  Monitor,
  OctagonAlert,
  ShieldAlert,
  Smartphone,
} from 'lucide-react';
import type { MeshHandoffStage, MeshStatusPayload } from '@/types/protocol';

interface MeshHandoffBannerProps {
  mesh: MeshStatusPayload;
  compact?: boolean;
}

type NodeState = 'idle' | 'active' | 'done' | 'safety' | 'error';

function resolveNodeStates(stage: MeshHandoffStage): [NodeState, NodeState, NodeState] {
  switch (stage) {
    case 'windows_dispatch':
      return ['active', 'idle', 'idle'];
    case 'android_running':
      return ['done', 'active', 'idle'];
    case 'android_safety_pause':
      return ['done', 'safety', 'idle'];
    case 'handoff_to_windows':
    case 'windows_running':
      return ['done', 'done', 'active'];
    case 'completed':
      return ['done', 'done', 'done'];
    case 'stopped':
    case 'failed':
      return ['done', 'error', 'idle'];
    default:
      return ['idle', 'idle', 'idle'];
  }
}

function nodePillClasses(state: NodeState): string {
  switch (state) {
    case 'active':
      return 'bg-cyanice-soft border-cyanice text-cyanice-text';
    case 'done':
      return 'bg-verified-soft border-verified/45 text-verified';
    case 'safety':
      return 'bg-amberwarn-soft border-amberwarn/60 text-amberwarn';
    case 'error':
      return 'bg-crimsonstop-soft border-crimsonstop/55 text-crimsonstop';
    default:
      return 'bg-obsidian-900 border-obsidian-700 text-ink-muted';
  }
}

export const MeshHandoffBanner: React.FC<MeshHandoffBannerProps> = ({
  mesh,
  compact = false,
}) => {
  const [n1, n2, n3] = resolveNodeStates(mesh.handoff_stage);
  const artifact = mesh.last_artifact;
  const topPick = mesh.shared_context?.android_top_pick;

  return (
    <div
      className={[
        'hud-no-drag rounded-[8px] obsidian-surface overflow-hidden animate-card-reveal',
        compact ? 'px-2.5 py-2' : 'mt-1.5 px-3 py-2',
      ].join(' ')}
    >
      {/* Cross-Device Handoff Pipeline Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 min-w-0">
          <span
            className={`inline-flex items-center gap-1 rounded-[5px] border px-1.5 py-[2px] text-[9.5px] font-mono font-semibold ${nodePillClasses(n1)}`}
          >
            <Monitor className="w-3 h-3" />
            Windows
          </span>
          <ArrowRight className="w-3 h-3 text-ink-muted shrink-0" />
          <span
            className={`inline-flex items-center gap-1 rounded-[5px] border px-1.5 py-[2px] text-[9.5px] font-mono font-semibold ${nodePillClasses(n2)}`}
          >
            <Smartphone className="w-3 h-3" />
            Android
            {n2 === 'active' && (
              <span className="h-1.5 w-1.5 rounded-full bg-cyanice animate-pulse-subtle" />
            )}
            {n2 === 'safety' && <ShieldAlert className="w-3 h-3" />}
          </span>
          <ArrowRight className="w-3 h-3 text-ink-muted shrink-0" />
          <span
            className={`inline-flex items-center gap-1 rounded-[5px] border px-1.5 py-[2px] text-[9.5px] font-mono font-semibold ${nodePillClasses(n3)}`}
          >
            <Monitor className="w-3 h-3" />
            Windows
            {n3 === 'active' && (
              <span className="h-1.5 w-1.5 rounded-full bg-cyanice animate-pulse-subtle" />
            )}
          </span>
        </div>

        <span className="font-mono text-[9.5px] text-ink-muted truncate max-w-[230px]">
          {mesh.device_model || 'DroidPilot'} · v{mesh.protocol_version}
          {mesh.simulated ? ' · SIM' : ''}
        </span>
      </div>

      {/* Compact MESH_ARTIFACT Preview */}
      {artifact && (
        <div className="mt-1.5 flex items-start justify-between gap-2 rounded-[6px] bg-obsidian-950 border border-obsidian-700/85 px-2.5 py-1.5 text-[10.5px]">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-1.5">
              {artifact.status === 'SUCCESS' ? (
                <CheckCircle2 className="w-3 h-3 text-verified shrink-0" />
              ) : (
                <OctagonAlert className="w-3 h-3 text-crimsonstop shrink-0" />
              )}
              <span className="font-mono text-[9px] font-semibold uppercase tracking-[0.06em] text-cyanice-text">
                MESH_ARTIFACT · {artifact.mode}
              </span>
              <span
                className={[
                  'rounded px-1 py-px text-[8.5px] font-mono uppercase border',
                  artifact.status === 'SUCCESS'
                    ? 'bg-verified-soft text-verified border-verified/35'
                    : 'bg-crimsonstop-soft text-crimsonstop border-crimsonstop/40',
                ].join(' ')}
              >
                {artifact.status}
              </span>
            </div>
            <p className="mt-0.5 text-[10.5px] text-ink-primary truncate">
              {topPick || artifact.summary}
            </p>
            {topPick && artifact.summary && topPick !== artifact.summary && !compact && (
              <p className="text-[9.5px] text-ink-muted truncate">{artifact.summary}</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
