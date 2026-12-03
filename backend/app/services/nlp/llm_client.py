"""
Cliente HTTP asíncrono para conectar con el servidor local de LM Studio (Issue #15).
Utiliza la especificación estándar de OpenAI (/v1/chat/completions) contra el servidor
en localhost sin coste de APIs externas.
"""

import logging
from typing import Any, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger("marketpulse.nlp")


class LLMClientError(Exception):
    """Excepción base para errores relacionados con el servidor de modelos locales."""


class LLMConnectionError(LLMClientError):
    """Se lanza cuando LM Studio no está disponible, rechaza la conexión o agota el timeout."""


class LLMResponseError(LLMClientError):
    """Se lanza cuando LM Studio devuelve un código HTTP erróneo o un payload inesperado."""


class LMStudioClient:
    """Cliente asíncrono para inferencia de lenguaje contra LM Studio."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model_name: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout: Optional[float] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        http_client: Optional[httpx.AsyncClient] = None,
    ):
        self.base_url = (base_url or settings.LM_STUDIO_URL).rstrip("/")
        self.model_name = model_name or settings.LLM_MODEL_NAME
        self.api_key = api_key or settings.LLM_API_KEY
        self.timeout = timeout if timeout is not None else settings.LLM_TIMEOUT
        self.temperature = temperature if temperature is not None else settings.LLM_TEMPERATURE
        self.max_tokens = max_tokens if max_tokens is not None else settings.LLM_MAX_TOKENS
        self._external_client = http_client

    def _build_headers(self) -> dict[str, str]:
        """Construye las cabeceras compatibles con la API de OpenAI."""
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def _request(
        self,
        method: str,
        endpoint: str,
        json_payload: Optional[dict[str, Any]] = None,
        timeout_override: Optional[float] = None,
    ) -> dict[str, Any]:
        """Ejecuta una petición HTTP contra LM Studio gestionando ciclo de vida y errores de red."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        req_timeout = timeout_override if timeout_override is not None else self.timeout

        try:
            if self._external_client is not None:
                response = await self._external_client.request(
                    method=method,
                    url=url,
                    headers=self._build_headers(),
                    json=json_payload,
                    timeout=req_timeout,
                )
            else:
                async with httpx.AsyncClient(timeout=req_timeout) as client:
                    response = await client.request(
                        method=method,
                        url=url,
                        headers=self._build_headers(),
                        json=json_payload,
                    )

            response.raise_for_status()
            return response.json()

        except httpx.TimeoutException as exc:
            msg = f"Tiempo de espera agotado ({req_timeout}s) al conectar con LM Studio en {url}."
            logger.error(msg)
            raise LLMConnectionError(msg) from exc
        except httpx.RequestError as exc:
            msg = (
                f"No se pudo conectar con LM Studio en {url}. "
                "Comprueba que el servidor local esté arrancado."
            )
            logger.error("%s Detalle: %s", msg, exc)
            raise LLMConnectionError(msg) from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            detail = exc.response.text[:300]
            msg = f"LM Studio devolvió un error HTTP {status}: {detail}"
            logger.error(msg)
            raise LLMResponseError(msg) from exc
        except ValueError as exc:
            msg = "La respuesta de LM Studio no es un JSON válido."
            logger.error(msg)
            raise LLMResponseError(msg) from exc

    async def check_health(self) -> bool:
        """Comprueba si el servidor local de LM Studio responde en el endpoint /models."""
        try:
            await self._request("GET", "/models", timeout_override=5.0)
            return True
        except LLMClientError:
            return False

    async def list_models(self) -> list[str]:
        """Obtiene la lista de identificadores de modelos cargados actualmente en LM Studio."""
        data = await self._request("GET", "/models", timeout_override=5.0)
        models = data.get("data", [])
        if not isinstance(models, list):
            raise LLMResponseError("Formato inesperado al listar los modelos en LM Studio.")
        return [str(item["id"]) for item in models if isinstance(item, dict) and "id" in item]

    async def chat_completion(
        self,
        messages: list[dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        response_format: Optional[dict[str, Any]] = None,
    ) -> str:
        """
        Envía una conversación al endpoint /chat/completions y devuelve el contenido generado.

        Args:
            messages: Lista de mensajes con claves 'role' y 'content'.
            temperature: Sobrescribe la temperatura configurada por defecto si se indica.
            max_tokens: Sobrescribe el límite máximo de tokens de salida.
            response_format: Esquema opcional para forzar salida estructurada en JSON.
        """
        if not messages:
            raise ValueError("La lista de mensajes no puede estar vacía.")

        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "temperature": temperature if temperature is not None else self.temperature,
            "max_tokens": max_tokens if max_tokens is not None else self.max_tokens,
        }
        if response_format is not None:
            payload["response_format"] = response_format

        logger.debug("Enviando petición de inferencia al modelo '%s'...", self.model_name)
        data = await self._request("POST", "/chat/completions", json_payload=payload)

        try:
            choices = data["choices"]
            if not choices:
                raise KeyError("choices vacío")
            content = choices[0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            msg = "La respuesta de /chat/completions no contiene choices[0].message.content."
            logger.error("%s Payload recibido: %s", msg, data)
            raise LLMResponseError(msg) from exc

        if not isinstance(content, str) or not content.strip():
            raise LLMResponseError("El modelo devolvió una respuesta de texto vacía.")

        return content.strip()
