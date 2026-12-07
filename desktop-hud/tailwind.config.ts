import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./index.html', './overlay.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        obsidian: {
          950: '#0B0D11',
          900: '#141821',
          850: '#1A1F2B',
          800: '#1F2634',
          700: '#252B3B',
          600: '#333C52',
        },
        ink: {
          primary: '#EDF1F7',
          secondary: '#9AA5B8',
          muted: '#5E6A80',
        },
        cyanice: {
          DEFAULT: '#38BDF8',
          soft: 'rgba(56, 189, 248, 0.12)',
          line: 'rgba(56, 189, 248, 0.45)',
        },
        amberwarn: {
          DEFAULT: '#F59E0B',
          soft: 'rgba(245, 158, 11, 0.12)',
          line: 'rgba(245, 158, 11, 0.5)',
        },
        crimsonstop: {
          DEFAULT: '#EF4444',
          soft: 'rgba(239, 68, 68, 0.13)',
          line: 'rgba(239, 68, 68, 0.55)',
        },
        verified: {
          DEFAULT: '#10B981',
          soft: 'rgba(16, 185, 129, 0.12)',
        },
      },
      fontFamily: {
        sans: [
          'Inter',
          'Segoe UI Variable Display',
          'Segoe UI',
          'system-ui',
          '-apple-system',
          'sans-serif',
        ],
        mono: [
          'JetBrains Mono',
          'Cascadia Mono',
          'Consolas',
          'ui-monospace',
          'SFMono-Regular',
          'monospace',
        ],
      },
      boxShadow: {
        instrument: '0 24px 64px -16px rgba(0, 0, 0, 0.82), 0 0 0 1px #252B3B',
        pill: '0 14px 36px -10px rgba(0, 0, 0, 0.85), 0 0 0 1px #252B3B',
        safety: '0 22px 54px -12px rgba(0, 0, 0, 0.88), 0 0 0 1px rgba(245, 158, 11, 0.48)',
      },
      keyframes: {
        'panel-in': {
          '0%': { opacity: '0', transform: 'translateY(-6px) scale(0.99)' },
          '100%': { opacity: '1', transform: 'translateY(0) scale(1)' },
        },
        'bracket-lock': {
          '0%': { opacity: '0', transform: 'scale(1.06)' },
          '100%': { opacity: '1', transform: 'scale(1)' },
        },
        'pulse-subtle': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.42' },
        },
        'scan-line': {
          '0%': { transform: 'translateX(-100%)' },
          '100%': { transform: 'translateX(350%)' },
        },
      },
      animation: {
        'panel-in': 'panel-in 170ms cubic-bezier(0.16, 1, 0.3, 1) forwards',
        'bracket-lock': 'bracket-lock 190ms cubic-bezier(0.16, 1, 0.3, 1) forwards',
        'pulse-subtle': 'pulse-subtle 1.6s ease-in-out infinite',
        'scan-line': 'scan-line 1.8s cubic-bezier(0.4, 0, 0.2, 1) infinite',
      },
    },
  },
  plugins: [],
};

export default config;
