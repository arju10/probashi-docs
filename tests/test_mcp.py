import json

from mcp.server.mcpserver import MCPServer

from app.mcp_server.server import mcp
from app.modules.documents.models import DocType


async def test_listing():
    assert isinstance(mcp, MCPServer)
    tools = {t.name for t in await mcp.list_tools()}
    assert tools >= {"get_expiring_documents", "get_worker_checklist", "search_workers", "search_knowledge"}
    assert len(tools) >= 2
    assert "probashi://pipeline/summary" in {str(r.uri) for r in await mcp.list_resources()}
    assert "weekly_agency_report" in {p.name for p in await mcp.list_prompts()}


async def test_tool_uses_real_database(make_worker, set_document):
    worker = await make_worker(full_name="Nasima Begum", passport_no="B7654321")
    await set_document(worker["id"], DocType.PASSPORT, days=9)

    result = await mcp.call_tool("get_expiring_documents", {"days": 30})
    text = json.dumps(result.model_dump(mode="json") if hasattr(result, "model_dump") else result, default=str)
    assert "Nasima Begum" in text

    found = await mcp.call_tool("search_workers", {"query": "Nasima"})
    assert "Nasima Begum" in json.dumps(found.model_dump(mode="json") if hasattr(found, "model_dump") else found, default=str)


async def test_resource_and_prompt(make_worker):
    await make_worker()
    contents = await mcp.read_resource("probashi://pipeline/summary")
    assert "total_workers" in str(contents)
    prompt = await mcp.get_prompt("weekly_agency_report", {"days": "14"})
    assert "get_expiring_documents" in str(prompt) and "14" in str(prompt)


async def test_http_endpoint_requires_a_valid_token(client, admin_headers):
    for path in ("/mcp", "/mcp/"):
        no_token = await client.post(path, json={})
        assert no_token.status_code == 401
        bad = await client.post(path, json={}, headers={"Authorization": "Bearer nope"})
        assert bad.status_code == 401
