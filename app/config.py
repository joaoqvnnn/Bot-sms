import os

def required(name):
    value = os.getenv(name, "").strip()

    if not value:
        raise RuntimeError(
            f"Variável obrigatória ausente: {name}"
        )

    return value


BOT_TOKEN = required("TELEGRAM_BOT_TOKEN")
VNUMBR_API_KEY = required("VNUMBR_API_KEY")

VNUMBR_BASE_URL = "https://vnumbr.com"

TELEGRAM_WEBHOOK_SECRET = os.getenv(
    "TELEGRAM_WEBHOOK_SECRET", ""
)

PUBLIC_URL = os.getenv("PUBLIC_URL", "").rstrip("/")

PORT = int(os.getenv("PORT", "8000"))

DB_PATH = os.getenv(
    "DB_PATH",
    "/var/data/numberx.db"
)
