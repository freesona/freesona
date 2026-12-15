"""Store and retrieve GIFs shared by members of each server."""

import logging
import os
import re
import time

import aiosqlite

logger = logging.getLogger("FreesonaBot")
MEMORY_FILE_PATH = os.getenv("MEMORY_FILE_PATH", "./memory.db")
MAX_GIFS_PER_GUILD = 250
_WORD_PATTERN = re.compile(r"[\w']+", re.UNICODE)


async def init_gif_memory() -> None:
    """Create the per-guild GIF library table and lookup index."""
    async with aiosqlite.connect(MEMORY_FILE_PATH) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS guild_gifs (
                guild_id TEXT NOT NULL,
                gif_url TEXT NOT NULL,
                source_url TEXT NOT NULL DEFAULT '',
                context TEXT NOT NULL DEFAULT '',
                saved_at REAL NOT NULL,
                use_count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (guild_id, gif_url)
            )
            """
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_guild_gifs_recent "
            "ON guild_gifs (guild_id, saved_at DESC)"
        )
        await db.commit()


async def remember_gif(
    guild_id: int,
    gif_url: str,
    source_url: str,
    context: str,
) -> None:
    """Save or refresh a GIF shared in a server."""
    if not gif_url.startswith("https://") or len(gif_url) > 2048:
        return
    if not source_url.startswith("https://"):
        source_url = ""
    try:
        async with aiosqlite.connect(MEMORY_FILE_PATH) as db:
            await db.execute(
                """
                INSERT INTO guild_gifs (
                    guild_id, gif_url, source_url, context, saved_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(guild_id, gif_url) DO UPDATE SET
                    source_url = excluded.source_url,
                    context = CASE WHEN excluded.context = ''
                        THEN guild_gifs.context ELSE excluded.context END,
                    saved_at = excluded.saved_at
                """,
                (
                    str(guild_id),
                    gif_url,
                    source_url,
                    context[:500],
                    time.time(),
                ),
            )
            await db.execute(
                """
                DELETE FROM guild_gifs
                WHERE guild_id = ? AND gif_url NOT IN (
                    SELECT gif_url FROM guild_gifs
                    WHERE guild_id = ?
                    ORDER BY saved_at DESC LIMIT ?
                )
                """,
                (str(guild_id), str(guild_id), MAX_GIFS_PER_GUILD),
            )
            await db.commit()
    except aiosqlite.Error as exc:
        logger.warning("Could not save a GIF for guild %s: %s", guild_id, exc)


async def find_learned_gif(
    guild_id: int, query: str
) -> tuple[str, str] | None:
    """Return the best matching GIF saved from this guild."""
    query_words = {
        word.casefold()
        for word in _WORD_PATTERN.findall(query)
        if len(word) > 2
    }
    if not query_words:
        return None

    try:
        async with aiosqlite.connect(MEMORY_FILE_PATH) as db:
            async with db.execute(
                """
                SELECT gif_url, source_url, context, use_count
                FROM guild_gifs WHERE guild_id = ?
                ORDER BY saved_at DESC LIMIT ?
                """,
                (str(guild_id), MAX_GIFS_PER_GUILD),
            ) as cursor:
                rows = await cursor.fetchall()
    except aiosqlite.Error as exc:
        logger.warning(
            "Could not search learned GIFs for guild %s: %s", guild_id, exc
        )
        return None

    best: tuple[str, str] | None = None
    best_score = 0.0
    for gif_url, source_url, context, use_count in rows:
        context_words = {
            word.casefold() for word in _WORD_PATTERN.findall(context)
        }
        overlap = len(query_words & context_words)
        score = overlap / len(query_words) + min(use_count, 20) * 0.001
        if score > best_score:
            best_score = score
            best = (gif_url, source_url)

    if best is None:
        return None

    try:
        async with aiosqlite.connect(MEMORY_FILE_PATH) as db:
            await db.execute(
                "UPDATE guild_gifs SET use_count = use_count + 1 "
                "WHERE guild_id = ? AND gif_url = ?",
                (str(guild_id), best[0]),
            )
            await db.commit()
    except aiosqlite.Error as exc:
        logger.warning("Could not update GIF use count: %s", exc)
    return best
