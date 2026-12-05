import os
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_URL = "http://127.0.0.1:8000/api/v1/events"


def credential(name: str) -> str:
    value = os.environ.get(name)
    if value is None:
        path = ROOT / ".env"
        if path.is_file():
            if path.stat().st_mode & 0o077:
                raise ValueError("Project .env must be private.")
            with path.open(encoding="utf-8") as settings:
                for line in settings:
                    if line.startswith(name + "="):
                        value = line.rstrip("\n").split("=", 1)[1]
                        break
    if not value:
        raise ValueError(f"Missing configuration for {name}.")
    return value


def endpoint():
    url = urlsplit(os.environ.get("EVENT_API_URL", DEFAULT_URL))
    if (url.scheme != "http" or url.hostname != "127.0.0.1" or url.username is not None
            or url.query or url.fragment or url.path != "/api/v1/events"):
        raise ValueError("Expected a local HTTP ingestion endpoint on 127.0.0.1.")
    return url
