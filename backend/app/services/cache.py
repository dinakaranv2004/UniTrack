import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Optional

from ..config import settings


class TTLCache:
    def __init__(self, directory: Optional[str] = None) -> None:
        self.directory = Path(directory).expanduser() if directory else None
        self._values: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def _path(self, key: str) -> Optional[Path]:
        if self.directory is None:
            return None
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self.directory / f"{digest}.json"

    def get(self, key: str) -> Any:
        now = time.time()
        with self._lock:
            cached = self._values.get(key)
            if cached is not None:
                expires_at, value = cached
                if expires_at > now:
                    return value
                del self._values[key]

            path = self._path(key)
            if path is None or not path.is_file():
                return None
            payload = json.loads(path.read_text(encoding="utf-8"))
            if payload["expires_at"] <= now:
                path.unlink()
                return None
            value = payload["value"]
            self._values[key] = (payload["expires_at"], value)
            return value

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        expires_at = time.time() + (ttl if ttl is not None else settings.cache_ttl_seconds)
        with self._lock:
            self._values[key] = (expires_at, value)
            path = self._path(key)
            if path is not None:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(
                    json.dumps({"expires_at": expires_at, "value": value}),
                    encoding="utf-8",
                )


cache = TTLCache(os.getenv("MEDIA_CACHE_DIR") or settings.cache_dir)
