import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./index.html', './overlay.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        obsidian: {
          950: '#0B0D11',
          925: '#0F131A',
          900: '#141821',
          850: '#1A202C',
          800: '#202736',
          700: '#272E40',
          600: '#353F57',
        },
        ink: {
          primary: '#F1F5F9',
          secondary: '#9CA8BC',
          muted: '#647188',
        },
        cyanice: {
          DEFAULT: '#38BDF8',
          bright: '#7DD3FC',
          soft: 'rgba(56, 189, 248, 0.11)',
          line: 'rgba(56, 189, 248, 0.48)',
        },
        amberwarn: {
          DEFAULT: '#F59E0B',
          soft: 'rgba(245, 158, 11, 0.12)',
          line: 'rgba(245, 158, 11, 0.52)',
        },
        crimsonstop: {
          DEFAULT: '#EF4444',
          soft: 'rgba(239, 68, 68, 0.13)',
          line: 'rgba(239, 68, 68, 0.58)',
        },
        verified: {
          DEFAULT: '#10B981',
          soft: 'rgba(16, 185, 129, 0.12)',
          line: 'rgba(16, 185, 129, 0.42)',
        },
      },
      fontFamily: {
        sans: [
          'Inter Variable',
          'Inter',
          'Segoe UI Variable Display',
          'Segoe UI',
          'system-ui',
          '-apple-system',
          'sans-serif',
        ],
        mono: [
          'JetBrains Mono Variable',
          'JetBrains Mono',
          'Cascadia Mono',
          'Consolas',
          'ui-monospace',
          'SFMono-Regular',
          'monospace',
        ],
      },
      boxShadow: {
        instrument:
          'inset 0 1px 0 rgba(255, 255, 255, 0.065), 0 0 0 1px #272E40, 0 24px 60px -14px rgba(0, 0, 0, 0.88)',
        pill:
          'inset 0 1px 0 rgba(255, 255, 255, 0.07), 0 0 0 1px #272E40, 0 16px 40px -10px rgba(0, 0, 0, 0.9)',
        safety:
          'inset 0 1px 0 rgba(245, 158, 11, 0.22), 0 0 0 1px rgba(245, 158, 11, 0.55), 0 24px 56px -12px rgba(0, 0, 0, 0.92)',
      },
      keyframes: {
        'panel-in': {
          '0%': { opacity: '0', transform: 'translateY(-6px) scale(0.985)' },
          '100%': { opacity: '1', transform: 'translateY(0) scale(1)' },
        },
        'pill-morph': {
          '0%': { opacity: '0', transform: 'translateY(-10px) scaleX(1.04) scaleY(0.94)' },
          '100%': { opacity: '1', transform: 'translateY(0) scaleX(1) scaleY(1)' },
        },
        'card-reveal': {
          '0%': { opacity: '0', transform: 'translateY(-8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'bracket-lock': {
          '0%': { opacity: '0', transform: 'scale(1.055)' },
          '60%': { opacity: '1', transform: 'scale(0.994)' },
          '100%': { opacity: '1', transform: 'scale(1)' },
        },
        'bracket-pulse': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.52' },
        },
        'pulse-subtle': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.38' },
        },
        'scan-line': {
          '0%': { transform: 'translateX(-110%)' },
          '100%': { transform: 'translateX(360%)' },
        },
      },
      animation: {
        'panel-in': 'panel-in 190ms cubic-bezier(0.16, 1, 0.3, 1) forwards',
        'pill-morph': 'pill-morph 220ms cubic-bezier(0.16, 1, 0.3, 1) forwards',
        'card-reveal': 'card-reveal 200ms cubic-bezier(0.16, 1, 0.3, 1) forwards',
        'bracket-lock': 'bracket-lock 230ms cubic-bezier(0.16, 1, 0.3, 1) forwards',
        'bracket-pulse': 'bracket-pulse 2.1s ease-in-out infinite',
        'pulse-subtle': 'pulse-subtle 1.5s ease-in-out infinite',
        'scan-line': 'scan-line 1.65s cubic-bezier(0.4, 0, 0.2, 1) infinite',
      },
    },
  },
  plugins: [],
};

export default config;
