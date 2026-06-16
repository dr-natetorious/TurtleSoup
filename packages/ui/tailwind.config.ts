import type { Config } from 'tailwindcss'

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', '"Fira Code"', 'monospace'],
      },
      fontSize: {
        'xs':   ['10px', { lineHeight: '1.4' }],
        'sm':   ['11px', { lineHeight: '1.5' }],
        'base': ['13px', { lineHeight: '1.6' }],
        'md':   ['14px', { lineHeight: '1.5' }],
        'lg':   ['16px', { lineHeight: '1.4' }],
      },
      colors: {
        'bg-base':     'var(--bg-base)',
        'bg-surface':  'var(--bg-surface)',
        'bg-elevated': 'var(--bg-elevated)',
        'bg-overlay':  'var(--bg-overlay)',

        'border-subtle':  'var(--border-subtle)',
        'border-default': 'var(--border-default)',
        'border-focus':   'var(--border-focus)',

        'text-primary':   'var(--text-primary)',
        'text-secondary': 'var(--text-secondary)',
        'text-tertiary':  'var(--text-tertiary)',

        'accent-blue':   'var(--accent-blue)',
        'accent-teal':   'var(--accent-teal)',
        'accent-amber':  'var(--accent-amber)',
        'accent-coral':  'var(--accent-coral)',
        'accent-purple': 'var(--accent-purple)',
        'accent-gray':   'var(--accent-gray)',
      },
    },
  },
  plugins: [],
} satisfies Config
