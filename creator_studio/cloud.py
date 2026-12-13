"""One ASGI process owns REST, MCP, and the render queue."""
import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from starlette.middleware.trustedhost import TrustedHostMiddleware
from .api import app as api
from .mcp_server import mcp
from .auth import from_env

if os.getenv("CREATOR_CLOUD") != "1":
    raise RuntimeError("Set CREATOR_CLOUD=1 for the protected unified server")

mcp_app=mcp.streamable_http_app()

@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield

api.router.lifespan_context=lifespan
# Existing API routes take precedence. MCP SDK serves /mcp inside its app.
api.mount("/",mcp_app)
protected=from_env(api)
app=TrustedHostMiddleware(protected,allowed_hosts=[urlsplit(os.environ["CREATOR_ORIGIN"]).hostname])
