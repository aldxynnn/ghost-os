import React, { useEffect, useRef } from 'react';
import { DEFAULT_THEME, THEME_PRESETS } from '@/lib/themes';
import {
  formatActionBadge,
  type HighlightPayload,
  type Rect,
  type ThemeId,
} from '@/types/protocol';

interface ArOverlayCanvasProps {
  highlight: HighlightPayload;
  theme?: ThemeId;
}

function rectCenter(rect: Rect): { x: number; y: number } {
  return {
    x: Math.round((rect.left + rect.right) / 2),
    y: Math.round((rect.top + rect.bottom) / 2),
  };
}

function buildCurvedTrajectory(
  from: { x: number; y: number },
  to: { x: number; y: number }
): {
  d: string;
  midX: number;
  midY: number;
  distance: number;
  arrowPoints: string;
} {
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  const distance = Math.hypot(dx, dy);
  if (distance < 12) {
    return { d: '', midX: to.x, midY: to.y, distance, arrowPoints: '' };
  }

  // Gentle perpendicular bend so the vector line reads like a precision flight arc
  const bend = Math.min(48, Math.max(12, distance * 0.14));
  const nx = -dy / distance;
  const ny = dx / distance;
  // Prefer arching slightly upward for natural optical scan
  const sign = ny <= 0 ? 1 : -1;
  const cx = (from.x + to.x) / 2 + nx * bend * sign;
  const cy = (from.y + to.y) / 2 + ny * bend * sign;

  const d = `M ${from.x} ${from.y} Q ${cx.toFixed(1)} ${cy.toFixed(1)} ${to.x} ${to.y}`;
  // Quadratic Bézier midpoint at t = 0.5
  const midX = Math.round(0.25 * from.x + 0.5 * cx + 0.25 * to.x);
  const midY = Math.round(0.25 * from.y + 0.5 * cy + 0.25 * to.y);

  // Tangent near destination (t = 0.92) for crisp directional chevron
  const tx = to.x - cx;
  const ty = to.y - cy;
  const tLen = Math.hypot(tx, ty) || 1;
  const ux = tx / tLen;
  const uy = ty / tLen;
  const px = -uy;
  const py = ux;

  // Offset tip slightly back from exact target center so it clears the Ghost Cursor reticle
  const tipOffset = Math.min(18, distance * 0.28);
  const tipX = to.x - ux * tipOffset;
  const tipY = to.y - uy * tipOffset;
  const back = 7.5;
  const wing = 4.2;
  const p1x = (tipX - ux * back + px * wing).toFixed(1);
  const p1y = (tipY - uy * back + py * wing).toFixed(1);
  const p2x = (tipX - ux * back - px * wing).toFixed(1);
  const p2y = (tipY - uy * back - py * wing).toFixed(1);
  const arrowPoints = `${p1x},${p1y} ${tipX.toFixed(1)},${tipY.toFixed(1)} ${p2x},${p2y}`;

  return { d, midX, midY, distance: Math.round(distance), arrowPoints };
}

export const ArOverlayCanvas: React.FC<ArOverlayCanvasProps> = ({
  highlight,
  theme = DEFAULT_THEME,
}) => {
  const lastRectRef = useRef<Rect | null>(null);
  const activeRectKey = highlight.rect
    ? `${highlight.rect.left},${highlight.rect.top},${highlight.rect.right},${highlight.rect.bottom}`
    : '';
  const fallbackPrevRect =
    highlight.visible && highlight.rect && !highlight.prev_rect ? lastRectRef.current : null;

  useEffect(() => {
    if (!highlight.visible || !highlight.rect) {
      lastRectRef.current = null;
      return;
    }
    const prev = lastRectRef.current;
    if (
      !prev ||
      prev.left !== highlight.rect.left ||
      prev.top !== highlight.rect.top ||
      prev.right !== highlight.rect.right ||
      prev.bottom !== highlight.rect.bottom
    ) {
      lastRectRef.current = highlight.rect;
    }
  }, [highlight.visible, activeRectKey, highlight.rect]);

  if (!highlight.visible || !highlight.rect) {
    return null;
  }

  const effectiveTheme: ThemeId = highlight.theme ?? theme;
  const themePreset = THEME_PRESETS[effectiveTheme] ?? THEME_PRESETS.obsidian;
  const {
    rect,
    variant,
    label,
    instruction,
    step_index,
    total_steps,
    target_ref,
    action,
    action_badge,
    action_seq,
    is_skill_replay,
    mode,
  } = highlight;
  const palette =
    themePreset.overlayVariants[variant] ?? themePreset.overlayVariants.active;

  const pad = 6;
  const boxLeft = Math.round(rect.left - pad);
  const boxTop = Math.round(rect.top - pad);
  const boxWidth = Math.max(20, Math.round(rect.right - rect.left + pad * 2));
  const boxHeight = Math.max(20, Math.round(rect.bottom - rect.top + pad * 2));
  const cornerLen = Math.max(
    11,
    Math.min(22, Math.floor(Math.min(boxWidth, boxHeight) * 0.36))
  );

  const viewW = highlight.viewport?.width || window.innerWidth || 1920;
  const viewH = highlight.viewport?.height || window.innerHeight || 1080;

  // Smart viewport edge clamping across 100% / 125% / 150% DPI scaling
  const tooltipMaxWidth = Math.min(352, Math.max(220, viewW - 24));
  const placeBelow = boxTop < 104;
  const tooltipLeft = Math.max(12, Math.min(boxLeft, viewW - tooltipMaxWidth - 12));
  const tooltipTop = placeBelow
    ? Math.min(viewH - 92, boxTop + boxHeight + 14)
    : Math.max(12, boxTop - 14);

  const center = rectCenter(rect);
  const rawW = Math.round(rect.right - rect.left);
  const rawH = Math.round(rect.bottom - rect.top);
  const isAutoActTelemetry =
    mode === 'AUTO_ACT' || variant === 'active' || variant === 'verified';
  const showCrosshair =
    action === 'click' ||
    action === 'double_click' ||
    action === 'right_click' ||
    isAutoActTelemetry;
  const showRipple = isAutoActTelemetry && (variant === 'active' || variant === 'verified');
  const resolvedBadge = (action_badge || formatActionBadge(action)).trim();
  const bracketPulseClass = palette.pulse ? 'animate-bracket-pulse' : '';
  const showReadoutAbove = boxTop + boxHeight + 28 > viewH;

  const prevRectSource = highlight.prev_rect ?? fallbackPrevRect;
  const prevCenter = prevRectSource ? rectCenter(prevRectSource) : null;
  const trajectory =
    prevCenter &&
    isAutoActTelemetry &&
    (Math.abs(prevCenter.x - center.x) > 10 || Math.abs(prevCenter.y - center.y) > 10)
      ? buildCurvedTrajectory(prevCenter, center)
      : null;

  const seqKey = `${action_seq ?? 0}-${boxLeft}-${boxTop}-${boxWidth}-${boxHeight}-${variant}`;
  const isLight = themePreset.mode === 'light';

  return (
    <div
      className="fixed inset-0 pointer-events-none select-none overflow-hidden"
      aria-hidden="true"
    >
      {/* Ghost Cursor Vector Trajectory SVG Layer (strictly click-through) */}
      {trajectory && trajectory.d && prevCenter && (
        <svg
          width={viewW}
          height={viewH}
          viewBox={`0 0 ${viewW} ${viewH}`}
          className="fixed inset-0 w-full h-full pointer-events-none"
        >
          {/* Previous action anchor node */}
          <circle
            cx={prevCenter.x}
            cy={prevCenter.y}
            r={7}
            fill="none"
            stroke={palette.stroke}
            strokeWidth={1.25}
            strokeOpacity={0.42}
          />
          <circle
            cx={prevCenter.x}
            cy={prevCenter.y}
            r={3}
            fill={palette.secondaryStroke}
            fillOpacity={0.9}
          />

          {/* Subtle under-stroke for contrast on both dark & daylight desktops */}
          <path
            d={trajectory.d}
            fill="none"
            stroke={isLight ? 'rgba(255,255,255,0.85)' : 'rgba(11,13,17,0.75)'}
            strokeWidth={3.5}
            strokeLinecap="round"
          />

          {/* Primary smooth precision vector trail */}
          <path
            key={`vec-${seqKey}`}
            d={trajectory.d}
            fill="none"
            stroke={palette.stroke}
            strokeWidth={1.65}
            strokeDasharray="6 4"
            strokeOpacity={0.86}
            strokeLinecap="round"
            className="animate-vector-draw"
          />

          {/* Directional chevron near destination */}
          {trajectory.arrowPoints && (
            <polyline
              points={trajectory.arrowPoints}
              fill="none"
              stroke={palette.secondaryStroke}
              strokeWidth={1.75}
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          )}

          {/* Midpoint vector delta distance chip */}
          {trajectory.distance >= 90 && (
            <g transform={`translate(${trajectory.midX}, ${trajectory.midY - 12})`}>
              <rect
                x={-30}
                y={-9}
                width={60}
                height={18}
                rx={4}
                fill={themePreset.readoutBg}
                stroke={themePreset.readoutBorder}
                strokeWidth={1}
              />
              <text
                x={0}
                y={3.5}
                textAnchor="middle"
                fill={themePreset.inkSecondaryHex}
                fontSize={9}
                fontFamily="'JetBrains Mono Variable', 'JetBrains Mono', Consolas, monospace"
                fontWeight={500}
              >
                Δ {trajectory.distance}px
              </text>
            </g>
          )}
        </svg>
      )}

      {/* Expanding Concentric Target Ripple & Ghost Cursor Lock Marker (AUTO_ACT) */}
      {showRipple && (
        <div
          key={`ripple-${seqKey}`}
          style={{ left: `${center.x}px`, top: `${center.y}px` }}
          className="absolute pointer-events-none"
        >
          <span
            style={{
              borderColor: palette.stroke,
              width: 34,
              height: 34,
              animationFillMode: 'both',
            }}
            className="absolute left-0 top-0 -translate-x-1/2 -translate-y-1/2 rounded-full border-[1.75px] animate-ghost-ripple"
          />
          <span
            style={{
              borderColor: palette.secondaryStroke,
              width: 34,
              height: 34,
              animationFillMode: 'both',
            }}
            className="absolute left-0 top-0 -translate-x-1/2 -translate-y-1/2 rounded-full border-[1.25px] animate-ghost-ripple-slow"
          />
          {/* Miniature Ghost Cursor optical pointer locked onto target center */}
          <svg
            width={22}
            height={22}
            viewBox="0 0 24 24"
            className="relative -left-[2px] -top-[2px] animate-cursor-lock drop-shadow-[0_3px_8px_rgba(0,0,0,0.55)]"
          >
            <path
              d="M4.5 3.5L19.5 11.2L12.6 13.4L10.2 20.3L4.5 3.5Z"
              fill={palette.stroke}
              stroke={isLight ? '#FFFFFF' : '#0B0D11'}
              strokeWidth={1.7}
              strokeLinejoin="round"
            />
            <circle cx={4.5} cy={3.5} r={2.1} fill={palette.secondaryStroke} />
          </svg>
        </div>
      )}

      {/* Outer focus frame + precision L-shaped optical corner brackets */}
      <div
        key={seqKey}
        style={{
          left: `${boxLeft}px`,
          top: `${boxTop}px`,
          width: `${boxWidth}px`,
          height: `${boxHeight}px`,
          backgroundColor: palette.fill,
          borderColor: `${palette.stroke}52`,
        }}
        className="absolute border rounded-[2px] animate-bracket-lock transition-all duration-150 ease-out"
      >
        {/* Subtle inset hairline framing */}
        <span
          style={{ borderColor: `${palette.stroke}28` }}
          className="absolute inset-[2px] border border-dashed rounded-[1px]"
        />

        {/* Top-left bracket */}
        <span
          style={{ width: cornerLen, height: cornerLen, borderColor: palette.stroke }}
          className={`absolute -left-[2.5px] -top-[2.5px] border-l-[2.5px] border-t-[2.5px] ${bracketPulseClass}`}
        />
        {/* Top-right bracket */}
        <span
          style={{ width: cornerLen, height: cornerLen, borderColor: palette.stroke }}
          className={`absolute -right-[2.5px] -top-[2.5px] border-r-[2.5px] border-t-[2.5px] ${bracketPulseClass}`}
        />
        {/* Bottom-left bracket */}
        <span
          style={{ width: cornerLen, height: cornerLen, borderColor: palette.stroke }}
          className={`absolute -left-[2.5px] -bottom-[2.5px] border-l-[2.5px] border-b-[2.5px] ${bracketPulseClass}`}
        />
        {/* Bottom-right bracket */}
        <span
          style={{ width: cornerLen, height: cornerLen, borderColor: palette.stroke }}
          className={`absolute -right-[2.5px] -bottom-[2.5px] border-r-[2.5px] border-b-[2.5px] ${bracketPulseClass}`}
        />

        {/* Subtle center targeting reticle tick */}
        {showCrosshair && (
          <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2">
            <span
              style={{ borderColor: `${palette.stroke}78` }}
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

        {/* Docked non-overlapping telemetry strip: Mini Action Badge + Coordinate Readout */}
        {(resolvedBadge || boxWidth >= 96) && (
          <div
            className={[
              'absolute right-0 inline-flex items-center gap-1.5 whitespace-nowrap',
              showReadoutAbove ? '-top-[24px]' : '-bottom-[24px]',
            ].join(' ')}
          >
            {resolvedBadge && (
              <span
                style={{
                  backgroundColor: palette.stroke,
                  color: themePreset.onAccentHex,
                  boxShadow: isLight
                    ? '0 4px 12px rgba(15,23,42,0.18)'
                    : '0 6px 16px rgba(0,0,0,0.68)',
                }}
                className="inline-flex items-center gap-1 rounded-[4px] px-1.5 py-[2px] font-mono text-[8.5px] font-bold uppercase tracking-[0.09em] whitespace-nowrap"
              >
                <span
                  style={{
                    backgroundColor:
                      effectiveTheme === 'carbon'
                        ? palette.secondaryStroke
                        : themePreset.onAccentHex,
                  }}
                  className="h-1.5 w-1.5 rounded-full"
                />
                <span>{resolvedBadge}</span>
                {is_skill_replay && <span className="opacity-85 font-medium">· SKILL</span>}
              </span>
            )}
            {boxWidth >= 96 && (
              <span
                style={{
                  backgroundColor: themePreset.readoutBg,
                  borderColor: themePreset.readoutBorder,
                  color: themePreset.inkSecondaryHex,
                  boxShadow: isLight
                    ? '0 4px 12px rgba(15,23,42,0.12)'
                    : '0 6px 16px rgba(0,0,0,0.65)',
                }}
                className="rounded-[4px] border px-1.5 py-[1.5px] font-mono text-[9px] tabular-nums whitespace-nowrap"
              >
                {target_ref ? (
                  <>
                    <span style={{ color: palette.badgeText }} className="font-semibold">
                      {target_ref}
                    </span>
                    <span style={{ color: themePreset.inkMutedHex }}> · </span>
                  </>
                ) : null}
                {center.x},{center.y}{' '}
                <span style={{ color: themePreset.inkMutedHex }}>·</span> {rawW}×{rawH}
              </span>
            )}
          </div>
        )}
      </div>

      {/* Anchored Theme-Synced Tooltip Label */}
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
          style={{
            backgroundColor: themePreset.tooltipBg,
            borderColor: themePreset.tooltipBorder,
            boxShadow: themePreset.tooltipShadow,
          }}
          className="rounded-[8px] border overflow-hidden animate-panel-in"
        >
          {/* Crisp flat dual-segment accent bar (Electric Blue + Crimson on Carbon Motorsport) */}
          <div className="h-[2.5px] w-full flex">
            <div style={{ backgroundColor: palette.stroke }} className="h-full flex-1" />
            {effectiveTheme === 'carbon' && (
              <div
                style={{ backgroundColor: palette.secondaryStroke }}
                className="h-full w-10"
              />
            )}
          </div>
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
                {is_skill_replay ? 'SKILL REPLAY' : palette.tag}
              </span>
              {resolvedBadge && (
                <span
                  style={{
                    color: themePreset.inkPrimaryHex,
                    borderColor: themePreset.tooltipBorder,
                  }}
                  className="shrink-0 rounded-[3px] px-1 py-[1px] font-mono text-[8px] font-semibold uppercase tracking-[0.06em] border whitespace-nowrap"
                >
                  {resolvedBadge}
                </span>
              )}
              {step_index > 0 && (
                <span
                  style={{ color: themePreset.inkMutedHex }}
                  className="shrink-0 font-mono text-[9.5px] tabular-nums"
                >
                  {String(step_index).padStart(2, '0')}
                  {total_steps ? `/${String(total_steps).padStart(2, '0')}` : ''}
                </span>
              )}
              {label && (
                <span
                  style={{ color: themePreset.inkPrimaryHex }}
                  className="text-[11px] font-semibold truncate"
                >
                  {label}
                </span>
              )}
            </div>
            {instruction && (
              <p
                style={{ color: themePreset.inkSecondaryHex }}
                className="mt-1 text-[11px] leading-[1.45]"
              >
                {instruction}
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
