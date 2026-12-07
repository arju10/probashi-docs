import json

from app.integrations.llm import LLMResponse, ToolCall
from app.modules.documents.models import DocType
from app.modules.knowledge.schemas import KnowledgeHit, KnowledgeSearchResult
from app.modules.knowledge.services import KnowledgeService, chunk_text


def ask(*texts_and_roles):
    return {"messages": [{"role": r, "content": c} for r, c in texts_and_roles]}


async def test_chat_requires_login_and_valid_shape(client, staff_headers):
    assert (await client.post("/api/v1/chat", json=ask(("user", "hi")))).status_code == 401
    # last message must be from the user
    bad = await client.post("/api/v1/chat", json=ask(("user", "hi"), ("assistant", "hello")), headers=staff_headers)
    assert bad.status_code == 422
    empty = await client.post("/api/v1/chat", json={"messages": []}, headers=staff_headers)
    assert empty.status_code == 422


async def test_chat_without_llm_key_is_503(client, staff_headers, monkeypatch):
    from app.core.config import get_settings
    from app.integrations.llm import get_llm_client

    monkeypatch.setattr(get_settings(), "llm_api_key", None)
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    get_llm_client.cache_clear()
    try:
        response = await client.post("/api/v1/chat", json=ask(("user", "hi")), headers=staff_headers)
    finally:
        get_llm_client.cache_clear()
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"


async def test_plain_answer_has_system_prompt_and_tools(client, staff_headers, use_llm):
    llm = use_llm([LLMResponse(text="Hello! How can I help?", tool_calls=[])])
    response = await client.post("/api/v1/chat", json=ask(("user", "hello")), headers=staff_headers)
    assert response.status_code == 200
    assert response.json() == {"reply": "Hello! How can I help?", "tools_used": []}

    call = llm.calls[0]
    assert "recruitment agency" in call["system"] and "search_knowledge" in call["system"]
    assert {t.name for t in call["tools"]} >= {"get_expiring_documents", "get_worker_checklist", "search_knowledge"}


async def test_multi_turn_history_is_forwarded(client, staff_headers, use_llm):
    llm = use_llm([LLMResponse(text="Rahim's passport expires soon.", tool_calls=[])])
    await client.post(
        "/api/v1/chat",
        json=ask(("user", "Who is Rahim?"), ("assistant", "A worker bound for Saudi Arabia."), ("user", "When does his passport expire?")),
        headers=staff_headers,
    )
    sent = [(m.role, m.text) for m in llm.calls[0]["messages"]]
    assert sent == [
        ("user", "Who is Rahim?"),
        ("assistant", "A worker bound for Saudi Arabia."),
        ("user", "When does his passport expire?"),
    ]


async def test_model_calls_database_tool_and_answer_uses_result(
    client, staff_headers, use_llm, make_worker, set_document
):
    worker = await make_worker(full_name="Rahim Uddin")
    await set_document(worker["id"], DocType.MEDICAL, days=6)

    llm = use_llm(
        [
            LLMResponse(text="", tool_calls=[ToolCall(id="t1", name="get_expiring_documents", arguments={"days": 14})]),
            LLMResponse(text="Rahim Uddin's medical expires in 6 days.", tool_calls=[]),
        ]
    )
    response = await client.post(
        "/api/v1/chat", json=ask(("user", "Which documents expire in two weeks?")), headers=staff_headers
    )
    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == "Rahim Uddin's medical expires in 6 days."
    assert body["tools_used"] == [{"name": "get_expiring_documents", "arguments": {"days": 14}}]

    # Second model call received the assistant's tool request AND the real DB result.
    second = llm.calls[1]["messages"]
    assert second[-2].role == "assistant" and second[-2].tool_calls[0].name == "get_expiring_documents"
    result = second[-1].tool_results[0]
    assert result.call_id == "t1"
    payload = json.loads(result.content)
    assert payload["count"] == 1
    assert payload["documents"][0]["worker_name"] == "Rahim Uddin"
    assert payload["documents"][0]["doc_type"] == "medical" and payload["documents"][0]["days_left"] == 6


async def test_worker_checklist_tool_by_name_and_ambiguity(client, staff_headers, use_llm, make_worker):
    await make_worker(full_name="Rahim Uddin", passport_no="A0000001")
    await make_worker(full_name="Rahim Mia", passport_no="A0000002")
    llm = use_llm(
        [
            LLMResponse(text="", tool_calls=[ToolCall(id="a", name="get_worker_checklist", arguments={"worker": "Rahim"})]),
            LLMResponse(text="Which Rahim do you mean?", tool_calls=[]),
        ]
    )
    await client.post("/api/v1/chat", json=ask(("user", "checklist for Rahim")), headers=staff_headers)
    payload = json.loads(llm.calls[1]["messages"][-1].tool_results[0].content)
    assert payload["found"] is False and len(payload["candidates"]) == 2

    llm = use_llm(
        [
            LLMResponse(text="", tool_calls=[ToolCall(id="b", name="get_worker_checklist", arguments={"worker": "A0000002"})]),
            LLMResponse(text="Rahim Mia is missing everything.", tool_calls=[]),
        ]
    )
    await client.post("/api/v1/chat", json=ask(("user", "checklist for A0000002")), headers=staff_headers)
    payload = json.loads(llm.calls[1]["messages"][-1].tool_results[0].content)
    assert payload["found"] is True and payload["worker_name"] == "Rahim Mia"
    assert payload["complete"] is False and payload["next_step"] == "passport: missing"


async def test_unknown_tool_and_tool_crash_do_not_break_chat(client, staff_headers, use_llm, monkeypatch):
    from app.agent import tools as tools_module

    async def boom(ctx, args):
        raise RuntimeError("secret internal detail")

    monkeypatch.setitem(tools_module.TOOLS, "get_pipeline_summary", tools_module.Tool(
        name="get_pipeline_summary", description="x", input_schema={"type": "object", "properties": {}}, handler=boom,
    ))
    llm = use_llm(
        [
            LLMResponse(text="", tool_calls=[
                ToolCall(id="1", name="does_not_exist", arguments={}),
                ToolCall(id="2", name="get_pipeline_summary", arguments={}),
            ]),
            LLMResponse(text="Sorry, I could not fetch that.", tool_calls=[]),
        ]
    )
    response = await client.post("/api/v1/chat", json=ask(("user", "summary?")), headers=staff_headers)
    assert response.status_code == 200
    results = llm.calls[1]["messages"][-1].tool_results
    assert "Unknown tool" in results[0].content
    assert results[1].is_error and "secret internal detail" not in results[1].content


async def test_rag_nothing_found_tells_model_to_say_so(client, staff_headers, use_llm, monkeypatch):
    async def nothing(self, query, top_k=None):
        return KnowledgeSearchResult(query=query, found=False, hits=[])

    monkeypatch.setattr(KnowledgeService, "search", nothing)
    llm = use_llm(
        [
            LLMResponse(text="", tool_calls=[ToolCall(id="k", name="search_knowledge", arguments={"query": "Japan visa fee"})]),
            LLMResponse(text="I could not find that in the knowledge base.", tool_calls=[]),
        ]
    )
    response = await client.post("/api/v1/chat", json=ask(("user", "What is the Japan visa fee?")), headers=staff_headers)
    assert response.status_code == 200
    payload = json.loads(llm.calls[1]["messages"][-1].tool_results[0].content)
    assert payload["found"] is False and payload["hits"] == []
    assert "could not find" in payload["note"].lower()


async def test_rag_hits_are_passed_to_model(client, staff_headers, use_llm, monkeypatch):
    async def one_hit(self, query, top_k=None):
        hit = KnowledgeHit(source="bmet.md", title="BMET", content="Register on the BMET portal first.", score=0.82)
        return KnowledgeSearchResult(query=query, found=True, hits=[hit])

    monkeypatch.setattr(KnowledgeService, "search", one_hit)
    llm = use_llm(
        [
            LLMResponse(text="", tool_calls=[ToolCall(id="k", name="search_knowledge", arguments={"query": "BMET steps"})]),
            LLMResponse(text="According to bmet.md, register on the portal first.", tool_calls=[]),
        ]
    )
    await client.post("/api/v1/chat", json=ask(("user", "What are the BMET steps?")), headers=staff_headers)
    payload = json.loads(llm.calls[1]["messages"][-1].tool_results[0].content)
    assert payload["found"] is True and payload["hits"][0]["source"] == "bmet.md"


async def test_runaway_tool_loop_is_capped(client, staff_headers, use_llm, make_worker):
    looping = LLMResponse(text="", tool_calls=[ToolCall(id="x", name="get_pipeline_summary", arguments={})])
    llm = use_llm([looping] * 5 + [LLMResponse(text="Final answer.", tool_calls=[])])
    response = await client.post("/api/v1/chat", json=ask(("user", "loop")), headers=staff_headers)
    assert response.status_code == 200 and response.json()["reply"] == "Final answer."
    assert llm.calls[-1]["tools"] is None  # last call forbids more tools


def test_chunk_text_splits_long_text_with_overlap():
    paragraph = " ".join(f"Sentence number {i} about passports and visas." for i in range(60))
    chunks = chunk_text(paragraph, size=300, overlap=50)
    assert len(chunks) > 3 and all(len(c) <= 400 for c in chunks)
    assert chunk_text("Short note.") == ["Short note."]
    assert chunk_text("") == []
