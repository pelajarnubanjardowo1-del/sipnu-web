/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: [
    "./templates/**/*.html",
    "./static/js/**/*.js",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
      colors: {
        ipnu: {
          bg: '#060d18',
          card: '#0f1a2b',
          input: '#091220',
          border: '#1e293b',
          emerald: '#10b981',
          bright: '#00c875',
          banner: '#047857',
        },
      },
    },
  },
  plugins: [],
};