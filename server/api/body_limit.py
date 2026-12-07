"""Reject oversized HTTP bodies before a route (or multipart parser) buffers them in memory-backed /tmp."""
from fastapi.responses import JSONResponse

WITNESS_LIMIT = 6 * 1024 * 1024  # the 5 MB photo plus multipart overhead
LOGO_LIMIT = 256 * 1024  # the 200 KB logo; the route checks the exact size
DEFAULT_LIMIT = 64 * 1024
PACK_LIMIT = 1024 * 1024  # a factory pack is up to 1 MB; the pack routes check the exact size themselves


class _TooLarge(Exception):
    pass


def limit_for(path: str) -> int:
    if path == "/api/branding/logo":
        return LOGO_LIMIT
    if path == "/api/witness":
        return WITNESS_LIMIT
    return PACK_LIMIT if path.startswith("/api/factory-pack/") else DEFAULT_LIMIT


class BodyLimitMiddleware:
    """Pure ASGI (HTTP only; WebSocket scopes pass straight through)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = limit_for(scope["path"])
        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            return await self._refuse(scope, receive, send, limit)
        seen = 0
        exceeded = False
        started = False

        async def counting_receive():
            nonlocal seen, exceeded
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    exceeded = True
                    raise _TooLarge
            return message

        async def guarded_send(message):
            # FastAPI turns a failed body read into its own 400, so once the limit tripped we swap whatever
            # response the app starts for the 413 and drop the rest of its output.
            nonlocal started
            if exceeded:
                if not started:
                    started = True
                    await self._refuse(scope, receive, send, limit)
                return
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, guarded_send)
        except _TooLarge:
            if not started:
                await self._refuse(scope, receive, send, limit)

    @staticmethod
    async def _refuse(scope, receive, send, limit):
        response = JSONResponse(status_code=413, content={
            "error": "too_large", "message": f"Request body must be at most {limit // 1024} KB"})
        await response(scope, receive, send)
