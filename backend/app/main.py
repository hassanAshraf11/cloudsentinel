from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from app.identity_admin import router as identity_router
from app.dashboard import router as dashboard_router
from app.dashboard_headers import DashboardHeaders

from app.alert_api import router as alert_router
from app.config import get_settings
from app.database import SessionLocal, engine
from app.detection.registry import seed
from app.errors import register_handlers
from app.events import router as event_router
from app.health import router
from app.v2.api import router as v2_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    with SessionLocal.begin() as session:
        seed(session)
    yield
    engine.dispose()


development = get_settings().app_env == "development"
app = FastAPI(
    title="CloudSentinel",
    version="0.8.0",
    lifespan=lifespan,
    docs_url="/docs" if development else None,
    redoc_url=None,
    openapi_url="/openapi.json" if development else None,
)
register_handlers(app)
app.include_router(router)
app.include_router(event_router)
app.include_router(alert_router)
app.include_router(v2_router)
app.add_middleware(DashboardHeaders)
app.mount("/dashboard/static", StaticFiles(directory="dashboard/static"), name="dashboard-static")
app.include_router(dashboard_router)


@app.get("/", include_in_schema=False)
def start():
    return RedirectResponse("/dashboard")

app.include_router(identity_router)
