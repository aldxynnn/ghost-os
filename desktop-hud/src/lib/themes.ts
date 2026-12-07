import type { HighlightVariant, ThemeId } from '@/types/protocol';

export const THEME_STORAGE_KEY = 'ghostos:theme_v2';
export const DEFAULT_THEME: ThemeId = 'obsidian';

export interface OverlayVariantPalette {
  stroke: string;
  secondaryStroke: string;
  fill: string;
  badgeText: string;
  badgeBg: string;
  tag: string;
  pulse: boolean;
}

export interface ThemePreset {
  id: ThemeId;
  name: string;
  shortName: string;
  subtitle: string;
  mode: 'dark' | 'light';
  swatches: [string, string, string];
  accentHex: string;
  accentTextHex: string;
  secondaryAccentHex: string;
  surfaceHex: string;
  borderHex: string;
  inkPrimaryHex: string;
  inkSecondaryHex: string;
  inkMutedHex: string;
  onAccentHex: string;
  tooltipBg: string;
  tooltipBorder: string;
  tooltipShadow: string;
  readoutBg: string;
  readoutBorder: string;
  overlayVariants: Record<HighlightVariant, OverlayVariantPalette>;
}

export const THEME_PRESETS: Record<ThemeId, ThemePreset> = {
  obsidian: {
    id: 'obsidian',
    name: 'Stealth Obsidian',
    shortName: 'Obsidian',
    subtitle: '#0B0D11 · Ice Cyan',
    mode: 'dark',
    swatches: ['#0B0D11', '#141821', '#38BDF8'],
    accentHex: '#38BDF8',
    accentTextHex: '#38BDF8',
    secondaryAccentHex: '#38BDF8',
    surfaceHex: '#0B0D11',
    borderHex: '#272E40',
    inkPrimaryHex: '#F1F5F9',
    inkSecondaryHex: '#B8C2D4',
    inkMutedHex: '#647188',
    onAccentHex: '#0B0D11',
    tooltipBg: 'rgba(11, 13, 17, 0.965)',
    tooltipBorder: '#2A3246',
    tooltipShadow: '0 18px 40px -12px rgba(0, 0, 0, 0.9)',
    readoutBg: 'rgba(11, 13, 17, 0.95)',
    readoutBorder: '#272E40',
    overlayVariants: {
      active: {
        stroke: '#38BDF8',
        secondaryStroke: '#7DD3FC',
        fill: 'rgba(56, 189, 248, 0.08)',
        badgeText: '#38BDF8',
        badgeBg: 'rgba(56, 189, 248, 0.14)',
        tag: 'AUTO-ACT',
        pulse: true,
      },
      guide: {
        stroke: '#38BDF8',
        secondaryStroke: '#7DD3FC',
        fill: 'rgba(56, 189, 248, 0.065)',
        badgeText: '#38BDF8',
        badgeBg: 'rgba(56, 189, 248, 0.14)',
        tag: 'CO-PILOT AR',
        pulse: true,
      },
      safety: {
        stroke: '#F59E0B',
        secondaryStroke: '#FBBF24',
        fill: 'rgba(245, 158, 11, 0.10)',
        badgeText: '#F59E0B',
        badgeBg: 'rgba(245, 158, 11, 0.16)',
        tag: 'SAFETY PAUSE',
        pulse: true,
      },
      verified: {
        stroke: '#10B981',
        secondaryStroke: '#34D399',
        fill: 'rgba(16, 185, 129, 0.085)',
        badgeText: '#10B981',
        badgeBg: 'rgba(16, 185, 129, 0.14)',
        tag: 'VERIFIED',
        pulse: false,
      },
      error: {
        stroke: '#EF4444',
        secondaryStroke: '#F87171',
        fill: 'rgba(239, 68, 68, 0.10)',
        badgeText: '#EF4444',
        badgeBg: 'rgba(239, 68, 68, 0.16)',
        tag: 'HALTED',
        pulse: false,
      },
    },
  },
  carbon: {
    id: 'carbon',
    name: 'Carbon Motorsport',
    shortName: 'Carbon',
    subtitle: '#0E1014 · Blue + Crimson',
    mode: 'dark',
    swatches: ['#0E1014', '#2563EB', '#E11D48'],
    accentHex: '#2563EB',
    accentTextHex: '#60A5FA',
    secondaryAccentHex: '#E11D48',
    surfaceHex: '#0E1014',
    borderHex: '#2C3340',
    inkPrimaryHex: '#F3F4F6',
    inkSecondaryHex: '#B6BDCB',
    inkMutedHex: '#6F788A',
    onAccentHex: '#F8FAFC',
    tooltipBg: 'rgba(14, 16, 20, 0.97)',
    tooltipBorder: '#323A4A',
    tooltipShadow: '0 20px 44px -12px rgba(0, 0, 0, 0.92)',
    readoutBg: 'rgba(14, 16, 20, 0.96)',
    readoutBorder: '#2C3340',
    overlayVariants: {
      active: {
        stroke: '#2563EB',
        secondaryStroke: '#E11D48',
        fill: 'rgba(37, 99, 235, 0.10)',
        badgeText: '#60A5FA',
        badgeBg: 'rgba(37, 99, 235, 0.18)',
        tag: 'AUTO-ACT',
        pulse: true,
      },
      guide: {
        stroke: '#2563EB',
        secondaryStroke: '#E11D48',
        fill: 'rgba(37, 99, 235, 0.08)',
        badgeText: '#60A5FA',
        badgeBg: 'rgba(37, 99, 235, 0.18)',
        tag: 'CO-PILOT AR',
        pulse: true,
      },
      safety: {
        stroke: '#F59E0B',
        secondaryStroke: '#E11D48',
        fill: 'rgba(245, 158, 11, 0.11)',
        badgeText: '#F59E0B',
        badgeBg: 'rgba(245, 158, 11, 0.16)',
        tag: 'SAFETY PAUSE',
        pulse: true,
      },
      verified: {
        stroke: '#10B981',
        secondaryStroke: '#34D399',
        fill: 'rgba(16, 185, 129, 0.09)',
        badgeText: '#10B981',
        badgeBg: 'rgba(16, 185, 129, 0.15)',
        tag: 'VERIFIED',
        pulse: false,
      },
      error: {
        stroke: '#E11D48',
        secondaryStroke: '#FB7185',
        fill: 'rgba(225, 29, 72, 0.12)',
        badgeText: '#FB7185',
        badgeBg: 'rgba(225, 29, 72, 0.18)',
        tag: 'HALTED',
        pulse: false,
      },
    },
  },
  alabaster: {
    id: 'alabaster',
    name: 'Alabaster Daylight',
    shortName: 'Alabaster',
    subtitle: '#F6F7F9 · Crisp Light',
    mode: 'light',
    swatches: ['#F6F7F9', '#0F172A', '#0284C7'],
    accentHex: '#0284C7',
    accentTextHex: '#0369A1',
    secondaryAccentHex: '#0F172A',
    surfaceHex: '#F6F7F9',
    borderHex: '#C9D1DD',
    inkPrimaryHex: '#0F172A',
    inkSecondaryHex: '#334155',
    inkMutedHex: '#64748B',
    onAccentHex: '#FFFFFF',
    tooltipBg: 'rgba(246, 247, 249, 0.975)',
    tooltipBorder: '#B9C3D3',
    tooltipShadow: '0 16px 36px -10px rgba(15, 23, 42, 0.22), 0 0 0 0.5px rgba(15, 23, 42, 0.08)',
    readoutBg: 'rgba(255, 255, 255, 0.96)',
    readoutBorder: '#C0C9D7',
    overlayVariants: {
      active: {
        stroke: '#0284C7',
        secondaryStroke: '#0F172A',
        fill: 'rgba(2, 132, 199, 0.09)',
        badgeText: '#0369A1',
        badgeBg: 'rgba(2, 132, 199, 0.12)',
        tag: 'AUTO-ACT',
        pulse: true,
      },
      guide: {
        stroke: '#0284C7',
        secondaryStroke: '#0F172A',
        fill: 'rgba(2, 132, 199, 0.08)',
        badgeText: '#0369A1',
        badgeBg: 'rgba(2, 132, 199, 0.12)',
        tag: 'CO-PILOT AR',
        pulse: true,
      },
      safety: {
        stroke: '#B45309',
        secondaryStroke: '#D97706',
        fill: 'rgba(217, 119, 6, 0.11)',
        badgeText: '#92400E',
        badgeBg: 'rgba(217, 119, 6, 0.14)',
        tag: 'SAFETY PAUSE',
        pulse: true,
      },
      verified: {
        stroke: '#059669',
        secondaryStroke: '#047857',
        fill: 'rgba(5, 150, 105, 0.09)',
        badgeText: '#047857',
        badgeBg: 'rgba(5, 150, 105, 0.12)',
        tag: 'VERIFIED',
        pulse: false,
      },
      error: {
        stroke: '#DC2626',
        secondaryStroke: '#991B1B',
        fill: 'rgba(220, 38, 38, 0.10)',
        badgeText: '#B91C1C',
        badgeBg: 'rgba(220, 38, 38, 0.12)',
        tag: 'HALTED',
        pulse: false,
      },
    },
  },
};

export const THEME_LIST: ThemePreset[] = [
  THEME_PRESETS.obsidian,
  THEME_PRESETS.carbon,
  THEME_PRESETS.alabaster,
];

export function isThemeId(value: unknown): value is ThemeId {
  return value === 'obsidian' || value === 'carbon' || value === 'alabaster';
}

export function loadSavedTheme(): ThemeId {
  try {
    const raw = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (isThemeId(raw)) return raw;
  } catch {
    // Ignore restricted storage environments
  }
  return DEFAULT_THEME;
}

export function saveTheme(theme: ThemeId): void {
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch {
    // Ignore storage quota issues
  }
}

export function applyThemeToDocument(theme: ThemeId): void {
  const root = document.documentElement;
  root.setAttribute('data-theme', theme);
  if (theme === 'alabaster') {
    root.classList.remove('dark');
  } else {
    root.classList.add('dark');
  }
}
