import base64
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient
from creator_studio.auth import OwnerAuth

def client():
    async def endpoint(request):
        return JSONResponse({"ok":True})
    inner=Starlette(routes=[Route("/",endpoint),Route("/mcp",endpoint,methods=["POST"])])
    return TestClient(OwnerAuth(inner,origin="https://studio.example.com",password="p"*40,token="t"*40))

def test_denies_anonymous_and_wrong_token():
    c=client()
    assert c.get("/").status_code==401
    assert c.get("/",headers={"Authorization":"Bearer bad"}).status_code==401

def test_owner_basic_and_mcp_bearer():
    c=client()
    basic="Basic "+base64.b64encode(("studio:"+"p"*40).encode()).decode()
    assert c.get("/",headers={"Authorization":basic}).status_code==200
    assert c.post("/mcp",headers={"Authorization":basic},json={}).status_code==401
    assert c.post("/mcp",headers={"Authorization":"Bearer "+"t"*40},json={}).status_code==200

def test_origin_and_size_guards():
    c=client()
    h={"Authorization":"Bearer "+"t"*40}
    assert c.post("/mcp",headers=h|{"Origin":"https://evil.example"},json={}).status_code==403
    assert c.post("/mcp",headers=h,json={"x":"a"*66000}).status_code==413
    assert c.post("/mcp",headers=h,content="a").status_code==415

def test_rejects_weak_configuration():
    with pytest.raises(ValueError):
        OwnerAuth(Starlette(),origin="https://studio.example.com",password="weak",token="t"*40)
