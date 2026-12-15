#!/usr/bin/env python3
# cogs/ai/genai_common.py: Shared constants and helpers for AI cogs.
import asyncio
import logging
import os

import discord
from dotenv import load_dotenv
from utils.intent import FREQUENCY_THRESHOLD, INTENT_IGNORE, evaluate_intent

load_dotenv()
BOT_NAME = os.getenv("BOT_NAME", "Bot")
MEMORY_FILE_PATH = os.getenv("MEMORY_FILE_PATH", "./memory.db")
logger = logging.getLogger("FreesonaBot")
# Debounce + autonomy state
_pending_responses: dict[tuple[int, int], asyncio.Task[None]] = {}
_autonomy_cooldown: dict[int, float] = {}
_autonomy_user_cooldown: dict[int, float] = {}
CHAT_RESPONSE_MODES = {"all", "mentions", "smart"}


def should_respond_in_chat_channel(
    message: discord.Message, bot_user: discord.ClientUser | None, mode: str
) -> bool:
    if mode == "all":
        return True
    is_mention = bot_user is not None and bot_user in message.mentions
    is_reply = (
        bot_user is not None
        and message.reference is not None
        and getattr(message.reference.resolved, "author", None) == bot_user
    )
    if mode == "mentions":
        return is_mention or is_reply
    if mode == "smart":
        return is_mention or is_reply or bool(message.attachments)
    return True


def get_reply_target(
    message: discord.Message, bot_user: discord.ClientUser | None
) -> discord.Message:
    """
    Choose the reply target using the autonomy intent score.

    Messages meeting the default autonomy threshold target themselves;
    low-confidence or ignored messages target the referenced message.
    """
    reference = message.reference
    referenced_message = getattr(reference, "resolved", None)
    if not isinstance(referenced_message, discord.Message):
        return message

    intent = evaluate_intent(message, bot_user)
    if (
        intent.intent == INTENT_IGNORE
        or intent.confidence < FREQUENCY_THRESHOLD["default"]
    ):
        return referenced_message

    return message


def clean_sources_block(sources_text: str, max_length: int = 1024) -> str:
    """
    Convert sources block markdown into a safer list format and clamp length.
    - Strips opaque grounding redirect links from markdown links.
    - Keeps up to 5 entries.
    """
    links = []
    for line in sources_text.splitlines():
        line = line.strip()
        if not line:
            continue
        markdown_link = None
        if line.startswith("-"):
            markdown_link = line[1:].strip()
        if (
            markdown_link
            and markdown_link.startswith("[")
            and "](" in markdown_link
            and markdown_link.endswith(")")
        ):
            text = markdown_link[1 : markdown_link.index("](")]
            url = markdown_link[markdown_link.index("](") + 2 : -1]
            links.append((text, url))
    if not links:
        fallback = sources_text[:max_length].strip()
        return fallback if fallback else "No source links available."
    cleaned_links = []
    current_length = 0
    for text, url in links[:5]:
        if "grounding-api-redirect" in url:
            entry = f"• {text}"
        else:
            entry = f"• [{text}]({url})"
        if current_length + len(entry) + 1 > max_length:
            break
        cleaned_links.append(entry)
        current_length += len(entry) + 1
    return "\n".join(cleaned_links)
