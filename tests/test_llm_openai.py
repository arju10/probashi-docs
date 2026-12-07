import json

import httpx
import pytest

from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError
from app.integrations.llm import (
    AnthropicLLM,
    Message,
    OpenAICompatibleLLM,
    ToolCall,
    ToolDefinition,
    ToolResult,
    get_llm_client,
)
from app.integrations.llm.openai_compat import to_openai_messages
from app.main import app
from app.modules.documents.models import DocType

TOOL = ToolDefinition("get_pipeline_summary", "Counts", {"type": "object", "properties": {}})


def make_llm(handler, **kw) -> OpenAICompatibleLLM:
    return OpenAICompatibleLLM(
        base_url=kw.pop("base_url", "https://llm.example/v1/"),
        api_key="secret-key",
        model="test-model",
        max_tokens=256,
        transport=httpx.MockTransport(handler),
        **kw,
    )


def reply(message: dict, finish="stop", status=200) -> httpx.Response:
    return httpx.Response(status, json={"choices": [{"message": message, "finish_reason": finish}]})


def test_messages_are_converted_to_openai_format():
    history = [
        Message(role="user", text="Who expires soon?"),
        Message(role="assistant", text="Checking.", tool_calls=[ToolCall("c1", "get_expiring_documents", {"days": 7})]),
        Message(role="user", tool_results=[ToolResult("c1", '{"count": 1}'), ToolResult("c2", "boom", is_error=True)]),
    ]
    out = to_openai_messages("SYSTEM", history)
    assert out[0] == {"role": "system", "content": "SYSTEM"}
    assert out[1] == {"role": "user", "content": "Who expires soon?"}
    call = out[2]["tool_calls"][0]
    assert out[2]["role"] == "assistant" and out[2]["content"] == "Checking."
    assert call["id"] == "c1" and call["type"] == "function"
    assert json.loads(call["function"]["arguments"]) == {"days": 7}  # arguments travel as a JSON string
    assert out[3:] == [
        {"role": "tool", "tool_call_id": "c1", "content": '{"count": 1}'},
        {"role": "tool", "tool_call_id": "c2", "content": "boom"},
    ]


async def test_request_shape_and_plain_answer():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["auth"], seen["body"] = str(request.url), request.headers["authorization"], json.loads(request.content)
        return reply({"content": "Hello!"})

    result = await make_llm(handler).complete(system="S", messages=[Message(role="user", text="hi")], tools=[TOOL])
    assert seen["url"] == "https://llm.example/v1/chat/completions"
    assert seen["auth"] == "Bearer secret-key"
    assert seen["body"]["model"] == "test-model" and seen["body"]["max_tokens"] == 256
    assert seen["body"]["tools"][0]["function"]["name"] == "get_pipeline_summary"
    assert seen["body"]["tools"][0]["function"]["parameters"]["type"] == "object"
    assert result.text == "Hello!" and result.tool_calls == [] and result.stop_reason == "stop"


async def test_no_tools_key_when_tools_are_not_offered():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return reply({"content": "ok"})

    await make_llm(handler).complete(system="S", messages=[Message(role="user", text="hi")], tools=None)
    assert "tools" not in seen["body"] and "tool_choice" not in seen["body"]


async def test_tool_calls_are_parsed_and_bad_arguments_become_empty():
    def handler(request):
        return reply(
            {
                "content": None,
                "tool_calls": [
                    {"id": "a", "type": "function", "function": {"name": "get_expiring_documents", "arguments": '{"days": 14}'}},
                    {"id": "b", "type": "function", "function": {"name": "search_workers", "arguments": "{not json"}},
                    {"type": "function", "function": {"name": "get_pipeline_summary", "arguments": ""}},
                ],
            },
            finish="tool_calls",
        )

    result = await make_llm(handler).complete(system="S", messages=[Message(role="user", text="x")], tools=[TOOL])
    assert [(c.id, c.name, c.arguments) for c in result.tool_calls] == [
        ("a", "get_expiring_documents", {"days": 14}),
        ("b", "search_workers", {}),
        ("call_2", "get_pipeline_summary", {}),
    ]
    assert result.text == "" and result.stop_reason == "tool_calls"


async def test_rate_limit_gives_a_plain_message():
    llm = make_llm(lambda r: httpx.Response(429, json={"error": "slow down"}))
    with pytest.raises(ServiceUnavailableError, match="free AI quota"):
        await llm.complete(system="S", messages=[Message(role="user", text="x")])


async def test_provider_errors_do_not_leak_details():
    llm = make_llm(lambda r: httpx.Response(500, text="internal stack secret-key detail"))
    with pytest.raises(ServiceUnavailableError) as exc:
        await llm.complete(system="S", messages=[Message(role="user", text="x")])
    assert "secret" not in exc.value.message and "stack" not in exc.value.message

    garbage = make_llm(lambda r: httpx.Response(200, json={"unexpected": True}))
    with pytest.raises(ServiceUnavailableError):
        await garbage.complete(system="S", messages=[Message(role="user", text="x")])

    def unreachable(request):
        raise httpx.ConnectError("no route")

    with pytest.raises(ServiceUnavailableError):
        await make_llm(unreachable).complete(system="S", messages=[Message(role="user", text="x")])


async def test_full_chat_through_the_api_with_an_openai_style_server(
    client, staff_headers, make_worker, set_document
):
    """Real API + real database; only the model server is faked, speaking the OpenAI wire format."""
    worker = await make_worker(full_name="Karim Mia", passport_no="C1234567")
    await set_document(worker["id"], DocType.MEDICAL, days=3)
    requests: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1:
            return reply(
                {"content": None, "tool_calls": [{"id": "call_1", "type": "function",
                  "function": {"name": "get_expiring_documents", "arguments": '{"days": 10}'}}]},
                finish="tool_calls",
            )
        return reply({"content": "Karim Mia's medical report expires in 3 days."})

    from app.integrations.llm import get_llm_client as dependency

    app.dependency_overrides[dependency] = lambda: make_llm(handler)
    response = await client.post(
        "/api/v1/chat", json={"messages": [{"role": "user", "content": "What expires this week?"}]}, headers=staff_headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["reply"] == "Karim Mia's medical report expires in 3 days."
    assert response.json()["tools_used"] == [{"name": "get_expiring_documents", "arguments": {"days": 10}}]

    second = requests[1]["messages"]
    assert [m["role"] for m in second] == ["system", "user", "assistant", "tool"]
    assert second[3]["tool_call_id"] == "call_1"
    data = json.loads(second[3]["content"])  # the real database result went back to the model
    assert data["documents"][0]["worker_name"] == "Karim Mia" and data["documents"][0]["days_left"] == 3


def test_factory_picks_provider_and_requires_a_key(monkeypatch):
    settings = get_settings()
    get_llm_client.cache_clear()
    try:
        monkeypatch.setattr(settings, "llm_provider", "openai_compatible")
        monkeypatch.setattr(settings, "llm_api_key", None)
        with pytest.raises(ServiceUnavailableError, match="LLM_API_KEY"):
            get_llm_client()

        monkeypatch.setattr(settings, "llm_api_key", "k")
        get_llm_client.cache_clear()
        assert isinstance(get_llm_client(), OpenAICompatibleLLM)

        monkeypatch.setattr(settings, "llm_provider", "anthropic")
        monkeypatch.setattr(settings, "anthropic_api_key", None)
        get_llm_client.cache_clear()
        with pytest.raises(ServiceUnavailableError, match="ANTHROPIC_API_KEY"):
            get_llm_client()

        monkeypatch.setattr(settings, "anthropic_api_key", "k")
        get_llm_client.cache_clear()
        assert isinstance(get_llm_client(), AnthropicLLM)
    finally:
        get_llm_client.cache_clear()
