import httpx

from .config import (
    VNUMBR_API_KEY,
    VNUMBR_BASE_URL
)


class VNumbrError(Exception):
    pass


class VNumbr:

    def __init__(self):

        self.client = httpx.AsyncClient(
            base_url=VNUMBR_BASE_URL,
            timeout=30,

            headers={
                "Authorization": (
                    f"Bearer {VNUMBR_API_KEY}"
                ),
                "Accept": "application/json",
                "Content-Type": "application/json"
            }
        )

    async def close(self):
        await self.client.aclose()

    async def request(self, method, endpoint, **kwargs):

        try:
            response = await self.client.request(
                method,
                endpoint,
                **kwargs
            )

        except httpx.HTTPError as error:
            raise VNumbrError(
                f"Erro de conexão: {error}"
            )

        try:
            data = response.json()

        except ValueError:
            data = {
                "raw": response.text[:1500]
            }

        if response.is_error:

            error_data = (
                data.get("error", {})
                if isinstance(data, dict)
                else {}
            )

            message = (
                error_data.get("message")
                if isinstance(error_data, dict)
                else None
            )

            raise VNumbrError(
                message or
                f"Erro HTTP {response.status_code}"
            )

        return data

    # CATÁLOGO

    async def catalog(self):

        return await self.request(
            "GET",
            "/api/v1/catalog"
        )

    # LISTAR NÚMEROS

    async def list_numbers(
        self,
        limit=20,
        offset=0
    ):

        return await self.request(
            "GET",
            "/api/v1/numbers",
            params={
                "limit": limit,
                "offset": offset
            }
        )

    # DETALHES DO NÚMERO

    async def number_detail(self, number_id):

        return await self.request(
            "GET",
            f"/api/v1/numbers/{number_id}"
        )

    # SMS DO NÚMERO

    async def number_sms(self, number_id):

        return await self.request(
            "GET",
            f"/api/v1/numbers/{number_id}/sms"
        )

    # RENOVAR NÚMERO

    async def renew(
        self,
        number_id,
        idempotency_key
    ):

        return await self.request(
            "POST",
            f"/api/v1/numbers/{number_id}/renew",

            headers={
                "Idempotency-Key": idempotency_key
            }
        )

    # COMPRAR NÚMERO

    async def buy_number(
        self,
        country_code,
        subscription_option,
        client_reference
    ):

        return await self.request(
            "POST",
            "/api/v1/numbers",

            headers={
                "Idempotency-Key": client_reference
            },

            json={
                "countryCode": country_code,
                "subscriptionOption": subscription_option,
                "clientReference": client_reference
            }
        )
