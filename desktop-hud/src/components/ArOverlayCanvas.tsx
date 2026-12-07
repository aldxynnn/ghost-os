import React from 'react';
import type { HighlightPayload, HighlightVariant } from '@/types/protocol';

interface ArOverlayCanvasProps {
  highlight: HighlightPayload;
}

const VARIANT_PALETTE: Record<
  HighlightVariant,
  { stroke: string; fill: string; badgeText: string; badgeBg: string; tag: string; pulse: boolean }
> = {
  active: {
    stroke: '#38BDF8',
    fill: 'rgba(56, 189, 248, 0.075)',
    badgeText: '#38BDF8',
    badgeBg: 'rgba(56, 189, 248, 0.14)',
    tag: 'AUTO-ACT',
    pulse: true,
  },
  guide: {
    stroke: '#38BDF8',
    fill: 'rgba(56, 189, 248, 0.065)',
    badgeText: '#38BDF8',
    badgeBg: 'rgba(56, 189, 248, 0.14)',
    tag: 'CO-PILOT AR',
    pulse: true,
  },
  safety: {
    stroke: '#F59E0B',
    fill: 'rgba(245, 158, 11, 0.10)',
    badgeText: '#F59E0B',
    badgeBg: 'rgba(245, 158, 11, 0.16)',
    tag: 'SAFETY PAUSE',
    pulse: true,
  },
  verified: {
    stroke: '#10B981',
    fill: 'rgba(16, 185, 129, 0.085)',
    badgeText: '#10B981',
    badgeBg: 'rgba(16, 185, 129, 0.14)',
    tag: 'VERIFIED',
    pulse: false,
  },
  error: {
    stroke: '#EF4444',
    fill: 'rgba(239, 68, 68, 0.10)',
    badgeText: '#EF4444',
    badgeBg: 'rgba(239, 68, 68, 0.16)',
    tag: 'HALTED',
    pulse: false,
  },
};

export const ArOverlayCanvas: React.FC<ArOverlayCanvasProps> = ({ highlight }) => {
  if (!highlight.visible || !highlight.rect) {
    return null;
  }

  const { rect, variant, label, instruction, step_index, total_steps, target_ref, action } =
    highlight;
  const palette = VARIANT_PALETTE[variant] ?? VARIANT_PALETTE.active;

  const pad = 6;
  const boxLeft = Math.round(rect.left - pad);
  const boxTop = Math.round(rect.top - pad);
  const boxWidth = Math.max(20, Math.round(rect.right - rect.left + pad * 2));
  const boxHeight = Math.max(20, Math.round(rect.bottom - rect.top + pad * 2));
  const cornerLen = Math.max(11, Math.min(22, Math.floor(Math.min(boxWidth, boxHeight) * 0.36)));

  const viewW = highlight.viewport?.width || window.innerWidth || 1920;
  const viewH = highlight.viewport?.height || window.innerHeight || 1080;

  // Smart viewport edge clamping for anchored tooltip label across 100%/125%/150% scaling
  const tooltipMaxWidth = Math.min(340, Math.max(220, viewW - 24));
  const placeBelow = boxTop < 96;
  const tooltipLeft = Math.max(12, Math.min(boxLeft, viewW - tooltipMaxWidth - 12));
  const tooltipTop = placeBelow
    ? Math.min(viewH - 88, boxTop + boxHeight + 12)
    : Math.max(12, boxTop - 12);

  const centerX = Math.round((rect.left + rect.right) / 2);
  const centerY = Math.round((rect.top + rect.bottom) / 2);
  const rawW = Math.round(rect.right - rect.left);
  const rawH = Math.round(rect.bottom - rect.top);
  const showCrosshair = action === 'click' || action === 'double_click' || action === 'right_click';
  const bracketPulseClass = palette.pulse ? 'animate-bracket-pulse' : '';
  const showReadoutAbove = boxTop + boxHeight + 28 > viewH;

  return (
    <div
      className="fixed inset-0 pointer-events-none select-none overflow-hidden"
      aria-hidden="true"
    >
      {/* Subtle outer focus frame + precision L-shaped optical corner brackets */}
      <div
        key={`${boxLeft}-${boxTop}-${boxWidth}-${boxHeight}-${variant}`}
        style={{
          left: `${boxLeft}px`,
          top: `${boxTop}px`,
          width: `${boxWidth}px`,
          height: `${boxHeight}px`,
          backgroundColor: palette.fill,
          borderColor: `${palette.stroke}4D`,
        }}
        className="absolute border rounded-[2px] animate-bracket-lock transition-all duration-150 ease-out"
      >
        {/* Subtle inset hairline framing */}
        <span
          style={{ borderColor: `${palette.stroke}22` }}
          className="absolute inset-[2px] border border-dashed rounded-[1px]"
        />

        {/* Top-left bracket */}
        <span
          style={{
            width: cornerLen,
            height: cornerLen,
            borderColor: palette.stroke,
          }}
          className={`absolute -left-[2.5px] -top-[2.5px] border-l-[2.5px] border-t-[2.5px] ${bracketPulseClass}`}
        />
        {/* Top-right bracket */}
        <span
          style={{
            width: cornerLen,
            height: cornerLen,
            borderColor: palette.stroke,
          }}
          className={`absolute -right-[2.5px] -top-[2.5px] border-r-[2.5px] border-t-[2.5px] ${bracketPulseClass}`}
        />
        {/* Bottom-left bracket */}
        <span
          style={{
            width: cornerLen,
            height: cornerLen,
            borderColor: palette.stroke,
          }}
          className={`absolute -left-[2.5px] -bottom-[2.5px] border-l-[2.5px] border-b-[2.5px] ${bracketPulseClass}`}
        />
        {/* Bottom-right bracket */}
        <span
          style={{
            width: cornerLen,
            height: cornerLen,
            borderColor: palette.stroke,
          }}
          className={`absolute -right-[2.5px] -bottom-[2.5px] border-r-[2.5px] border-b-[2.5px] ${bracketPulseClass}`}
        />

        {/* Subtle center targeting reticle tick */}
        {showCrosshair && (
          <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2">
            <span
              style={{ borderColor: `${palette.stroke}70` }}
              className="block h-4 w-4 rounded-full border"
            />
            <span
              style={{ backgroundColor: palette.stroke }}
              className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 block h-2.5 w-[1.25px]"
            />
            <span
              style={{ backgroundColor: palette.stroke }}
              className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 block h-[1.25px] w-2.5"
            />
          </div>
        )}

        {/* Micro coordinate readout pill docked outside bottom-right */}
        {boxWidth >= 96 && (
          <div
            style={{ borderColor: '#272E40' }}
            className={[
              'absolute right-0 rounded-[4px] bg-[#0B0D11]/95 border px-1.5 py-[1.5px] font-mono text-[9px] tabular-nums text-[#9CA8BC] whitespace-nowrap shadow-[0_6px_16px_rgba(0,0,0,0.65)]',
              showReadoutAbove ? '-top-[22px]' : '-bottom-[22px]',
            ].join(' ')}
          >
            {target_ref ? (
              <>
                <span style={{ color: palette.stroke }} className="font-semibold">
                  {target_ref}
                </span>
                <span className="text-[#4B5569]"> · </span>
              </>
            ) : null}
            {centerX},{centerY} <span className="text-[#4B5569]">·</span> {rawW}×{rawH}
          </div>
        )}
      </div>

      {/* Anchored Stealth Obsidian Tooltip Label (outer wrapper prevents keyframe transform conflict) */}
      <div
        style={{
          left: `${tooltipLeft}px`,
          ...(placeBelow
            ? { top: `${tooltipTop}px` }
            : { bottom: `${Math.max(12, viewH - tooltipTop)}px` }),
          maxWidth: `${tooltipMaxWidth}px`,
        }}
        className="absolute"
      >
        <div
          style={{ borderColor: '#2A3246' }}
          className="rounded-[8px] bg-[#0B0D11]/[0.965] border shadow-[0_18px_40px_-12px_rgba(0,0,0,0.9)] overflow-hidden animate-panel-in"
        >
          <div style={{ backgroundColor: palette.stroke }} className="h-[2px] w-full" />
          <div className="px-3 py-2">
            <div className="flex items-center gap-1.5 min-w-0">
              <span
                style={{
                  color: palette.badgeText,
                  backgroundColor: palette.badgeBg,
                  borderColor: `${palette.stroke}55`,
                }}
                className="shrink-0 rounded-[4px] px-1.5 py-[1px] font-mono text-[8.5px] font-semibold uppercase tracking-[0.09em] border whitespace-nowrap"
              >
                {palette.tag}
              </span>
              {step_index > 0 && (
                <span className="shrink-0 font-mono text-[9.5px] tabular-nums text-[#9CA8BC]">
                  {String(step_index).padStart(2, '0')}
                  {total_steps ? `/${String(total_steps).padStart(2, '0')}` : ''}
                </span>
              )}
              {label && (
                <span className="text-[11px] font-semibold text-[#F1F5F9] truncate">{label}</span>
              )}
            </div>
            {instruction && (
              <p className="mt-1 text-[11px] leading-[1.45] text-[#B8C2D4]">{instruction}</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
