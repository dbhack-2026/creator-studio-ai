"""Single-owner HTTPS access control for dashboard and MCP."""
import base64
import binascii
import hmac
import os
from urllib.parse import urlsplit
from starlette.responses import JSONResponse


class OwnerAuth:
    def __init__(self, app, *, origin, password, token, oauth=None):
        self.app=app
        parsed=urlsplit(origin)
        if parsed.scheme!="https" or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password:
            raise ValueError("CREATOR_ORIGIN must be an HTTPS origin without a path")
        if len(password)<32 or len(token)<32 or password==token or not password.isascii() or not token.isascii():
            raise ValueError("Distinct ASCII owner password and MCP token of at least 32 characters required")
        self.origin,self.password,self.token,self.oauth=origin,password,token,oauth

    @staticmethod
    def equal(left, right):
        return hmac.compare_digest(left.encode("utf-8"),right.encode("utf-8"))

    async def __call__(self, scope, receive, send):
        if scope["type"]!="http":
            return await self.app(scope,receive,send)
        headers={k.decode("latin-1").lower():v.decode("latin-1") for k,v in scope["headers"]}
        path=scope["path"]
        method=scope["method"]
        is_mcp=path=="/mcp" or path.startswith("/mcp/")
        async def reject(code,message,challenge=None):
            extra={"Cache-Control":"no-store"}
            if challenge:
                extra["WWW-Authenticate"]=challenge
            await JSONResponse({"detail":message},status_code=code,headers=extra)(scope,receive,send)
        # Public discovery only when an external OAuth provider is configured.
        if self.oauth and path in ("/.well-known/oauth-protected-resource/mcp","/.well-known/oauth-protected-resource") and method=="GET":
            return await JSONResponse({"resource":self.origin+"/mcp","authorization_servers":[self.oauth.issuer],
                  "scopes_supported":[self.oauth.scope_name],"bearer_methods_supported":["header"]})(scope,receive,send)
        origin=headers.get("origin")
        if origin and origin!=self.origin:
            return await reject(403,"Origin not allowed")
        raw=headers.get("authorization","")
        scheme,_,value=raw.partition(" ")
        allowed=False
        if scheme.lower()=="bearer":
            allowed=self.equal(value,self.token)
            if not allowed and is_mcp and self.oauth:
                from starlette.concurrency import run_in_threadpool
                allowed=await run_in_threadpool(self.oauth.verify,value)
        elif not is_mcp and scheme.lower()=="basic":
            try:
                decoded=base64.b64decode(value,validate=True).decode("utf-8")
                username,_,password=decoded.partition(":")
                allowed=self.equal(username,"studio") and self.equal(password,self.password)
            except (ValueError,UnicodeError,binascii.Error):
                pass
        if not allowed:
            challenge='Bearer'
            if is_mcp and self.oauth:
                challenge=f'Bearer resource_metadata="{self.origin}/.well-known/oauth-protected-resource/mcp"'
            if not is_mcp:
                challenge='Basic realm="Creator Studio", charset="UTF-8"'
            return await reject(401,"Authentication required",challenge)
        # Limit actual body bytes, including chunked requests, before parsing JSON.
        if method in ("POST","PUT","PATCH"):
            if not headers.get("content-type","").lower().split(";")[0].strip()=="application/json":
                return await reject(415,"JSON required")
            body=bytearray()
            while True:
                message=await receive()
                if message["type"]=="http.disconnect":
                    return
                body.extend(message.get("body",b""))
                if len(body)>65536:
                    return await reject(413,"Request too large")
                if not message.get("more_body",False):
                    break
            delivered=False
            original_receive=receive
            async def replay():
                nonlocal delivered
                if not delivered:
                    delivered=True
                    return {"type":"http.request","body":bytes(body),"more_body":False}
                return await original_receive()
            receive=replay
        async def secure_send(message):
            if message["type"]=="http.response.start":
                message["headers"]=[(k,v) for k,v in message.get("headers",[]) if k.lower()!=b"cache-control"]
                message["headers"] += [(b"cache-control",b"no-store"),(b"x-content-type-options",b"nosniff"),
                                       (b"x-frame-options",b"DENY"),(b"referrer-policy",b"no-referrer")]
            await send(message)
        return await self.app(scope,receive,secure_send)


class OAuthVerifier:
    """External issuer only. No custom authorization server or client registration."""
    def __init__(self, issuer, jwks_url, subject, audience, scope_name):
        import jwt
        for value in (issuer,jwks_url,audience):
            if urlsplit(value).scheme!="https" or not urlsplit(value).hostname:
                raise ValueError("OAuth URLs must use HTTPS")
        if not subject or not scope_name:
            raise ValueError("Owner subject and required scope are mandatory")
        self.issuer,self.subject,self.audience,self.scope_name=issuer,subject,audience,scope_name
        self.jwt=jwt
        self.keys=jwt.PyJWKClient(jwks_url,timeout=5)

    def verify(self, token):
        try:
            key=self.keys.get_signing_key_from_jwt(token).key
            claims=self.jwt.decode(token,key,algorithms=["RS256"],issuer=self.issuer,audience=self.audience,
                                   options={"require":["exp","iss","aud","sub"]})
            scopes=claims.get("scope","")
            return claims["sub"]==self.subject and isinstance(scopes,str) and self.scope_name in scopes.split()
        except Exception:
            return False


def from_env(app):
    origin=os.environ["CREATOR_ORIGIN"]
    issuer=os.getenv("CREATOR_OAUTH_ISSUER","")
    oauth=None
    if issuer:
        oauth=OAuthVerifier(issuer,os.environ["CREATOR_OAUTH_JWKS"],os.environ["CREATOR_OAUTH_SUB"],
                            origin+"/mcp",os.environ["CREATOR_OAUTH_SCOPE"])
    return OwnerAuth(app,origin=origin,password=os.environ["CREATOR_OWNER_PASSWORD"],
                     token=os.environ["CREATOR_MCP_TOKEN"],oauth=oauth)
