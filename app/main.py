import json
import logging
import secrets
import html
import hmac

from fastapi import (
    FastAPI,
    Request,
    HTTPException
)

from .config import (
    TELEGRAM_WEBHOOK_SECRET,
    PUBLIC_URL
)

from .store import (
    init_db,
    save_user,
    save_purchase,
    purchases_for
)

from .vnumbr import (
    VNumbr,
    VNumbrError
)

from .telegram import (
    send,
    edit,
    answer_callback,
    call
)


logging.basicConfig(level=logging.INFO)

log = logging.getLogger("numberx")

app = FastAPI(
    title="NUMBERX"
)

provider = VNumbr()

pending = {}


HOME = """
🟦 <b>NUMBERX</b>

Sua central de números dedicados.

Escolha uma opção:
"""


def keyboard():

    return [

        [
            {
                "text": "🌍 Catálogo",
                "callback_data": "catalog"
            },
            {
                "text": "📞 Meus números",
                "callback_data": "numbers:0"
            }
        ],

        [
            {
                "text": "🧾 Meus pedidos",
                "callback_data": "orders"
            },
            {
                "text": "ℹ️ Ajuda",
                "callback_data": "help"
            }
        ]

    ]


def escape_html(value):

    return html.escape(
        str(value)
    )


def compact(value, max_len=3500):

    text = json.dumps(
        value,
        ensure_ascii=False,
        indent=2
    )

    return text[:max_len]


def find_value(obj, keys):

    if isinstance(obj, dict):

        for key, value in obj.items():

            if (
                key.lower() in keys
                and value is not None
                and not isinstance(value, (dict, list))
            ):

                return str(value)

        for value in obj.values():

            found = find_value(
                value,
                keys
            )

            if found:
                return found

    elif isinstance(obj, list):

        for item in obj:

            found = find_value(
                item,
                keys
            )

            if found:
                return found

    return None


@app.on_event("startup")
async def startup():

    init_db()

    if PUBLIC_URL:

        payload = {
            "url": (
                f"{PUBLIC_URL}/telegram/webhook"
            ),

            "allowed_updates": [
                "message",
                "callback_query"
            ]
        }

        if TELEGRAM_WEBHOOK_SECRET:

            payload["secret_token"] = (
                TELEGRAM_WEBHOOK_SECRET
            )

        await call(
            "setWebhook",
            payload
        )


@app.on_event("shutdown")
async def shutdown():

    await provider.close()


@app.get("/")
async def health():

    return {
        "ok": True,
        "service": "NUMBERX"
    }


@app.post("/telegram/webhook")
async def telegram_webhook(request: Request):

    if TELEGRAM_WEBHOOK_SECRET:

        supplied = request.headers.get(
            "X-Telegram-Bot-Api-Secret-Token",
            ""
        )

        if not hmac.compare_digest(
            supplied,
            TELEGRAM_WEBHOOK_SECRET
        ):

            raise HTTPException(
                status_code=403,
                detail="Webhook não autorizado"
            )

    update = await request.json()

    try:

        if "message" in update:

            await on_message(
                update["message"]
            )

        elif "callback_query" in update:

            await on_callback(
                update["callback_query"]
            )

    except Exception:

        log.exception(
            "Erro processando atualização"
        )

    return {
        "ok": True
    }


async def on_message(message):

    chat_id = message["chat"]["id"]

    user = message.get("from", {})

    save_user(user)

    text = (
        message.get("text") or ""
    ).strip()

    if text.startswith("/start") or text.startswith("/menu"):

        pending.pop(
            chat_id,
            None
        )

        await send(
            chat_id,
            HOME,
            keyboard()
        )

        return

    if text.startswith("/catalog"):

        await show_catalog(chat_id)

        return

    if text.startswith("/numbers"):

        await show_numbers(
            chat_id,
            0
        )

        return

    if text.startswith("/comprar"):

        parts = text.split()

        if len(parts) != 3:

            await send(
                chat_id,
                "Formato: <code>/comprar PAIS PLANO</code>"
            )

            return

        await purchase(
            chat_id,
            user["id"],
            parts[1].upper(),
            parts[2]
        )

        return

    if text.startswith("/detalhe"):

        parts = text.split(
            maxsplit=1
        )

        if len(parts) != 2:

            await send(
                chat_id,
                "Formato: <code>/detalhe ID</code>"
            )

            return

        await provider_read(
            chat_id,
            "detail",
            parts[1]
        )

        return

    if text.startswith("/sms"):

        parts = text.split(
            maxsplit=1
        )

        if len(parts) != 2:

            await send(
                chat_id,
                "Formato: <code>/sms ID</code>"
            )

            return

        await provider_read(
            chat_id,
            "sms",
            parts[1]
        )

        return

    if text.startswith("/renovar"):

        parts = text.split(
            maxsplit=1
        )

        if len(parts) != 2:

            await send(
                chat_id,
                "Formato: <code>/renovar ID</code>"
            )

            return

        await renew_number(
            chat_id,
            parts[1]
        )

        return

    await send(
        chat_id,
        "Use os botões abaixo ou envie /menu.",
        keyboard()
    )


async def show_catalog(
    chat_id,
    message_id=None
):

    try:

        data = await provider.catalog()

        text = (
            "🌍 <b>CATÁLOGO VNUMBR</b>\n\n"
            "<pre>"
            + escape_html(
                compact(data)
            )
            + "</pre>\n\n"
            "Consulte os códigos e planos disponíveis "
            "antes de comprar."
        )

        buttons = [
            [
                {
                    "text": "⬅️ Menu",
                    "callback_data": "home"
                }
            ]
        ]

        if message_id:

            await edit(
                chat_id,
                message_id,
                text,
                buttons
            )

        else:

            await send(
                chat_id,
                text,
                buttons
            )

    except VNumbrError as error:

        await send(
            chat_id,
            escape_html(error),
            keyboard()
        )


async def show_numbers(
    chat_id,
    offset=0,
    message_id=None
):

    try:

        data = await provider.list_numbers(
            limit=20,
            offset=offset
        )

        text = (
            "📞 <b>SEUS NÚMEROS</b>\n\n"
            "<pre>"
            + escape_html(
                compact(data)
            )
            + "</pre>"
        )

        buttons = [

            [
                {
                    "text": "🔄 Atualizar",
                    "callback_data": f"numbers:{offset}"
                }
            ],

            [
                {
                    "text": "⬅️ Menu",
                    "callback_data": "home"
                }
            ]

        ]

        if offset >= 20:

            buttons.insert(
                0,
                [
                    {
                        "text": "◀️ Anterior",
                        "callback_data": (
                            f"numbers:{max(0, offset - 20)}"
                        )
                    }
                ]
            )

        if message_id:

            await edit(
                chat_id,
                message_id,
                text,
                buttons
            )

        else:

            await send(
                chat_id,
                text,
                buttons
            )

    except VNumbrError as error:

        await send(
            chat_id,
            escape_html(error),
            keyboard()
        )


async def provider_read(
    chat_id,
    kind,
    number_id
):

    try:

        if kind == "detail":

            result = await provider.number_detail(
                number_id
            )

            title = "DETALHES DO NÚMERO"

        else:

            result = await provider.number_sms(
                number_id
            )

            title = "SMS RECEBIDOS"

        await send(
            chat_id,

            f"📄 <b>{title}</b>\n\n"
            f"<pre>{escape_html(compact(result, 3000))}</pre>",

            keyboard()
        )

    except VNumbrError as error:

        await send(
            chat_id,
            escape_html(error),
            keyboard()
        )


async def renew_number(
    chat_id,
    number_id
):

    idem = (
        f"renew-{number_id}-"
        f"{secrets.token_hex(6)}"
    )

    try:

        result = await provider.renew(
            number_id,
            idem
        )

        await send(
            chat_id,

            "🔄 <b>Solicitação de renovação enviada</b>\n\n"
            f"Referência: <code>{idem}</code>\n\n"
            f"<pre>{escape_html(compact(result, 2500))}</pre>"
        )

    except VNumbrError as error:

        await send(
            chat_id,
            escape_html(error)
        )


async def purchase(
    chat_id,
    telegram_id,
    country_code,
    option
):

    reference = (
        f"nx-{telegram_id}-"
        f"{secrets.token_hex(6)}"
    )

    try:

        result = await provider.buy_number(
            country_code,
            option,
            reference
        )

        provider_id = find_value(
            result,
            {
                "id",
                "numberid",
                "number_id",
                "orderid",
                "order_id"
            }
        )

        save_purchase(
            telegram_id,
            reference,
            provider_id,
            json.dumps(
                result,
                ensure_ascii=False
            )
        )

        await send(
            chat_id,

            "✅ <b>Solicitação enviada à VNumbr</b>\n\n"
            f"Referência: <code>{reference}</code>\n\n"
            "Resposta da API:\n"
            f"<pre>{escape_html(compact(result, 2500))}</pre>\n\n"
            "A compra é descontada diretamente da carteira VNumbr."
        )

    except VNumbrError as error:

        await send(
            chat_id,
            "❌ Compra não concluída:\n"
            + escape_html(error)
        )


async def on_callback(query):

    callback_id = query["id"]

    message = query.get(
        "message",
        {}
    )

    chat_id = (
        message.get("chat", {}).get("id")
    )

    message_id = message.get(
        "message_id"
    )

    user_id = query.get(
        "from", {}
    ).get("id")

    data = query.get(
        "data",
        ""
    )

    await answer_callback(
        callback_id
    )

    if not chat_id:
        return

    if data == "home":

        await edit(
            chat_id,
            message_id,
            HOME,
            keyboard()
        )

    elif data == "catalog":

        await show_catalog(
            chat_id,
            message_id
        )

    elif data.startswith("numbers:"):

        offset = int(
            data.split(":")[1]
        )

        await show_numbers(
            chat_id,
            offset,
            message_id
        )

    elif data == "orders":

        rows = purchases_for(
            user_id
        )

        if not rows:

            await edit(
                chat_id,
                message_id,

                "🧾 <b>MEUS PEDIDOS</b>\n\n"
                "Você ainda não possui pedidos registrados.",

                [
                    [
                        {
                            "text": "⬅️ Menu",
                            "callback_data": "home"
                        }
                    ]
                ]
            )

            return

        body = "\n".join(

            f"• <code>{row['client_reference']}</code>"

            for row in rows
        )

        await edit(
            chat_id,
            message_id,

            "🧾 <b>MEUS PEDIDOS</b>\n\n"
            + body,

            [
                [
                    {
                        "text": "⬅️ Menu",
                        "callback_data": "home"
                    }
                ]
            ]
        )

    elif data == "help":

        await edit(
            chat_id,
            message_id,

            "ℹ️ <b>AJUDA NUMBERX</b>\n\n"
            "Comandos disponíveis:\n\n"
            "/catalog — consultar catálogo\n"
            "/numbers — listar números\n"
            "/comprar US month — comprar número\n"
            "/detalhe ID — consultar detalhes\n"
            "/sms ID — consultar SMS\n"
            "/renovar ID — renovar número\n\n"
            "A compra utiliza o saldo da carteira VNumbr.",

            [
                [
                    {
                        "text": "⬅️ Menu",
                        "callback_data": "home"
                    }
                ]
            ]
        )


@app.get("/admin/status")
async def admin_status():

    return {
        "service": "NUMBERX",
        "status": "online"
    }
