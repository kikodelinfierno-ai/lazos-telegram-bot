# Bot de soporte — Lazos Solidarios

Bot de Telegram que responde preguntas de los inscritos usando Claude, y
consulta datos reales del sitio (carnet por email, estado de inscripciones)
llamando a la API pública de `lazos-solidarios-app` en Netlify.

## 1. Crear el bot en Telegram

1. Abre Telegram y busca **@BotFather**.
2. Envíale `/newbot`, sigue las instrucciones (nombre y @username del bot).
3. Te da un **token** tipo `123456789:AAxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`. Guárdalo.

## 2. Conseguir una API key de Anthropic

1. Entra a https://console.anthropic.com
2. Crea una API key en la sección de API Keys.

## 3. Configurar variables de entorno

Copia `.env.example` a `.env` y completa:

```bash
cp .env.example .env
```

- `TELEGRAM_BOT_TOKEN`: el token de BotFather.
- `ANTHROPIC_API_KEY`: tu API key de Anthropic.
- `SITE_BASE_URL`: la URL pública del sitio en Netlify (ej. `https://lazos-solidarios.netlify.app`).
  Sin esto, el bot conversa igual pero no puede consultar carnets ni estado real.

## 4. Instalar dependencias y correr localmente

Requiere Python 3.10+.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python bot.py
```

El bot usa *polling* (no necesita URL pública ni webhook), así que corriendo
`python bot.py` ya responde mensajes mientras el proceso esté vivo.

## 5. Dejarlo corriendo 24/7

Para que funcione todo el tiempo sin depender de tu PC, despliega este mismo
código en un servicio que mantenga procesos vivos, por ejemplo **Railway** o
**Render** (plan gratuito/bajo costo).

### Opción rápida en Render (con Blueprint)

Este repo incluye `render.yaml`, así que Render puede preconfigurar el
servicio solo:

1. En [Render](https://render.com) → **New** → **Blueprint** → conecta este
   repositorio de GitHub.
2. Render detecta `render.yaml` y crea un *worker* con el comando de arranque
   y las variables ya definidas.
3. Solo te pedirá rellenar manualmente los dos valores secretos:
   `TELEGRAM_BOT_TOKEN` y `ANTHROPIC_API_KEY` (no van en el archivo por
   seguridad).
4. Confirma y despliega.

### Manual (Railway o Render sin Blueprint)

1. Sube esta carpeta (`lazos-telegram-bot/`) a un repositorio Git.
2. En Railway/Render: "New Project" → conecta el repo.
3. Comando de arranque: `python bot.py`.
4. Configura las mismas variables de entorno (`TELEGRAM_BOT_TOKEN`,
   `ANTHROPIC_API_KEY`, `SITE_BASE_URL`) en el panel del servicio.

## Qué sabe responder

- Niveles de aporte y retorno (100→500, 250→2500, 500→5000).
- Horario de inscripciones (lunes a viernes, hora de España).
- Formato del número de carnet.
- Búsqueda de carnet por email (en vivo, vía `/api/players?email=...`).
- Si el sitio está pausado o las inscripciones abiertas hoy (vía `/api/status`).

Para todo lo demás (reclamos, pagos, casos especiales) el bot está instruido
para admitir que no puede resolverlo y sugerir esperar a un administrador
humano, en vez de inventar respuestas.
