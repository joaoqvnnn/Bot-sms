
import os
import json
import hmac
import logging
from typing import Any

import httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("numberx")

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TG_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
VNUMBR_KEY = os.getenv("VNUMBR_API_KEY", "").strip()

VNUMBR_BASE = "https://vnumbr.com"
TELEGRAM_API = f"https://api.telegram.org/bot{BOT_TOKEN}"

app = FastAPI(title="NUMBERX Test Bot")


def html_escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def compact_json(data: Any, limit: int = 3500) -> str:
    result = json.dumps(data, ensure_ascii=False, indent=2)

    if len(result) > limit:
        result = result[:limit] + "\n... Resultado abreviado"

    return result


async def telegram(method: str, payload: dict):
    async with httpx.AsyncClient(timeout=25) as client:
        response = await client.post(
            f"{TELEGRAM_API}/{method}",
            json=payload
        )

        response.raise_for_status()
        data = response.json()

        if not data.get("ok"):
            raise RuntimeError("Erro na API do Telegram")

        return data.get("result")


async def send_message(chat_id: int, message: str, keyboard=None):
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "HTML"
    }

    if keyboard:
        payload["reply_markup"] = {
            "inline_keyboard": keyboard
        }

    await telegram("sendMessage", payload)


async def answer_callback(callback_id: str, text: str = ""):
    await telegram(
        "answerCallbackQuery",
        {
            "callback_query_id": callback_id,
            "text": text
        }
    )


async def vnumbr_get(endpoint: str):
    if not VNUMBR_KEY:
        raise RuntimeError(
            "Chave VNumbr não configurada no Render."
        )

    headers = {
        "Authorization": f"Bearer {VNUMBR_KEY}",
        "Accept": "application/json"
    }

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(
            f"{VNUMBR_BASE}{endpoint}",
            headers=headers
        )

        if response.status_code == 401:
            raise RuntimeError("Chave VNumbr inválida.")

        if response.status_code == 403:
            raise RuntimeError("Acesso negado pela VNumbr.")

        response.raise_for_status()

        return response.json()


async def show_catalog(chat_id: int):
    try:
        data = await vnumbr_get("/api/v1/catalog")

        result = html_escape(compact_json(data))

        await send_message(
            chat_id,
            "<b>NUMBERX | Catálogo</b>\n\n"
            f"<pre>{result}</pre>"
        )

    except Exception:
        log.exception("Erro no catálogo")

        await send_message(
            chat_id,
            "Não foi possível consultar o catálogo. "
            "Confira a configuração da API no Render."
        )


async def show_balance(chat_id: int):
    try:
        data = await vnumbr_get("/api/v1/balance")

        result = html_escape(compact_json(data))

        await send_message(
            chat_id,
            "<b>NUMBERX | Saldo VNumbr</b>\n\n"
            f"<pre>{result}</pre>"
        )

    except Exception:
        log.exception("Erro no saldo")

        await send_message(
            chat_id,
            "Não foi possível consultar o saldo."
        )


async def handle_update(update: dict[str, Any]):

    message = update.get("message")

    if message:
        chat_id = message["chat"]["id"]
        text = (message.get("text") or "").lower().strip()

        if text.startswith("/start"):

            keyboard = [
                [
                    {
                        "text": "🌍 Consultar catálogo",
                        "callback_data": "catalog"
                    }
                ],
                [
                    {
                        "text": "💳 Consultar saldo",
                        "callback_data": "balance"
                    }
                ],
                [
                    {
                        "text": "🧪 Testar conexão",
                        "callback_data": "status"
                    }
                ],
                [
                    {
                        "text": "ℹ️ Ajuda",
                        "callback_data": "help"
                    }
                ]
            ]

            await send_message(
                chat_id,
                "<b>NUMBERX</b>\n\n"
                "Bem-vindo ao painel de números virtuais.\n\n"
                "Selecione uma opção abaixo.",
                keyboard
            )

        elif text.startswith("/catalogo"):
            await show_catalog(chat_id)

        elif text.startswith("/saldo"):
            await show_balance(chat_id)

        elif text.startswith("/status"):
            await send_message(
                chat_id,
                "NUMBERX está online.\n"
                "Telegram: configurado\n"
                "VNumbr: "
                + ("configurada" if VNUMBR_KEY else "não configurada")
            )

        elif text.startswith("/ajuda"):
            await send_message(
                chat_id,
                "<b>Comandos NUMBERX</b>\n\n"
                "/start - Menu principal\n"
                "/catalogo - Consultar catálogo\n"
                "/saldo - Consultar saldo\n"
                "/status - Verificar configuração\n"
                "/ajuda - Ajuda"
            )

        return

    callback = update.get("callback_query")

    if callback:
        chat_id = callback["message"]["chat"]["id"]
        data = callback.get("data", "")

        await answer_callback(callback["id"])

        if data == "catalog":
            await show_catalog(chat_id)

        elif data == "balance":
            await show_balance(chat_id)

        elif data == "status":
            await send_message(
                chat_id,
                "NUMBERX ONLINE\n\n"
                "Bot: funcionando\n"
                "Chave VNumbr: "
                + ("configurada" if VNUMBR_KEY else "ausente")
            )

        elif data == "help":
            await send_message(
                chat_id,
                "Use o catálogo para consultar os "
                "serviços disponíveis e o saldo "
                "para verificar sua carteira VNumbr."
            )


@app.on_event("startup")
async def startup():

    if not BOT_TOKEN or not TG_SECRET:
        log.warning("Variáveis do Telegram não configuradas.")
        return

    public_url = os.getenv(
        "RENDER_EXTERNAL_URL", ""
    ).rstrip("/")

    if public_url:

        await telegram(
            "setWebhook",
            {
                "url": f"{public_url}/telegram/{TG_SECRET}",
                "secret_token": TG_SECRET,
                "allowed_updates": [
                    "message",
                    "callback_query"
                ]
            }
        )

        log.info("Webhook do Telegram configurado.")


@app.get("/")
async def health():

    return {
        "service": "NUMBERX",
        "status": "online",
        "mode": "read-only test"
    }


@app.post("/telegram/{secret}")
async def telegram_webhook(secret: str, request: Request):

    if not hmac.compare_digest(secret, TG_SECRET):
        raise HTTPException(status_code=404)

    update = await request.json()

    try:
        await handle_update(update)

    except Exception:
        log.exception("Erro ao processar atualização")

    return JSONResponse({"ok": True})
