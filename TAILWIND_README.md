# Tailwind CSS - Guía de Desarrollo

Este proyecto ahora utiliza **Tailwind CSS** para todos los estilos.

## 🚀 Comandos Disponibles

### Desarrollo
```bash
npm run watch:css
```
Ejecuta Tailwind en modo watch - recompila automáticamente cuando detecta cambios en archivos HTML o JS.

### Producción
```bash
npm run build:css
```
Genera una versión optimizada y minificada del CSS para producción.

## 📁 Estructura de Archivos

```
app/static/css/
├── input.css     # Archivo fuente (editar este)
└── output.css    # Generado automáticamente (NO editar)
```

- **input.css**: Contiene las directivas de Tailwind y estilos personalizados
- **output.css**: Generado automáticamente por Tailwind (ignorado en git)

## 🎨 Colores Personalizados

El proyecto mantiene los colores de la marca MaxiKash:

### Modo Claro
- `primary`: #0246b8 (azul principal)
- `primary-dark`: #023894
- `primary-light`: #7ea0ad

### Modo Oscuro
- `accent`: #d6db66 (amarillo verdoso)
- `accent-dark`: #b0b94f
- `accent-light`: #e4e88f

### Uso en HTML
```html
<!-- Modo claro -->
<div class="bg-primary text-white">...</div>

<!-- Modo oscuro (automático con clase 'dark' en body) -->
<div class="bg-primary dark:bg-accent">...</div>
```

## 🌙 Dark Mode

El dark mode se maneja con la clase `dark` en el elemento `<body>`:

```javascript
// Activar dark mode
document.body.classList.add('dark');

// Desactivar dark mode
document.body.classList.remove('dark');
```

Todas las clases de dark mode usan el prefijo `dark:`:
```html
<div class="bg-white dark:bg-gray-950 text-gray-900 dark:text-gray-100">
  Contenido que se adapta al modo oscuro
</div>
```

## 📝 Añadir Estilos Personalizados

### Editar input.css
Para estilos globales o componentes reutilizables:

```css
@layer components {
  .mi-componente {
    @apply px-4 py-2 bg-primary rounded-lg;
  }
}
```

### Configurar Tailwind
Para añadir colores, fuentes, etc., editar `tailwind.config.js`:

```javascript
module.exports = {
  theme: {
    extend: {
      colors: {
        'nuevo-color': '#FF5733',
      },
    },
  },
}
```

## ⚡ Workflow de Desarrollo

1. **Iniciar el servidor Flask**
2. **En otra terminal, ejecutar:**
   ```bash
   npm run watch:css
   ```
3. **Editar archivos HTML/JS** - Tailwind recompilará automáticamente
4. **Recargar el navegador** para ver los cambios

## 🏗️ Build para Producción

Antes de hacer deploy:

```bash
npm run build:css
```

Esto genera un archivo CSS minificado con solo las clases que se usan en el proyecto.

## 📚 Recursos

- [Documentación de Tailwind CSS](https://tailwindcss.com/docs)
- [Tailwind Dark Mode](https://tailwindcss.com/docs/dark-mode)
- [Tailwind Cheat Sheet](https://nerdcave.com/tailwind-cheat-sheet)

## 🎯 Convenciones del Proyecto

- **NO editar** `app/static/css/output.css` directamente
- Usar clases de Tailwind en lugar de CSS personalizado cuando sea posible
- Para componentes complejos, usar `@layer components` en `input.css`
- Siempre incluir variantes de dark mode (`dark:`) para mantener consistencia
