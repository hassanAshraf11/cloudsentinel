"""Create private local settings and append missing API keys on upgrade."""
import fcntl
import os
import secrets
import stat
from pathlib import Path

root = Path(__file__).resolve().parents[1]
key_names = ("INGEST_API_KEY",)
path = root / ".env"
try:
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
    fresh = True
except FileExistsError:
    fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW)
    fresh = False

with os.fdopen(fd, "r+", encoding="utf-8") as stream:
    fcntl.flock(stream, fcntl.LOCK_EX)
    if stat.S_IMODE(os.fstat(stream.fileno()).st_mode) != 0o600:
        raise SystemExit("Expected .env mode 0600.")
    if fresh:
        template = (root / ".env.example").read_text()
        for key in ("POSTGRES_ADMIN_PASSWORD", "POSTGRES_PASSWORD", *key_names):
            template = template.replace(f"{key}=\n", f"{key}={secrets.token_urlsafe(48)}\n")
        stream.write(template)
    else:
        body = stream.read()
        values = dict(line.split("=", 1) for line in body.splitlines() if "=" in line and not line.startswith("#"))
        for key in key_names:
            if key in values and not values[key].strip():
                raise SystemExit(f"Empty {key} in .env. Remove its empty line and rerun.")
        missing = [key for key in key_names if key not in values]
        if missing:
            prefix = "\n" if body and not body.endswith("\n") else ""
            stream.write(prefix + "".join(f"{key}={secrets.token_urlsafe(48)}\n" for key in missing))
print("Local configuration ready.")
