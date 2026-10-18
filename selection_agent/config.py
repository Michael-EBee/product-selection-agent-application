import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("runtime")
    public_origin: str = "http://127.0.0.1:8000"
    session_seconds: int = 8 * 60 * 60
    import_reserve_bytes: int = 50_000_000

    def __post_init__(self):
        parsed = urlsplit(self.public_origin)
        if parsed.scheme not in {"http", "https"} or parsed.path or parsed.query or parsed.fragment or parsed.username:
            raise ValueError("Configure an exact HTTP(S) origin without a path or credentials")
        if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Non-local origins require HTTPS")
        if self.session_seconds <= 0:
            raise ValueError("Session lifetime must be positive")

    @property
    def database_path(self) -> Path:
        return self.data_dir.resolve() / "selection.sqlite3"

    @property
    def secure_cookies(self) -> bool:
        return self.public_origin.startswith("https://")

    @classmethod
    def from_env(cls):
        return cls(
            data_dir=Path(os.environ.get("SELECTION_DATA_DIR", "runtime")),
            public_origin=os.environ.get("SELECTION_PUBLIC_ORIGIN", "http://127.0.0.1:8000"),
        )
