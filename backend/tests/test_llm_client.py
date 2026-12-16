"""
Pruebas unitarias para el cliente asíncrono de LM Studio (Issue #18).
Utiliza httpx.MockTransport para validar cabeceras, payloads, timeouts y manejo
de errores HTTP/red sin requerir un servidor LM Studio activo.
"""

import json
import httpx
import pytest

from app.services.nlp.llm_client import (
    LLMConnectionError,
    LLMResponseError,
    LMStudioClient,
)
from tests.fixtures.llm_responses import (
    EMPTY_CHOICES_PAYLOAD,
    MODELS_LIST_PAYLOAD,
    VALID_POSITIVE_JSON,
    make_chat_completion_payload,
)


@pytest.mark.asyncio
async def test_check_health_and_list_models_success():
    """Comprueba que check_health y list_models leen correctamente GET /v1/models."""
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert str(request.url) == "http://localhost:1234/v1/models"
        assert request.headers["Authorization"] == "Bearer lm-studio"
        return httpx.Response(200, json=MODELS_LIST_PAYLOAD)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_http:
        client = LMStudioClient(http_client=mock_http)
        assert await client.check_health() is True
        models = await client.list_models()
        assert models == ["llama-3.2-3b-instruct", "mistral-7b-instruct-v0.3"]


@pytest.mark.asyncio
async def test_check_health_returns_false_when_server_down():
    """Si el servidor de LM Studio está apagado, check_health devuelve False sin lanzar excepción."""
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_http:
        client = LMStudioClient(http_client=mock_http)
        assert await client.check_health() is False


@pytest.mark.asyncio
async def test_chat_completion_success_and_payload_contract():
    """Verifica el envío correcto de parámetros y extracción del texto de respuesta."""
    captured_body = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "http://localhost:1234/v1/chat/completions"
        captured_body.update(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json=make_chat_completion_payload(VALID_POSITIVE_JSON))

    messages = [
        {"role": "system", "content": "Analiza el sentimiento."},
        {"role": "user", "content": "Santander eleva su beneficio anual."},
    ]
    response_format = {"type": "json_object"}

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_http:
        client = LMStudioClient(
            base_url="http://localhost:1234/v1/",
            model_name="llama-3.2-3b-instruct",
            temperature=0.1,
            max_tokens=500,
            http_client=mock_http,
        )
        content = await client.chat_completion(messages=messages, response_format=response_format)

    assert content == VALID_POSITIVE_JSON
    assert captured_body["model"] == "llama-3.2-3b-instruct"
    assert captured_body["temperature"] == 0.1
    assert captured_body["max_tokens"] == 500
    assert captured_body["response_format"] == response_format


@pytest.mark.asyncio
@pytest.mark.parametrize("exc_cls", [httpx.ConnectError, httpx.ReadTimeout])
async def test_chat_completion_connection_and_timeout_errors(exc_cls):
    """Fallos de red y timeouts se convierten en LLMConnectionError."""
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc_cls("Simulated network failure", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_http:
        client = LMStudioClient(http_client=mock_http)
        with pytest.raises(LLMConnectionError):
            await client.chat_completion([{"role": "user", "content": "Prueba"}])


@pytest.mark.asyncio
async def test_chat_completion_http_and_malformed_payload_errors():
    """Errores HTTP 500, choices vacíos o mensajes vacíos lanzan sus excepciones esperadas."""
    def handler_500(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal Server Error", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_500)) as mock_http:
        client = LMStudioClient(http_client=mock_http)
        with pytest.raises(LLMResponseError, match="HTTP 500"):
            await client.chat_completion([{"role": "user", "content": "Prueba"}])

    def handler_empty(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=EMPTY_CHOICES_PAYLOAD, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_empty)) as mock_http:
        client = LMStudioClient(http_client=mock_http)
        with pytest.raises(LLMResponseError):
            await client.chat_completion([{"role": "user", "content": "Prueba"}])
        with pytest.raises(ValueError, match="vacía"):
            await client.chat_completion([])
