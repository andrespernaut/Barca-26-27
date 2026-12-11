# FC Barcelona 2026/27 — App Móvil Automática (Fútbol + Baloncesto)

Aplicación web móvil (PWA) pensada para uso personal, con actualización automática diaria mediante **GitHub Actions** y alojamiento gratuito en **GitHub Pages**.

## Qué incluye
- **Página 1 (Fútbol):**
  1. Próximo partido (cambia automáticamente según la fecha y hora actuales).
  2. Calendario mensual limpio por competición (LaLiga, Champions, Copa, Supercopa + posibles eliminatorias a rayas) con ventana modal centrada.
  3. Clasificación con pestañas (LaLiga / Champions), scroll interno y el FC Barcelona resaltado.
  4. Próxima jornada con pestañas por competición.
- **Página 2 (Botón ⚽🏀 arriba a la derecha):**
  - Calendario combinado en **verde césped** (Fútbol), **naranja parqué** (Baloncesto) y **casilla partida mitad/mitad** cuando coinciden el mismo día, incluyendo posibles eliminatorias a rayas.

## Puesta en marcha rápida (10 minutos)
1. Crea un repositorio público en GitHub (por ejemplo `barca-26-27`).
2. Sube todos los archivos de esta carpeta (respetando `.github/workflows/update.yml`, `scripts/update_data.py`, `data/datos.json`, `icons/`, `manifest.json` e `index.html`).
3. Ve a **Settings → Pages**, selecciona **Deploy from a branch** → rama `main` → carpeta `/ (root)` y guarda.
4. Ve a **Actions → Actualizar datos Barça 2026/27 → Run workflow** para lanzar la primera descarga de la temporada 2026/27.
5. Abre tu enlace `https://<tu-usuario>.github.io/barca-26-27/` en Safari (iPhone) o Chrome (Android) y pulsa **Añadir a pantalla de inicio**.

## Extra opcional para Baloncesto ACB (calendario .ics)
El script ya descarga automáticamente Euroliga (API oficial de EuroLeague) y Liga Endesa (TheSportsDB). Si además quieres fusionar el calendario oficial `.ics` del club o de la ACB:
- Ve a **Settings → Secrets and variables → Actions → Variables → New repository variable**
- Crea la variable `BASKET_ICS_URL` con el enlace `.ics` oficial.
