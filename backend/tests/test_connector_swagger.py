import httpx

from app.services.connectors.calling import resolve_swagger_endpoint


def test_resolves_swagger_operation_url_to_real_api_path():
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://example.com/openapi.json"
        return httpx.Response(
            200,
            json={
                "paths": {
                    "/api/chat/gemini": {
                        "post": {"operationId": "chat_with_gemini_api_chat_gemini_post"}
                    }
                }
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        url, method = resolve_swagger_endpoint(
            client,
            "https://example.com/docs#/default/chat_with_gemini_api_chat_gemini_post",
            "POST",
        )

    assert url == "https://example.com/api/chat/gemini"
    assert method == "POST"


def test_leaves_regular_endpoint_unchanged():
    with httpx.Client() as client:
        result = resolve_swagger_endpoint(client, "https://example.com/api/chat", "POST")

    assert result == ("https://example.com/api/chat", "POST")
