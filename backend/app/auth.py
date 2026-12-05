from hmac import compare_digest
from typing import Annotated

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader
from pydantic import SecretStr

from app.config import get_settings

sender_header = APIKeyHeader(name="X-API-Key", scheme_name="IngestionKey", auto_error=False)

def verify(value: str | None, expected: SecretStr) -> None:
    if not compare_digest((value or "").encode(), expected.get_secret_value().encode()):
        raise HTTPException(401, "Invalid or missing API key.")


def require_sender(key: Annotated[str | None, Security(sender_header)]):
    verify(key, get_settings().ingest_api_key)


from app import dashboard_sessions as accounts
from fastapi import Request


def require_reader(request: Request):
    return accounts.require_view(request)


def require_manager(request: Request):
    accounts.csrf(request)
    return accounts.require_role(request)
