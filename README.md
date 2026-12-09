
# NUMBERX

Bot de números virtuais integrado ao Telegram e VNumbr.

## Funcionalidades

- Menu principal
- Consulta de catálogo
- Consulta de saldo
- Teste de conexão
- Integração com API VNumbr
- Webhook automático do Telegram

## Tecnologias

- Python
- FastAPI
- Telegram Bot API
- VNumbr API
- Render
- GitHub

## Configuração

Configure no Render:

TELEGRAM_BOT_TOKEN
TELEGRAM_WEBHOOK_SECRET
VNUMBR_API_KEY

## Inicialização

pip install -r requirements.txt

uvicorn app.main:app --host 0.0.0.0 --port 8000

## Segurança

Nunca publique tokens ou chaves privadas.
