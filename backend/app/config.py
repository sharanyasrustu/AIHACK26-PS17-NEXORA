"""Application configuration loaded from environment variables and .env."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(dotenv_path=PROJECT_ROOT / ".env", override=False)


def _get_jwt_secret() -> str:
    env_secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if env_secret:
        return env_secret
    secret_file = PROJECT_ROOT / ".vyora_dev_secret"
    if secret_file.exists():
        return secret_file.read_text(encoding="utf-8").strip()
    generated = secrets.token_urlsafe(32)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


@dataclass(frozen=True)
class Settings:
    """Central configuration for VYORA AI."""

    project_name: str = "VYORA AI"
    version: str = "1.0.0"
    project_root: Path = PROJECT_ROOT
    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL", f"sqlite:///{(PROJECT_ROOT / 'vyora.db').as_posix()}"
        )
    )
    jwt_secret_key: str = field(default_factory=_get_jwt_secret)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "480"))
    confidence_threshold: float = float(os.getenv("CLASSIFICATION_CONFIDENCE_THRESHOLD", "0.55"))
    duplicate_similarity_threshold: float = float(
        os.getenv("DUPLICATE_SIMILARITY_THRESHOLD", "0.72")
    )
    embedding_model_name: str = os.getenv(
        "EMBEDDING_MODEL_NAME", "paraphrase-multilingual-MiniLM-L12-v2"
    )
    uploads_dir: Path = PROJECT_ROOT / "uploads"
    ml_artifacts_dir: Path = PROJECT_ROOT / "ml" / "artifacts"
    cors_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    )


settings = Settings()

