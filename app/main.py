
import os
import json
import hmac
import logging
import httpx

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("numberx")

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TG_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
VNUMBR_KEY = os.getenv("VNUMBR_API_KEY", "")

BASE = "https://vnumbr.com"
TG = f"https://api.telegram.org/bot{BOT_TOKEN}"

app = FastAPI(title="NUMBERX")


FLAGS = {
    "BR": "🇧🇷", "US": "🇺🇸", "CA": "🇨🇦",
    "IL": "🇮🇱", "DE": "🇩🇪", "FR": "🇫🇷",
    "GB": "🇬🇧", "AU": "🇦🇺", "AR": "🇦🇷",
    "ES": "🇪🇸", "IT": "🇮🇹", "PT": "🇵🇹",
    "NL": "🇳🇱", "IN": "🇮🇳", "JP": "🇯🇵",
    "MX": "🇲🇽", "TR": "🇹🇷", "ZA": "🇿🇦",
}


async def tg(method, payload):
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(f"{TG}/{method}", json=payload)
        r.raise_for_status()
        result = r.json()

        if not result.get("ok"):
            raise RuntimeError("Erro Telegram")

        return result.get("result")


async def send(chat_id, text, keyboard=None):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML"
    }

    if keyboard:
        payload["reply_markup"] = {
            "inline_keyboard": keyboard
        }

    await tg("sendMessage", payload)


async def answer(callback_id):
    await tg(
        "answerCallbackQuery",
        {"callback_query_id": callback_id}
    )


def escape(value):
    value = str(value)
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


async def api_get(endpoint):
    if not VNUMBR_KEY:
        raise RuntimeError("API VNumbr não configurada")

    headers = {
        "Authorization": f"Bearer {VNUMBR_KEY}",
        "Accept": "application/json"
    }

    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(
            BASE + endpoint,
            headers=headers
        )

        r.raise_for_status()
        return r.json()


async def get_catalog():
    result = await api_get("/api/v1/catalog")

    if isinstance(result, list):
        return result

    return result.get("data", [])


def country_flag(code):
    return FLAGS.get(code.upper(), "🌐")


def format_price(plan):
    return (
        f'{plan.get("price", "?")} '
        f'{plan.get("currency", "USD")}'
    )


async def main_menu(chat_id):
    keyboard = [
        [
            {"text": "🌍 COMPRAR NÚMERO",
             "callback_data": "catalog:0"}
        ],
        [
            {"text": "💳 SALDO",
             "callback_data": "balance"}
        ],
        [
            {"text": "📦 MEUS PEDIDOS",
             "callback_data": "orders"},
            {"text": "❓ AJUDA",
             "callback_data": "help"}
        ]
    ]

    await send(
        chat_id,
        "<b>⚡ NUMBERX</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "🌐 <b>VIRTUAL NUMBERS MARKET</b>\n\n"
        "Bem-vindo à nossa plataforma.\n"
        "Escolha uma opção abaixo para continuar.",
        keyboard
    )


async def show_catalog(chat_id, page=0):
    try:
        data = await get_catalog()

        countries = {}

        for item in data:
            code = item.get("countryCode")
            name = item.get("countryName")

            if code and name:
                countries[code] = name

        items = sorted(
            countries.items(),
            key=lambda x: x[1].lower()
        )

        per_page = 10
        total_pages = max(
            1, (len(items) + per_page - 1) // per_page
        )

        page = max(0, min(page, total_pages - 1))

        current = items[
            page * per_page:(page + 1) * per_page
        ]

        keyboard = []

        for i in range(0, len(current), 2):
            row = []

            for code, name in current[i:i + 2]:
                row.append({
                    "text": f"{country_flag(code)} {name}",
                    "callback_data": f"country:{code}"
                })

            keyboard.append(row)

        navigation = []

        if page > 0:
            navigation.append({
                "text": "⬅ ANTERIOR",
                "callback_data": f"catalog:{page - 1}"
            })

        if page < total_pages - 1:
            navigation.append({
                "text": "PRÓXIMA ➡",
                "callback_data": f"catalog:{page + 1}"
            })

        if navigation:
            keyboard.append(navigation)

        keyboard.append([
            {
                "text": "🏠 MENU PRINCIPAL",
                "callback_data": "menu"
            }
        ])

        await send(
            chat_id,
            "<b>🔎 PAÍSES DISPONÍVEIS</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "🌍 Selecione o país desejado:\n\n"
            f"📄 Página {page + 1} de {total_pages}",
            keyboard
        )

    except Exception:
        log.exception("Catalog error")
        await send(
            chat_id,
            "❌ Não foi possível carregar os países."
        )


async def show_country(chat_id, code):
    try:
        data = await get_catalog()

        plans = [
            item for item in data
            if item.get("countryCode", "").upper() == code.upper()
        ]

        if not plans:
            await send(chat_id, "Nenhum plano encontrado.")
            return

        name = plans[0].get("countryName", code)

        keyboard = []

        for plan in plans:
            option = plan.get("subscriptionOption", "")
            days = plan.get("durationDays", "?")

            keyboard.append([{
                "text": (
                    f'📱 {option.upper()} · {days} dias · '
                    f'{format_price(plan)}'
                ),
                "callback_data": f"plan:{code}:{option}"
            }])

        keyboard.append([{
            "text": "⬅ VOLTAR AOS PAÍSES",
            "callback_data": "catalog:0"
        }])

        await send(
            chat_id,
            f"<b>{country_flag(code)} {escape(name)}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "📦 <b>PLANOS DISPONÍVEIS</b>\n\n"
            "Escolha a duração desejada:",
            keyboard
        )

    except Exception:
        log.exception("Country error")
        await send(chat_id, "Erro ao consultar os planos.")


async def show_plan(chat_id, code, option):
    try:
        data = await get_catalog()

        matches = [
            item for item in data
            if item.get("countryCode", "").upper() == code.upper()
            and item.get("subscriptionOption") == option
        ]

        if not matches:
            await send(chat_id, "Plano não encontrado.")
            return

        plan = matches[0]

        await send(
            chat_id,
            "<b>📋 DETALHES DO PLANO</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f'🌍 País: {escape(plan.get("countryName", ""))}\n'
            f'📅 Duração: {plan.get("durationDays")} dias\n'
            f'💰 Preço: {format_price(plan)}\n\n'
            "ℹ️ Consulta demonstrativa. "
            "A compra ainda não está habilitada.",
            [[{
                "text": "⬅ VOLTAR AOS PLANOS",
                "callback_data": f"country:{code}"
            }]]
        )

    except Exception:
        log.exception("Plan error")
        await send(chat_id, "Erro ao consultar o plano.")


async def show_balance(chat_id):
    try:
        data = await api_get("/api/v1/balance")

        await send(
            chat_id,
            "<b>💳 CARTEIRA DO FORNECEDOR</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"<pre>{escape(json.dumps(data, indent=2))}</pre>"
        )

    except Exception:
        log.exception("Balance error")
        await send(chat_id, "Não foi possível consultar o saldo.")


async def handle(update):
    message = update.get("message")

    if message:
        chat_id = message["chat"]["id"]
        text = (message.get("text") or "").strip()

        if text.startswith("/start"):
            await main_menu(chat_id)

        elif text.startswith("/catalogo"):
            await show_catalog(chat_id)

        elif text.startswith("/saldo"):
            await show_balance(chat_id)

        return

    callback = update.get("callback_query")

    if not callback:
        return

    chat_id = callback["message"]["chat"]["id"]
    action = callback.get("data", "")

    await answer(callback["id"])

    if action == "menu":
        await main_menu(chat_id)

    elif action == "balance":
        await show_balance(chat_id)

    elif action == "orders":
        await send(chat_id, "📦 Ainda não existem pedidos.")

    elif action == "help":
        await send(
            chat_id,
            "<b>NUMBERX AJUDA</b>\n\n"
            "Selecione Comprar Número para consultar "
            "países e planos disponíveis."
        )

    elif action.startswith("catalog:"):
        page = int(action.split(":")[1])
        await show_catalog(chat_id, page)

    elif action.startswith("country:"):
        code = action.split(":")[1]
        await show_country(chat_id, code)

    elif action.startswith("plan:"):
        _, code, option = action.split(":")
        await show_plan(chat_id, code, option)


@app.on_event("startup")
async def startup():
    if not BOT_TOKEN or not TG_SECRET:
        log.warning("Configure as variáveis do Telegram.")
        return

    url = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")

    if url:
        await tg("setWebhook", {
            "url": f"{url}/telegram/{TG_SECRET}",
            "secret_token": TG_SECRET,
            "allowed_updates": [
                "message",
                "callback_query"
            ]
        })


@app.get("/")
async def health():
    return {
        "service": "NUMBERX",
        "status": "online",
        "mode": "catalog test"
    }


@app.post("/telegram/{secret}")
async def webhook(secret: str, request: Request):
    if not TG_SECRET or not hmac.compare_digest(secret, TG_SECRET):
        raise HTTPException(status_code=404)

    update = await request.json()

    try:
        await handle(update)
    except Exception:
        log.exception("Update error")

    return JSONResponse({"ok": True})
