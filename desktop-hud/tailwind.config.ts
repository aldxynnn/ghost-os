import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./index.html', './overlay.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        obsidian: {
          950: 'rgb(var(--g-950) / <alpha-value>)',
          925: 'rgb(var(--g-925) / <alpha-value>)',
          900: 'rgb(var(--g-900) / <alpha-value>)',
          850: 'rgb(var(--g-850) / <alpha-value>)',
          800: 'rgb(var(--g-800) / <alpha-value>)',
          700: 'rgb(var(--g-700) / <alpha-value>)',
          600: 'rgb(var(--g-600) / <alpha-value>)',
        },
        ink: {
          primary: 'rgb(var(--g-ink-primary) / <alpha-value>)',
          secondary: 'rgb(var(--g-ink-secondary) / <alpha-value>)',
          muted: 'rgb(var(--g-ink-muted) / <alpha-value>)',
          onaccent: 'rgb(var(--g-on-accent) / <alpha-value>)',
        },
        cyanice: {
          DEFAULT: 'rgb(var(--g-accent) / <alpha-value>)',
          bright: 'rgb(var(--g-accent-bright) / <alpha-value>)',
          text: 'rgb(var(--g-accent-text) / <alpha-value>)',
          soft: 'var(--g-accent-soft)',
          line: 'var(--g-accent-line)',
        },
        secondaryaccent: {
          DEFAULT: 'rgb(var(--g-accent-secondary) / <alpha-value>)',
        },
        amberwarn: {
          DEFAULT: 'rgb(var(--g-amber) / <alpha-value>)',
          solid: 'rgb(var(--g-amber-solid) / <alpha-value>)',
          soft: 'var(--g-amber-soft)',
          line: 'var(--g-amber-line)',
        },
        crimsonstop: {
          DEFAULT: 'rgb(var(--g-crimson) / <alpha-value>)',
          soft: 'var(--g-crimson-soft)',
          line: 'var(--g-crimson-line)',
        },
        verified: {
          DEFAULT: 'rgb(var(--g-verified) / <alpha-value>)',
          soft: 'var(--g-verified-soft)',
          line: 'var(--g-verified-line)',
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
        instrument: 'var(--g-shadow-shell)',
        pill: 'var(--g-shadow-pill)',
        safety: 'var(--g-shadow-safety)',
      },
      keyframes: {
        'panel-in': {
          '0%': { opacity: '0', transform: 'translateY(-6px) scale(0.985)' },
          '100%': { opacity: '1', transform: 'translateY(0) scale(1)' },
        },
        'pill-morph': {
          '0%': { opacity: '0', transform: 'translateY(-10px) scale(0.975)' },
          '100%': { opacity: '1', transform: 'translateY(0) scale(1)' },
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
        'ghost-ripple': {
          '0%': { opacity: '0.92', transform: 'translate(-50%, -50%) scale(0.35)' },
          '70%': { opacity: '0.32', transform: 'translate(-50%, -50%) scale(1.65)' },
          '100%': { opacity: '0', transform: 'translate(-50%, -50%) scale(2.15)' },
        },
        'vector-draw': {
          '0%': { strokeDashoffset: '420' },
          '100%': { strokeDashoffset: '0' },
        },
        'cursor-lock': {
          '0%': { opacity: '0', transform: 'translate(-12px, -12px) scale(1.18)' },
          '65%': { opacity: '1', transform: 'translate(1px, 1px) scale(0.95)' },
          '100%': { opacity: '1', transform: 'translate(0, 0) scale(1)' },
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
        'ghost-ripple': 'ghost-ripple 1.25s cubic-bezier(0.16, 1, 0.3, 1) infinite',
        'ghost-ripple-slow': 'ghost-ripple 1.25s cubic-bezier(0.16, 1, 0.3, 1) 420ms infinite',
        'vector-draw': 'vector-draw 380ms cubic-bezier(0.16, 1, 0.3, 1) forwards',
        'cursor-lock': 'cursor-lock 240ms cubic-bezier(0.16, 1, 0.3, 1) forwards',
      },
    },
  },
  plugins: [],
};

export default config;
