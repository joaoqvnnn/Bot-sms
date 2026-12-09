import httpx

from .config import BOT_TOKEN


API = (
    f"https://api.telegram.org/bot{BOT_TOKEN}"
)


async def call(method, payload):

    async with httpx.AsyncClient(
        timeout=25
    ) as client:

        response = await client.post(
            f"{API}/{method}",
            json=payload
        )

        data = response.json()

        if not data.get("ok"):

            raise RuntimeError(
                f"Erro Telegram: {data}"
            )

        return data.get("result")


async def send(
    chat_id,
    text,
    keyboard=None
):

    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }

    if keyboard:

        payload["reply_markup"] = {
            "inline_keyboard": keyboard
        }

    return await call(
        "sendMessage",
        payload
    )


async def edit(
    chat_id,
    message_id,
    text,
    keyboard=None
):

    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }

    if keyboard is not None:

        payload["reply_markup"] = {
            "inline_keyboard": keyboard
        }

    try:

        return await call(
            "editMessageText",
            payload
        )

    except Exception:

        return await send(
            chat_id,
            text,
            keyboard
        )


async def answer_callback(
    callback_id,
    text=""
):

    return await call(
        "answerCallbackQuery",
        {
            "callback_query_id": callback_id,
            "text": text
        }
    )
