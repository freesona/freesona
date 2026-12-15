"""Search GIFs for Discord responses."""

import asyncio
import logging
import os
import re
from dataclasses import dataclass

import aiohttp

logger = logging.getLogger("FreesonaBot")
_GIF_URL_PATTERN = re.compile(
    r"^https://media\.gifs\.so/assets/[a-f0-9]{64}\.gif$"
)


@dataclass(frozen=True)
class GifResult:
    gif_url: str
    source_url: str


async def search_gif(
    query: str, guild_id: int | None = None
) -> GifResult | None:
    """Return a matching server GIF or search gifs.so for one."""
    query = query.strip()[:120]
    if not query:
        return None

    if guild_id is not None:
        from utils.gif_memory import find_learned_gif

        learned = await find_learned_gif(guild_id, query)
        if learned:
            return GifResult(gif_url=learned[0], source_url=learned[1])

    headers = {}
    api_key = os.getenv("GIFS_SO_API_KEY", "").strip()
    if api_key:
        headers["x-api-key"] = api_key

    timeout = aiohttp.ClientTimeout(total=8)
    try:
        async with (
            aiohttp.ClientSession(timeout=timeout) as session,
            session.get(
                "https://gifs.so/api/rest/gifs",
                params={"query": query, "limit": 1},
                headers=headers,
            ) as response,
        ):
            response.raise_for_status()
            data = await response.json()
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
        logger.warning("GIF search failed: %s", exc)
        return None

    items = data.get("items", []) if isinstance(data, dict) else []
    if not isinstance(items, list):
        return None

    for item in items:
        if not isinstance(item, dict):
            continue
        gif_url = item.get("gifUrl")
        source_url = item.get("sourceUrl", "")
        if isinstance(gif_url, str) and _GIF_URL_PATTERN.fullmatch(gif_url):
            if not (
                isinstance(source_url, str)
                and source_url.startswith("https://gifs.so/")
            ):
                source_url = ""
            return GifResult(
                gif_url=gif_url,
                source_url=source_url,
            )
    return None
