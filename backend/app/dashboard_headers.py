from urllib.parse import urlsplit
from app.config import get_settings
from starlette.responses import PlainTextResponse


class DashboardHeaders:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith(("/dashboard", "/api/")):
            return await self.app(scope, receive, send)
        if dict(scope["headers"]).get(b"host") != urlsplit(get_settings().dashboard_origin).netloc.encode() and scope["path"].startswith("/dashboard"):
            return await PlainTextResponse("Use the local dashboard address.", 403)(scope, receive, send)

        async def secured(message):
            if message["type"] == "http.response.start":
                message["headers"] = list(message["headers"]) + [
                    (b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"), (b"x-frame-options", b"DENY"),
                    (b"content-security-policy", b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'"),
                ]
            await send(message)
        return await self.app(scope, receive, secured)
