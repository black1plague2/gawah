"""Factories, people and sign-in. See README.md for the wiring and the route-to-role table."""
from .deps import AuthError, auth_error_handler, check_csrf, page_guard, require_csrf, require_role, reviewer_name
from .middleware import AuthMiddleware


def install(app) -> None:
    """Middleware, the error shape, the account routes and the sign-in pages. One call from server/main.py."""
    from pathlib import Path

    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    from .. import config
    from .routes import router

    app.add_middleware(AuthMiddleware)
    app.add_exception_handler(AuthError, auth_error_handler)
    app.include_router(router)
    app.mount("/accounts", StaticFiles(directory=Path(config.WEB_DIR) / "accounts"), name="accounts")
