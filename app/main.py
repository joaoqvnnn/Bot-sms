
import json
import logging
import secrets
import html
import hmac

from fastapi import FastAPI, Request, HTTPException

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

from .vnumbr import VNumbr, VNumbrError

from .telegram import (
    send,
    edit,
    answer_callback,
    call
)


logging.basicConfig(level=logging.INFO)
log = logging.getLogger("numberx")

app = FastAPI(title="NUMBERX")

provider = VNumbr()

# Estado temporário das escolhas dos clientes
pending = {}

HOME = """
🟦 <b>NUMBERX</b>

Bem-vindo à nossa central de números dedicados.

Escolha uma opção abaixo:
"""

FLAGS = {
    "CA": "🇨🇦",
    "IL": "🇮🇱",
    "NL": "🇳🇱",
    "UA": "🇺🇦",
    "GB": "🇬🇧",
    "US": "🇺🇸"
}


def escape_html(value):
    return html.escape(str(value))


def compact(value, max_len=3000):
    text = json.dumps(
        value,
        ensure_ascii=False,
        indent=2
    )
    return text[:max_len]


def keyboard():
    return [
        [
            {
                "text": "🌍 Catálogo",
                "callback_data": "catalog"
            }
        ],
        [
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


def get_catalog_items(response):
    """
    A resposta confirmada possui:
    {
        "data": [...]
    }
    """

    if not isinstance(response, dict):
        return []

    items = response.get("data", [])

    if not isinstance(items, list):
        return []

    return [
        item for item in items
        if isinstance(item, dict)
    ]


def get_countries(items):
    countries = {}

    for item in items:

        code = item.get("countryCode")
        name = item.get("countryName")

        if not code or not name:
            continue

        countries[code] = name

    return sorted(
        countries.items(),
        key=lambda item: item[1]
    )


def country_keyboard(items):

    countries = get_countries(items)

    rows = []

    for index in range(0, len(countries), 2):

        row = []

        for code, name in countries[index:index + 2]:

            flag = FLAGS.get(code, "🌍")

            row.append({
                "text": f"{flag} {name}",
                "callback_data": f"country:{code}"
            })

        rows.append(row)

    rows.append([
        {
            "text": "⬅️ Menu principal",
            "callback_data": "home"
        }
    ])

    return rows


def plan_keyboard(items, country_code):

    plans = [
        item for item in items
        if item.get("countryCode") == country_code
    ]

    rows = []

    for index, plan in enumerate(plans):

        option = plan.get("subscriptionOption")
        duration = plan.get("durationDays")
        price = plan.get("price")
        currency = plan.get("currency", "")

        if option is None or price is None:
            continue

        if option == "month":
            label = "Mensal"
        elif option == "year":
            label = "Anual"
        else:
            label = str(option)

        text = (
            f"📦 {label} — {duration} dias — "
            f"{currency} {float(price):.2f}"
        )

        rows.append([
            {
                "text": text,
                "callback_data": (
                    f"plan:{country_code}:{index}"
                )
            }
        ])

    rows.append([
        {
            "text": "⬅️ Voltar aos países",
            "callback_data": "catalog"
        }
    ])

    return rows


async def load_catalog():

    response = await provider.catalog()

    return get_catalog_items(response)


@app.on_event("startup")
async def startup():

    init_db()

    if PUBLIC_URL:

        payload = {
            "url": f"{PUBLIC_URL}/telegram/webhook",
            "allowed_updates": [
                "message",
                "callback_query"
            ]
        }

        if TELEGRAM_WEBHOOK_SECRET:
            payload["secret_token"] = (
                TELEGRAM_WEBHOOK_SECRET
            )

        await call("setWebhook", payload)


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
            await on_message(update["message"])

        elif "callback_query" in update:
            await on_callback(update["callback_query"])

    except Exception:
        log.exception("Erro processando atualização")

    return {"ok": True}


async def on_message(message):

    chat_id = message["chat"]["id"]
    user = message.get("from", {})

    save_user(user)

    text = (
        message.get("text") or ""
    ).strip()

    if text.startswith("/start") or text.startswith("/menu"):

        pending.pop(chat_id, None)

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

        await show_numbers(chat_id)

        return

    if text.startswith("/comprar"):

        parts = text.split()

        if len(parts) != 3:
            await send(
                chat_id,
                "Formato: <code>/comprar PAIS PLANO</code>"
            )
            return

        await prepare_purchase(
            chat_id,
            user["id"],
            parts[1].upper(),
            parts[2]
        )

        return

    if text.startswith("/detalhe"):

        parts = text.split(maxsplit=1)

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

        parts = text.split(maxsplit=1)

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

        parts = text.split(maxsplit=1)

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
        "Utilize o menu do NUMBERX.",
        keyboard()
    )


async def show_catalog(chat_id, message_id=None):

    try:

        items = await load_catalog()

        if not items:

            text = (
                "🌍 <b>CATÁLOGO VNUMBR</b>\n\n"
                "Nenhum país disponível foi retornado."
            )

            buttons = [[
                {
                    "text": "⬅️ Menu",
                    "callback_data": "home"
                }
            ]]

        else:

            text = (
                "🌍 <b>CATÁLOGO VNUMBR</b>\n\n"
                "Selecione o país desejado:\n\n"
                f"🌎 Países disponíveis: <b>{len(get_countries(items))}</b>"
            )

            buttons = country_keyboard(items)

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
            "Não foi possível carregar o catálogo:\n"
            + escape_html(error),
            keyboard()
        )


async def show_country(
    chat_id,
    message_id,
    country_code
):

    try:

        items = await load_catalog()

        countries = dict(get_countries(items))

        country_name = countries.get(country_code)

        if not country_name:

            await edit(
                chat_id,
                message_id,
                "País não encontrado no catálogo.",
                [[{
                    "text": "⬅️ Voltar",
                    "callback_data": "catalog"
                }]]
            )

            return

        plans = [
            item for item in items
            if item.get("countryCode") == country_code
        ]

        if not plans:

            await edit(
                chat_id,
                message_id,
                "Nenhum plano disponível para este país.",
                [[{
                    "text": "⬅️ Voltar",
                    "callback_data": "catalog"
                }]]
            )

            return

        flag = FLAGS.get(country_code, "🌍")

        text = (
            f"{flag} <b>{escape_html(country_name)}</b>\n\n"
            "Escolha seu plano:\n\n"
        )

        await edit(
            chat_id,
            message_id,
            text,
            plan_keyboard(items, country_code)
        )

    except VNumbrError as error:

        await send(
            chat_id,
            escape_html(error)
        )


async def show_plan(
    chat_id,
    message_id,
    country_code,
    plan_index
):

    try:

        items = await load_catalog()

        plans = [
            item for item in items
            if item.get("countryCode") == country_code
        ]

        if plan_index < 0 or plan_index >= len(plans):

            await send(
                chat_id,
                "Plano não encontrado."
            )

            return

        plan = plans[plan_index]

        country = plan.get("countryName")
        option = plan.get("subscriptionOption")
        duration = plan.get("durationDays")
        price = plan.get("price")
        currency = plan.get("currency")

        flag = FLAGS.get(country_code, "🌍")

        label = (
            "Mensal" if option == "month"
            else "Anual" if option == "year"
            else str(option)
        )

        pending[chat_id] = {
            "action": "confirm_buy",
            "country_code": country_code,
            "subscription_option": option,
            "plan_index": plan_index
        }

        text = (
            "🛒 <b>CONFIRMAR PEDIDO</b>\n\n"
            f"{flag} País: <b>{escape_html(country)}</b>\n"
            f"📦 Plano: <b>{escape_html(label)}</b>\n"
            f"📅 Duração: <b>{duration} dias</b>\n"
            f"💰 Preço fornecedor: "
            f"<b>{currency} {float(price):.2f}</b>\n\n"
            "A compra será debitada da carteira VNumbr.\n\n"
            "Deseja continuar?"
        )

        buttons = [
            [{
                "text": "✅ Confirmar compra",
                "callback_data": "confirm_buy"
            }],
            [{
                "text": "⬅️ Voltar aos planos",
                "callback_data": f"country:{country_code}"
            }]
        ]

        await edit(
            chat_id,
            message_id,
            text,
            buttons
        )

    except VNumbrError as error:

        await send(
            chat_id,
            escape_html(error)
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
            "📞 <b>MEUS NÚMEROS</b>\n\n"
            "<pre>"
            + escape_html(compact(data))
            + "</pre>"
        )

        buttons = [
            [{
                "text": "🔄 Atualizar",
                "callback_data": f"numbers:{offset}"
            }],
            [{
                "text": "⬅️ Menu",
                "callback_data": "home"
            }]
        ]

        if offset >= 20:

            buttons.insert(
                0,
                [{
                    "text": "◀️ Anterior",
                    "callback_data": f"numbers:{offset - 20}"
                }]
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


async def prepare_purchase(
    chat_id,
    telegram_id,
    country_code,
    option
):

    try:

        items = await load_catalog()

        matching = [
            item for item in items
            if (
                item.get("countryCode") == country_code
                and item.get("subscriptionOption") == option
            )
        ]

        if not matching:

            await send(
                chat_id,
                "País ou plano não encontrado no catálogo."
            )

            return

        plan = matching[0]

        pending[chat_id] = {
            "action": "confirm_buy",
            "country_code": country_code,
            "subscription_option": option,
            "plan_index": 0
        }

        await send(
            chat_id,
            "🛒 <b>CONFIRMAR PEDIDO</b>\n\n"
            f"País: {escape_html(plan.get('countryName'))}\n"
            f"Plano: {escape_html(option)}\n"
            f"Preço fornecedor: "
            f"{plan.get('currency')} {float(plan.get('price')):.2f}\n\n"
            "A compra será debitada da carteira VNumbr.\n"
            "Confirme somente se deseja prosseguir.",
            [[{
                "text": "✅ Confirmar compra",
                "callback_data": "confirm_buy"
            }]]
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

        provider_id = None

        if isinstance(result, dict):

            data = result.get("data", result)

            if isinstance(data, dict):

                provider_id = (
                    data.get("id")
                    or data.get("numberId")
                    or data.get("number_id")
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
            "✅ <b>RESPOSTA DA VNUMBR</b>\n\n"
            f"Referência: <code>{reference}</code>\n\n"
            f"<pre>{escape_html(compact(result, 2500))}</pre>"
        )

    except VNumbrError as error:

        await send(
            chat_id,
            "❌ Compra não concluída:\n"
            + escape_html(error)
        )


async def provider_read(
    chat_id,
    kind,
    number_id
):

    try:

        if kind == "detail":

            result = await provider.number_detail(number_id)

            title = "DETALHES DO NÚMERO"

        else:

            result = await provider.number_sms(number_id)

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


async def renew_number(chat_id, number_id):

    reference = (
        f"renew-{number_id}-"
        f"{secrets.token_hex(6)}"
    )

    try:

        result = await provider.renew(
            number_id,
            reference
        )

        await send(
            chat_id,
            "🔄 <b>RENOVAÇÃO SOLICITADA</b>\n\n"
            f"Referência: <code>{reference}</code>\n\n"
            f"<pre>{escape_html(compact(result, 2500))}</pre>"
        )

    except VNumbrError as error:

        await send(
            chat_id,
            escape_html(error)
        )


async def on_callback(query):

    callback_id = query["id"]

    message = query.get("message", {})

    chat_id = message.get(
        "chat", {}
    ).get("id")

    message_id = message.get("message_id")

    user_id = query.get(
        "from", {}
    ).get("id")

    data = query.get("data", "")

    await answer_callback(callback_id)

    if not chat_id:
        return

    if data == "home":

        pending.pop(chat_id, None)

        await edit(
            chat_id,
            message_id,
            HOME,
            keyboard()
        )

    elif data == "catalog":

        pending.pop(chat_id, None)

        await show_catalog(
            chat_id,
            message_id
        )

    elif data.startswith("country:"):

        country_code = data.split(":")[1]

        await show_country(
            chat_id,
            message_id,
            country_code
        )

    elif data.startswith("plan:"):

        parts = data.split(":")

        country_code = parts[1]
        plan_index = int(parts[2])

        await show_plan(
            chat_id,
            message_id,
            country_code,
            plan_index
        )

    elif data == "confirm_buy":

        selection = pending.get(chat_id, {})

        if selection.get("action") != "confirm_buy":

            await send(
                chat_id,
                "Seleção expirada. Abra o catálogo novamente."
            )

            return

        pending.pop(chat_id, None)

        await edit(
            chat_id,
            message_id,
            "⏳ <b>PROCESSANDO PEDIDO...</b>\n\n"
            "Estamos enviando sua solicitação à VNumbr."
        )

        await purchase(
            chat_id,
            user_id,
            selection["country_code"],
            selection["subscription_option"]
        )

    elif data.startswith("numbers:"):

        offset = int(data.split(":")[1])

        await show_numbers(
            chat_id,
            offset,
            message_id
        )

    elif data == "orders":

        rows = purchases_for(user_id)

        if not rows:

            text = (
                "🧾 <b>MEUS PEDIDOS</b>\n\n"
                "Você ainda não possui pedidos registrados."
            )

        else:

            body = "\n".join(
                f"• <code>{row['client_reference']}</code>"
                for row in rows
            )

            text = (
                "🧾 <b>MEUS PEDIDOS</b>\n\n"
                + body
            )

        await edit(
            chat_id,
            message_id,
            text,
            [[{
                "text": "⬅️ Menu",
                "callback_data": "home"
            }]]
        )

    elif data == "help":

        await edit(
            chat_id,
            message_id,

            "ℹ️ <b>AJUDA NUMBERX</b>\n\n"
            "/catalog — consultar catálogo\n"
            "/numbers — listar números\n"
            "/comprar PAIS PLANO — comprar número\n"
            "/detalhe ID — consultar detalhes\n"
            "/sms ID — consultar mensagens dos números próprios\n"
            "/renovar ID — renovar número",

            [[{
                "text": "⬅️ Menu",
                "callback_data": "home"
            }]]
        )
