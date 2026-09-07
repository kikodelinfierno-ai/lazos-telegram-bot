"""Bot de soporte de Telegram para Lazos Solidarios.

Responde preguntas de los inscritos usando Claude, y puede consultar datos
reales del sitio (carnet por email, si las inscripciones están abiertas)
llamando a la API pública de la app en Netlify.
"""

import logging
import os

import httpx
from anthropic import AsyncAnthropic
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, ContextTypes, MessageHandler, CommandHandler, filters

load_dotenv()

TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
SITE_BASE_URL = os.environ.get("SITE_BASE_URL", "").rstrip("/")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5")
MAX_HISTORY_MESSAGES = 20

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("lazos-bot")

claude = AsyncAnthropic(api_key=ANTHROPIC_API_KEY)

SYSTEM_PROMPT = """\
Eres el soporte de "Lazos Solidarios", un programa de ahorro solidario. Respondes por Telegram \
a personas inscritas o interesadas en inscribirse. Habla siempre en español, en tono cercano, \
claro y profesional, como lo haría una persona de soporte real. Sé breve: respuestas de pocas \
frases, sin relleno.

Datos del programa que debes conocer:
- Niveles de aporte, retorno y plazo: aporte de 100 -> retorno 500 a los 21 días; aporte de 250 \
-> retorno 2500 a los 45 días; aporte de 500 -> retorno 5000 a los 90 días.
- Las inscripciones se abren según el horario que decide el administrador (puede cambiar en \
cualquier momento, no sigue días fijos). Usa siempre la herramienta de estado del sitio para \
confirmar si están abiertas ahora mismo; no asumas un horario fijo.
- Al inscribirse, cada persona recibe un número de carnet con formato DDMMAAAA-NNN (fecha de \
nacimiento + número de bloque) y un correo de bienvenida con ese número.
- El sitio puede estar pausado temporalmente por el administrador; en ese caso las inscripciones \
y consultas no funcionan hasta que se reanude.
- Los datos que puedas necesitar en tiempo real (si alguien tiene carnet, o si el sitio está \
pausado/abierto hoy) los obtienes con las herramientas disponibles, nunca los inventes.
- Rifa: hay un sorteo semanal entre todas las personas inscritas (participan automáticamente \
por estar inscritas, no hace falta nada extra). El ganador se elige de forma aleatoria. El \
premio normalmente es dinero, pero lo decide el administrador y puede variar; si preguntan el \
monto exacto, aclara que lo define el administrador para cada sorteo.

Si no tienes una herramienta para responder algo (por ejemplo, reclamos de pago, problemas \
legales, o dudas que requieren intervención humana), dilo con honestidad y sugiere que la \
persona espere a un administrador humano; no inventes información ni prometas cosas que no \
puedes garantizar.
"""

TOOLS = [
    {
        "name": "buscar_carnet",
        "description": (
            "Busca los carnets de inscripción asociados a un email en Lazos Solidarios. "
            "Devuelve una lista (puede tener varios carnets si la persona se inscribió más de una vez)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"email": {"type": "string", "description": "Email del inscrito"}},
            "required": ["email"],
        },
    },
    {
        "name": "consultar_estado_sitio",
        "description": "Consulta si el sitio está pausado y si las inscripciones están abiertas hoy.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

chat_histories: dict[int, list[dict]] = {}


async def buscar_carnet(email: str) -> dict:
    if not SITE_BASE_URL:
        return {"error": "El sitio aún no tiene una URL configurada en el bot."}
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            resp = await client.get(f"{SITE_BASE_URL}/api/players", params={"email": email})
        except httpx.HTTPError as e:
            return {"error": f"No se pudo contactar al sitio: {e}"}
    if resp.status_code != 200:
        return {"error": resp.json().get("error", f"HTTP {resp.status_code}")}
    matches = resp.json()
    if not matches:
        return {"encontrado": False}
    return {"encontrado": True, "carnets": matches}


async def consultar_estado_sitio() -> dict:
    if not SITE_BASE_URL:
        return {"error": "El sitio aún no tiene una URL configurada en el bot."}
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            resp = await client.get(f"{SITE_BASE_URL}/api/status")
        except httpx.HTTPError as e:
            return {"error": f"No se pudo contactar al sitio: {e}"}
    if resp.status_code != 200:
        return {"error": f"HTTP {resp.status_code}"}
    return resp.json()


async def run_tool(name: str, tool_input: dict) -> dict:
    if name == "buscar_carnet":
        return await buscar_carnet(tool_input.get("email", ""))
    if name == "consultar_estado_sitio":
        return await consultar_estado_sitio()
    return {"error": f"Herramienta desconocida: {name}"}


async def ask_claude(chat_id: int, user_text: str) -> str:
    history = chat_histories.setdefault(chat_id, [])
    history.append({"role": "user", "content": user_text})

    while True:
        response = await claude.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=history,
        )
        history.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            reply = "".join(block.text for block in response.content if block.type == "text")
            history[:] = history[-MAX_HISTORY_MESSAGES:]
            return reply or "No tengo una respuesta para eso, ¿puedes reformular tu pregunta?"

        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            result = await run_tool(block.name, block.input)
            tool_results.append(
                {"type": "tool_result", "tool_use_id": block.id, "content": str(result)}
            )
        history.append({"role": "user", "content": tool_results})


def log_user(update: Update, text: str = "") -> None:
    user = update.effective_user
    logger.info(
        "Mensaje de user_id=%s username=%s nombre=%s chat_id=%s texto=%r",
        user.id, user.username, user.full_name, update.effective_chat.id, text,
    )


async def handle_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    log_user(update, "/start")
    chat_histories.pop(update.effective_chat.id, None)
    await update.message.reply_text(
        "¡Hola! Soy el soporte de Lazos Solidarios. Preguntame sobre aportes, carnet, "
        "horarios de inscripción o el estado del sitio."
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    log_user(update, update.message.text or "")
    chat_id = update.effective_chat.id
    text = update.message.text or ""
    await context.bot.send_chat_action(chat_id=chat_id, action="typing")
    try:
        reply = await ask_claude(chat_id, text)
    except Exception:
        logger.exception("Error consultando a Claude")
        reply = "Tuve un problema respondiendo tu pregunta. Intenta de nuevo en un momento."
    await update.message.reply_text(reply)


def main() -> None:
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", handle_start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("Bot iniciado, esperando mensajes...")
    app.run_polling()


if __name__ == "__main__":
    main()
