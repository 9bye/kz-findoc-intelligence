"""Async SQLAlchemy engine, Neon SSL normalization, and safe migration helpers."""

import logging
import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import anyio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from invoice_intelligence.db.models import Base

logger = logging.getLogger("invoice_intelligence.db")

_FALLBACK_ALEMBIC_HEAD = "0006_rate_limit_events"
_MIGRATION_ADVISORY_LOCK_ID = 83910421


@lru_cache(maxsize=1)
def get_alembic_head_revision() -> str:
    """Resolve the current Alembic head revision dynamically from ``alembic/versions``."""
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        repo_root = _find_alembic_root()
        cfg = Config(str(repo_root / "alembic.ini"))
        cfg.set_main_option("script_location", str(repo_root / "alembic"))
        head = ScriptDirectory.from_config(cfg).get_current_head()
        if head:
            return str(head)
    except Exception:
        logger.warning("Could not resolve Alembic head dynamically; using fallback.")
    return _FALLBACK_ALEMBIC_HEAD


LATEST_ALEMBIC_REVISION = get_alembic_head_revision()


def normalize_async_database_url(database_url: str) -> tuple[str, dict[str, object]]:
    """Normalize PostgreSQL URLs (including Neon/Supabase) for ``asyncpg``.

    Rewrites ``postgres://`` and ``postgresql://`` to ``postgresql+asyncpg://`` and
    translates libpq-only query parameters (``sslmode``, ``channel_binding``) into
    ``asyncpg`` ``connect_args``.
    """
    raw = (database_url or "").strip()
    if raw.startswith("sqlite"):
        return raw, {}

    if raw.startswith("postgres://"):
        raw = "postgresql+asyncpg://" + raw[len("postgres://") :]
    elif raw.startswith("postgresql://"):
        raw = "postgresql+asyncpg://" + raw[len("postgresql://") :]

    parts = urlsplit(raw)
    query_pairs = parse_qsl(parts.query, keep_blank_values=True)
    filtered_pairs: list[tuple[str, str]] = []
    connect_args: dict[str, object] = {}

    for key, value in query_pairs:
        low_key = key.casefold()
        low_val = value.casefold()
        if low_key == "sslmode":
            if low_val in ("require", "verify-ca", "verify-full"):
                connect_args["ssl"] = True
            continue
        if low_key == "channel_binding":
            continue
        if low_key == "ssl" and low_val in ("true", "1", "require"):
            connect_args["ssl"] = True
            continue
        filtered_pairs.append((key, value))

    if parts.hostname and "-pooler." in parts.hostname:
        connect_args["statement_cache_size"] = 0

    clean_url = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(filtered_pairs), parts.fragment)
    )
    return clean_url, connect_args


def create_engine_and_sessionmaker(
    database_url: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Create an async SQLAlchemy engine and session factory for the given URL."""
    clean_url, connect_args = normalize_async_database_url(database_url)
    kwargs: dict[str, object] = {}
    if not clean_url.startswith("sqlite"):
        kwargs["pool_pre_ping"] = True
    if connect_args:
        kwargs["connect_args"] = connect_args
    engine = create_async_engine(clean_url, **kwargs)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    return engine, session_factory


async def init_db(engine: AsyncEngine) -> None:
    """Create all ORM tables (convenience helper for tests; production uses Alembic)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def _find_alembic_root() -> Path:
    candidates = [
        Path(__file__).resolve().parents[3],
        Path.cwd(),
        Path("/var/task"),
    ]
    for candidate in candidates:
        if (candidate / "alembic.ini").is_file():
            return candidate
    raise FileNotFoundError("Could not locate alembic.ini")


def _run_alembic_upgrade_sync(database_url: str) -> None:
    from alembic.config import Config

    from alembic import command

    repo_root = _find_alembic_root()
    alembic_ini = repo_root / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("script_location", str(repo_root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")


async def _current_alembic_revision(conn) -> str | None:
    try:
        exists_res = await conn.execute(text("SELECT to_regclass('public.alembic_version')"))
        if exists_res.scalar() is None:
            return None
        res = await conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1"))
        row = res.first()
        return str(row[0]) if row and row[0] else None
    except Exception:
        try:
            await conn.rollback()
        except Exception:
            pass
        return None


async def check_db_readiness(engine: AsyncEngine) -> tuple[bool, str | None, str | None]:
    """Verify DB connectivity and (on PostgreSQL) that Alembic is at head revision."""
    expected = None if engine.dialect.name == "sqlite" else get_alembic_head_revision()
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            if engine.dialect.name == "sqlite":
                return True, "sqlite", None
            current = await _current_alembic_revision(conn)
            return current == expected, current, expected
    except Exception:
        return False, None, expected


async def ensure_migrations_up_to_date(database_url: str) -> None:
    """Idempotently run Alembic ``upgrade head`` when behind the latest revision.

    Uses a PostgreSQL advisory lock to prevent concurrent serverless cold starts
    from racing on DDL migrations.
    """
    target_revision = get_alembic_head_revision()
    clean_url, connect_args = normalize_async_database_url(database_url)
    if clean_url.startswith("sqlite"):
        await anyio.to_thread.run_sync(_run_alembic_upgrade_sync, database_url)
        return

    migration_url = (os.getenv("DATABASE_URL_UNPOOLED") or "").strip() or database_url
    mig_clean_url, mig_connect_args = normalize_async_database_url(migration_url)

    engine = create_async_engine(
        mig_clean_url,
        poolclass=NullPool,
        connect_args=mig_connect_args,
        execution_options={"isolation_level": "AUTOCOMMIT"},
    )
    try:
        async with engine.connect() as conn:
            current = await _current_alembic_revision(conn)
            if current == target_revision:
                return
            await conn.execute(
                text("SELECT pg_advisory_lock(:lock_id)"),
                {"lock_id": _MIGRATION_ADVISORY_LOCK_ID},
            )
            try:
                current_after_lock = await _current_alembic_revision(conn)
                if current_after_lock == target_revision:
                    return
                logger.info(
                    "Running Alembic upgrade head (current=%s target=%s)",
                    current_after_lock,
                    target_revision,
                )
                await anyio.to_thread.run_sync(_run_alembic_upgrade_sync, migration_url)
            finally:
                await conn.execute(
                    text("SELECT pg_advisory_unlock(:lock_id)"),
                    {"lock_id": _MIGRATION_ADVISORY_LOCK_ID},
                )
    finally:
        await engine.dispose()
