from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.deals import photo_upload_rejection

DETAILS = {411: "length_required", 413: "file_too_large"}


class PhotoUploadLimitMiddleware:
    """Reject oversized photo uploads before FastAPI parses (and spools) the multipart body."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = {name.decode("latin-1"): value.decode("latin-1") for name, value in scope["headers"]}
            status = photo_upload_rejection(scope["method"], scope["path"], headers)
            if status is not None:
                response = JSONResponse({"detail": DETAILS[status]}, status_code=status)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
