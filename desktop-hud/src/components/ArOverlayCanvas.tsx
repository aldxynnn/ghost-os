import React from 'react';
import type { HighlightPayload, HighlightVariant } from '@/types/protocol';

interface ArOverlayCanvasProps {
  highlight: HighlightPayload;
}

const VARIANT_PALETTE: Record<
  HighlightVariant,
  { stroke: string; fill: string; badgeText: string; badgeBg: string; tag: string }
> = {
  active: {
    stroke: '#38BDF8',
    fill: 'rgba(56, 189, 248, 0.08)',
    badgeText: '#38BDF8',
    badgeBg: 'rgba(56, 189, 248, 0.14)',
    tag: 'AUTO-ACT',
  },
  guide: {
    stroke: '#38BDF8',
    fill: 'rgba(56, 189, 248, 0.07)',
    badgeText: '#38BDF8',
    badgeBg: 'rgba(56, 189, 248, 0.14)',
    tag: 'CO-PILOT AR',
  },
  safety: {
    stroke: '#F59E0B',
    fill: 'rgba(245, 158, 11, 0.11)',
    badgeText: '#F59E0B',
    badgeBg: 'rgba(245, 158, 11, 0.16)',
    tag: 'SAFETY PAUSE',
  },
  verified: {
    stroke: '#10B981',
    fill: 'rgba(16, 185, 129, 0.09)',
    badgeText: '#10B981',
    badgeBg: 'rgba(16, 185, 129, 0.14)',
    tag: 'VERIFIED',
  },
  error: {
    stroke: '#EF4444',
    fill: 'rgba(239, 68, 68, 0.11)',
    badgeText: '#EF4444',
    badgeBg: 'rgba(239, 68, 68, 0.16)',
    tag: 'HALTED',
  },
};

export const ArOverlayCanvas: React.FC<ArOverlayCanvasProps> = ({ highlight }) => {
  if (!highlight.visible || !highlight.rect) {
    return null;
  }

  const { rect, variant, label, instruction, step_index, total_steps, target_ref, action } =
    highlight;
  const palette = VARIANT_PALETTE[variant] ?? VARIANT_PALETTE.active;

  const pad = 5;
  const boxLeft = Math.round(rect.left - pad);
  const boxTop = Math.round(rect.top - pad);
  const boxWidth = Math.max(18, Math.round(rect.right - rect.left + pad * 2));
  const boxHeight = Math.max(18, Math.round(rect.bottom - rect.top + pad * 2));
  const cornerLen = Math.max(10, Math.min(20, Math.floor(Math.min(boxWidth, boxHeight) * 0.35)));

  const viewW = highlight.viewport?.width || window.innerWidth || 1920;
  const viewH = highlight.viewport?.height || window.innerHeight || 1080;

  // Smart viewport edge clamping for anchored tooltip label
  const tooltipMaxWidth = 310;
  const placeBelow = boxTop < 92;
  const tooltipLeft = Math.max(12, Math.min(boxLeft, viewW - tooltipMaxWidth - 12));
  const tooltipTop = placeBelow
    ? Math.min(viewH - 86, boxTop + boxHeight + 10)
    : Math.max(12, boxTop - 10);

  const centerX = Math.round((rect.left + rect.right) / 2);
  const centerY = Math.round((rect.top + rect.bottom) / 2);
  const rawW = Math.round(rect.right - rect.left);
  const rawH = Math.round(rect.bottom - rect.top);
  const showCrosshair = action === 'click' || action === 'double_click' || action === 'right_click';

  return (
    <div
      className="fixed inset-0 pointer-events-none select-none overflow-hidden"
      aria-hidden="true"
    >
      {/* Subtle outer frame + precision L-shaped corner brackets */}
      <div
        key={`${boxLeft}-${boxTop}-${boxWidth}-${boxHeight}-${variant}`}
        style={{
          left: `${boxLeft}px`,
          top: `${boxTop}px`,
          width: `${boxWidth}px`,
          height: `${boxHeight}px`,
          backgroundColor: palette.fill,
          borderColor: `${palette.stroke}55`,
        }}
        className="absolute border rounded-[2px] animate-bracket-lock transition-all duration-150 ease-out"
      >
        {/* Top-left bracket */}
        <span
          style={{
            width: cornerLen,
            height: cornerLen,
            borderColor: palette.stroke,
          }}
          className="absolute -left-[2px] -top-[2px] border-l-[2.5px] border-t-[2.5px]"
        />
        {/* Top-right bracket */}
        <span
          style={{
            width: cornerLen,
            height: cornerLen,
            borderColor: palette.stroke,
          }}
          className="absolute -right-[2px] -top-[2px] border-r-[2.5px] border-t-[2.5px]"
        />
        {/* Bottom-left bracket */}
        <span
          style={{
            width: cornerLen,
            height: cornerLen,
            borderColor: palette.stroke,
          }}
          className="absolute -left-[2px] -bottom-[2px] border-l-[2.5px] border-b-[2.5px]"
        />
        {/* Bottom-right bracket */}
        <span
          style={{
            width: cornerLen,
            height: cornerLen,
            borderColor: palette.stroke,
          }}
          className="absolute -right-[2px] -bottom-[2px] border-r-[2.5px] border-b-[2.5px]"
        />

        {/* Subtle center targeting tick */}
        {showCrosshair && (
          <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2">
            <span
              style={{ backgroundColor: palette.stroke }}
              className="block h-2.5 w-[1.5px] mx-auto opacity-85"
            />
            <span
              style={{ backgroundColor: palette.stroke }}
              className="block h-[1.5px] w-2.5 -mt-[5.75px] opacity-85"
            />
          </div>
        )}

        {/* Micro coordinate readout pill docked at bottom-right of bounding box */}
        {boxWidth >= 110 && (
          <div
            style={{ borderColor: '#252B3B' }}
            className="absolute -bottom-[20px] right-0 rounded-[3px] bg-[#0B0D11]/92 border px-1.5 py-[1px] font-mono text-[9px] tabular-nums text-[#8E99AD] whitespace-nowrap"
          >
            {target_ref ? `${target_ref} · ` : ''}
            {centerX},{centerY} · {rawW}×{rawH}
          </div>
        )}
      </div>

      {/* Anchored Stealth Obsidian Tooltip Label */}
      <div
        style={{
          left: `${tooltipLeft}px`,
          top: `${tooltipTop}px`,
          maxWidth: `${tooltipMaxWidth}px`,
          transform: placeBelow ? 'translateY(0)' : 'translateY(-100%)',
          borderColor: '#252B3B',
        }}
        className="absolute rounded-[7px] bg-[#0B0D11]/95 border shadow-[0_14px_34px_-10px_rgba(0,0,0,0.85)] overflow-hidden animate-panel-in"
      >
        <div style={{ backgroundColor: palette.stroke }} className="h-[1.5px] w-full" />
        <div className="px-2.5 py-2">
          <div className="flex items-center gap-1.5">
            <span
              style={{
                color: palette.badgeText,
                backgroundColor: palette.badgeBg,
                borderColor: `${palette.stroke}55`,
              }}
              className="rounded px-1.5 py-[1px] font-mono text-[9px] font-semibold uppercase tracking-[0.08em] border"
            >
              {palette.tag}
            </span>
            {step_index > 0 && (
              <span className="font-mono text-[9.5px] tabular-nums text-[#8E99AD]">
                STEP {String(step_index).padStart(2, '0')}
                {total_steps ? `/${String(total_steps).padStart(2, '0')}` : ''}
              </span>
            )}
            {label && (
              <span className="text-[10.5px] font-semibold text-[#EDF1F7] truncate">{label}</span>
            )}
          </div>
          {instruction && (
            <p className="mt-1 text-[11px] leading-snug text-[#B4BECE]">{instruction}</p>
          )}
        </div>
      </div>
    </div>
  );
};
