# Anki TiPunchLabs UI

[🇬🇧 English](README.md) | [🇫🇷 Français](README.fr.md) | 🇪🇸 Español

Un rediseño de TiPunchLabs y un panel ligero para Anki Desktop. Es un complemento que solo usa los hooks de Anki: no
es un fork de Anki, no toca las plantillas de tus tarjetas y no escribe nada en tu colección salvo las acciones
propias de Anki que tú mismo inicias.

![Pantalla de mazos, tema claro](docs/images/deck-screen-light.png)

## Capturas de pantalla

| | Claro | Oscuro |
|---|---|---|
| Pantalla de mazos | ![Pantalla de mazos, claro](docs/images/deck-screen-light.png) | ![Pantalla de mazos, oscuro](docs/images/deck-screen-dark.png) |
| Vista general del mazo | ![Vista general, claro](docs/images/overview-light.png) | ![Vista general, oscuro](docs/images/overview-dark.png) |
| Repaso (respuesta) | ![Repaso, claro](docs/images/reviewer-light.png) | ![Repaso, oscuro](docs/images/reviewer-dark.png) |

Las capturas se hicieron con una colección de prueba sintética, no con datos de estudio reales.

## Funciones

- **Tema**: colores, tipografías (Space Grotesk, JetBrains Mono) y espaciado de TiPunchLabs en la barra de
  herramientas, la vista general del mazo y las barras inferiores, en modo claro y oscuro.
- **Panel en la pantalla de mazos**:
  - una cabecera y cuatro casillas de "hoy" (pendientes, nuevas, en aprendizaje, estudiadas);
  - una franja de 7 días (respuestas por día, retención real) y el tiempo estimado de la sesión;
  - la proporción de tarjetas maduras por mazo principal y un mapa de calor de 12 meses.

  Todas las cifras son las de Anki. Se calculan en segundo plano y en modo de solo lectura.
- **Pantalla de repaso**:
  - una barra inferior rediseñada: los botones de respuesta conservan los intervalos y atajos de Anki;
  - el mazo actual y los contadores pendientes en la barra de herramientas, y el progreso de la sesión;
  - una estrella que muestra si la nota está marcada (al pulsarla se ejecuta "Marcar nota" de Anki);
  - una ventana de ayuda con los atajos (`?`).
- **Extras opcionales** (desactivados por defecto): las etiquetas de la nota como chips, y un estilo de bloque
  monoespaciado para los `<pre>`/`<code>` que ya tengan tus tarjetas.
- Interfaz en inglés y francés, según el idioma de Anki.

Nunca se modifican las plantillas ni los campos de las tarjetas.

## Compatibilidad

- Versión mínima de Anki: **26.09** (`min_point_version` 260900 en `addon/manifest.json`).
- Probado en Anki **26.09.5** (Linux).
- El complemento comprueba por sí mismo qué permite la versión de Anki:
  - antes de la 26.09, no cambia nada;
  - de la 26.09 a la 26.11.x, todas las funciones están activas;
  - en versiones posteriores, solo queda activo el tema hasta que se pruebe una versión más reciente del
    complemento.
- Una función también se queda desactivada si le falta algún hook que necesita.
- Si activas el nuevo repasador experimental de Anki (Svelte), la pantalla de repaso queda nativa.

## Instalación

- **Desde AnkiWeb** (cuando esté publicado): Herramientas > Complementos > Obtener complementos, y pega el código
  `<ANKIWEB_CODE>`.
- **Desde un archivo**:
  1. Descarga `anki_tipunchlabs_ui-<versión>.ankiaddon` de las
     [versiones publicadas en GitHub](https://github.com/TiPunchLabs/anki-tipunchlabs-ui/releases), o genéralo tú
     mismo (ver más abajo).
  2. Abre Herramientas > Complementos > Instalar desde archivo.
  3. Reinicia Anki.

## Configuración

En Herramientas > Complementos, selecciona Anki TiPunchLabs UI y pulsa Configuración. Cada clave está explicada
en [`addon/config.md`](addon/config.md), en inglés (en francés: [`addon/config.fr.md`](addon/config.fr.md)). La
pantalla se actualiza al guardar.

Herramientas > "Anki TiPunchLabs UI: about" muestra la versión del complemento, la de Anki y las funciones activas.
El menú aparece en inglés, porque la interfaz no está traducida al español.

## Desactivar funciones

- Cada zona tiene su propio interruptor en la configuración: `features.theme`, `features.deck_screen` y
  `features.reviewer`. Ponlo en `false` y esa pantalla vuelve a ser la nativa.
- Los extras más pequeños tienen cada uno su clave `true`/`false`: mapa de calor, progreso, cabecera de repaso,
  ayuda de atajos, estrella, etiquetas, bloques de código.
- Para desactivarlo todo, desactiva el complemento en Herramientas > Complementos y reinicia Anki.

## Conflictos conocidos

- **Modern Stats Dashboard** (AnkiWeb 1063901297) dibuja su propio panel. Nuestra pantalla de mazos se retira, pero
  el tema y la pantalla de repaso siguen activos.
- **Review Heatmap** (AnkiWeb 1771074083): solo se retira nuestro mapa de calor.
- Cuando se detecta un conflicto, aparece un aviso una sola vez.

## Compilar desde el código fuente

Requisitos: [uv](https://docs.astral.sh/uv/) y Python 3.13.

```bash
uv sync
uv run python scripts/build_ankiaddon.py          # genera dist/anki_tipunchlabs_ui-<version>.ankiaddon + .sha256
```

La compilación es reproducible. Solo se empaquetan los archivos de `addon/` que git tiene registrados en el commit
indicado (`--ref`, por defecto `HEAD`), así que no se cuelan cachés ni archivos locales.

## Pruebas

```bash
uv sync
PLAYWRIGHT_BROWSERS_PATH=scratch/ms-playwright uv run playwright install chromium   # una sola vez
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

- `tests/` contiene pruebas unitarias y pruebas de Playwright que aplican el CSS del complemento a páginas
  capturadas.
- `harness/` controla una instancia desechable de Anki en una pantalla Xvfb privada. Sirve para las comprobaciones
  visuales y solo funciona en Linux.

## Contribuir y seguridad

Consulta [CONTRIBUTING.md](CONTRIBUTING.md) y [SECURITY.md](SECURITY.md). Los cambios se recogen en
[CHANGELOG.md](CHANGELOG.md).

## Licencia

MIT, Copyright (c) 2026 TiPunchLabs (ver [`LICENSE`](LICENSE)).

### Excepciones de licencia

- `tests/fixtures/pages/`: páginas de prueba capturadas de Anki. Incluyen el CSS y el marcado propios de Anki, así
  que siguen bajo AGPL-3.0-or-later (Ankitects), como explica
  [`tests/fixtures/pages/NOTICE`](tests/fixtures/pages/NOTICE). Son solo datos de prueba y nunca se incluyen en el
  paquete del complemento.
- `addon/web/fonts/`: Space Grotesk y JetBrains Mono, bajo la SIL Open Font License 1.1 (los textos de licencia
  están junto a las tipografías).
