module.exports = {
  content: ['./index.html', './js/**/*.js'],
  theme: {
    extend: {
      fontFamily: {
        display: ['"Space Grotesk"', 'sans-serif'],
        sans: ['"Plus Jakarta Sans"', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      colors: {
        slateLab: {
          950: '#0F1115',
          900: '#161920',
          850: '#1A1E26',
          800: '#20252F',
          700: '#2A303D',
          600: '#3B4354',
        },
        alabaster: '#F7F6F2',
      }
    }
  }
};
