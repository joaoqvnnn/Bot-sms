
import os


def required(name: str) -> str:
    value = os.getenv(name, "").strip()

    if not value:
        raise RuntimeError(
            f"Variável obrigatória ausente: {name}"
        )

    return value


# TOKEN DO BOT TELEGRAM
BOT_TOKEN = required("TELEGRAM_BOT_TOKEN")


# CHAVE PRIVADA DA API VNUMBR
VNUMBR_API_KEY = required("VNUMBR_API_KEY")


# ENDEREÇO BASE DA VNUMBR
VNUMBR_BASE_URL = os.getenv(
    "VNUMBR_BASE_URL",
    "https://vnumbr.com"
).rstrip("/")


# ENDEREÇO PÚBLICO DO RENDER
PUBLIC_URL = os.getenv(
    "PUBLIC_URL",
    ""
).strip().rstrip("/")


# SEGREDO DO WEBHOOK TELEGRAM
TELEGRAM_WEBHOOK_SECRET = os.getenv(
    "TELEGRAM_WEBHOOK_SECRET",
    ""
).strip()


# PORTA DO SERVIDOR
PORT = int(
    os.getenv("PORT", "8000")
)


# BANCO DE DADOS TEMPORÁRIO
DB_PATH = os.getenv(
    "DB_PATH",
    "/tmp/numberx.db"
).strip()
