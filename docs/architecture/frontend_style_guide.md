# Guía de estilo y estados del Frontend

Este documento completa [frontend_design.md](frontend_design.md) con los colores, la tipografía y los estados básicos de la interfaz para mantener consistencia al programar los componentes en Tailwind CSS.

## 1. Paleta de colores

Se usará un tema claro y neutro pensado para leer titulares y datos con comodidad, reservando el color fuerte solo para las etiquetas de sentimiento:

- **Área de trabajo y paneles:** blanco (`bg-white`) con borde fino (`border-zinc-200`).
- **Barra lateral y bloques secundarios:** gris muy claro (`bg-zinc-50`).
- **Texto principal y secundario:** `text-zinc-900` para títulos/valores y `text-zinc-500` para fechas o subtítulos.
- **Acento principal / botones primarios:** grafito (`zinc-900` y `zinc-800` al pasar el ratón), con estado activo de navegación en `bg-zinc-200/75`.
- **Colores de sentimiento:**
  - `positivo`: verde (`bg-emerald-50`, `text-emerald-700`, `border-emerald-200`).
  - `negativo`: rojo (`bg-rose-50`, `text-rose-700`, `border-rose-200`).
  - `neutral`: gris suave (`bg-zinc-100`, `text-zinc-700`, `border-zinc-200`).

## 2. Tipografía y números

- Fuente principal sans-serif del sistema (`Inter` o la fuente por defecto de Tailwind) para textos y menús.
- En puntuaciones (`score`), porcentajes de confianza y fechas de las tablas se usará `tabular-nums` para que las columnas numéricas queden alineadas.

## 3. Estados de la interfaz

Cada pantalla que dependa de la API contemplará cuatro estados claros:

1. **Cargando:** esqueletos grises (`animate-pulse`) en tarjetas y filas mientras responde el servidor, y spinner en los botones de acción (`Lanzar scraper`, `Enviar consulta RAG`).
2. **Sin datos:** mensaje sencillo indicando qué falta (por ejemplo, *"No hay noticias para este ticker. Pulsa en Actualizar noticias para ejecutar el scraper"*).
3. **Error de conexión o LLM (`503` / `502`):** aviso visible en rojo suave explicando qué ha fallado:
   - `503`: *"LM Studio no está disponible en localhost:1234. Comprueba que el servidor local está encendido."*
   - `502`: *"El modelo devolvió una respuesta con formato no válido. Puedes reintentarlo."*
4. **Correcto:** datos renderizados con enlace directo al artículo original y botón para re-analizar si hace falta.
