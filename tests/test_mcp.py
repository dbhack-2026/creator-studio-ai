import pytest
pytest.importorskip("mcp")
from creator_studio import mcp_server

def test_mcp_tool_registration():
    import asyncio
    names={tool.name for tool in asyncio.run(mcp_server.mcp.list_tools())}
    assert {"create_video","get_job_status","find_stock_footage","review_video"} <= names

def test_mcp_submit_delegates(monkeypatch):
    monkeypatch.setattr(mcp_server,"submit",lambda spec:{"title":spec["title"]})
    assert mcp_server.create_video("test",[{"narration":"demo"}])=={"title":"test"}
