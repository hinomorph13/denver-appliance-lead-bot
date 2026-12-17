"""SQLite persistence for lead deduplication."""

from datetime import datetime, timezone
from pathlib import Path

import aiosqlite


class LeadDatabase:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._connection: aiosqlite.Connection | None = None

    async def open(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = await aiosqlite.connect(self.path)
        await self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS processed_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                external_id TEXT NOT NULL,
                url TEXT NOT NULL,
                is_lead BOOLEAN NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE (source, external_id)
            )
            """
        )
        await self._connection.commit()

    async def close(self) -> None:
        if self._connection is not None:
            await self._connection.close()
            self._connection = None

    async def is_processed(self, source: str, external_id: str) -> bool:
        connection = self._require_connection()
        async with connection.execute(
            "SELECT 1 FROM processed_posts WHERE source = ? AND external_id = ?",
            (source, external_id),
        ) as cursor:
            return await cursor.fetchone() is not None

    async def mark_processed(
        self, source: str, external_id: str, url: str, is_lead: bool
    ) -> None:
        connection = self._require_connection()
        await connection.execute(
            """
            INSERT INTO processed_posts (source, external_id, url, is_lead, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(source, external_id) DO NOTHING
            """,
            (
                source,
                external_id,
                url,
                is_lead,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        await connection.commit()

    def _require_connection(self) -> aiosqlite.Connection:
        if self._connection is None:
            raise RuntimeError("Database is not open")
        return self._connection
