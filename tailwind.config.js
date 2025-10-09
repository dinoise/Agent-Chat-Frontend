/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/templates/**/*.html",
    "./app/static/js/**/*.js",
  ],
  darkMode: 'class', // Habilita dark mode con clase
  theme: {
    extend: {
      colors: {
        // Colores primarios de MaxiKash
        primary: {
          DEFAULT: '#0246b8', // azul principal
          dark: '#023894',    // azul más oscuro
          light: '#7ea0ad',   // gris azulado
        },
        // Colores para dark mode
        accent: {
          DEFAULT: '#d6db66', // amarillo verdoso
          dark: '#b0b94f',    // tono más oscuro
          light: '#e4e88f',   // tono más claro
        },
      },
      fontFamily: {
        sans: ['Inter', 'sans-serif'],
      },
      borderRadius: {
        'message': '12px',
      },
      boxShadow: {
        'soft': '0 4px 12px rgba(0, 0, 0, 0.05)',
        'soft-dark': '0 4px 12px rgba(0, 0, 0, 0.4)',
      },
      animation: {
        'typing': 'typing 1.4s infinite ease-in-out',
      },
      keyframes: {
        typing: {
          '0%, 60%, 100%': {
            transform: 'translateY(0)',
            opacity: '0.6',
          },
          '30%': {
            transform: 'translateY(-4px)',
            opacity: '1',
          },
        },
      },
    },
  },
  plugins: [],
}
