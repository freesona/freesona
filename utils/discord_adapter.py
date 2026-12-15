#!/usr/bin/env python3
# utils/discord_adapter.py: Discord-specific helpers for sending responses
# and extracting attachments. Keeps Discord types out of the generation layer.


import asyncio
import logging

import discord

from utils.generation import ConversationResponse

logger = logging.getLogger("FreesonaBot")


async def send_response(
    response: ConversationResponse,
    channel: discord.abc.Messageable,
    *,
    reply_to: discord.Message | None = None,
) -> None:
    """Send a formatted response to a Discord channel.

    Args:
        response: ConversationResponse containing message segments.
        channel: Discord channel or messageable target.
        reply_to: Optional message to reply to.
    """

    segments = [s for s in response.segments if s.text.strip()]
    first_sent_message: discord.Message | None = (
        reply_to if not segments and response.reactions else None
    )
    if (
        not segments
        and not response.reactions
        and not response.suggested_gif
    ):
        return
    for i, segment in enumerate(segments):
        if segment.typing and segment.delay > 0:
            async with channel.typing():
                await asyncio.sleep(segment.delay)

        try:
            if i == 0 and reply_to is not None:
                first_sent_message = await _send_first_segment_with_reply(
                    channel, segment.text, reply_to
                )

            else:
                sent_message = await channel.send(segment.text)
                if first_sent_message is None:
                    first_sent_message = sent_message

        except discord.Forbidden:
            # Stop sending when Forbidden error occurs (e.g., lack of
            # permissions).

            return

    reaction_target = reply_to or first_sent_message
    if reaction_target is not None:
        for reaction in response.reactions[:2]:
            try:
                await reaction_target.add_reaction(reaction)
            except (discord.DiscordException, ValueError) as exc:
                logger.warning(
                    "Could not add response reaction %r: %s", reaction, exc
                )

    if response.suggested_gif:
        from utils.gif_provider import search_gif
        from utils.config import load_config

        if load_config().get("gif_responses_enabled", True):
            guild = getattr(channel, "guild", None)
            gif = await search_gif(
                response.suggested_gif,
                guild_id=getattr(guild, "id", None),
            )
            if gif:
                source = f"\n{gif.source_url}" if gif.source_url else ""
                try:
                    await channel.send(f"{gif.gif_url}{source}")
                except discord.Forbidden:
                    return


async def _send_first_segment_with_reply(
    channel: discord.abc.Messageable,
    text: str,
    reply_to: discord.Message,
) -> discord.Message:
    """Send the first segment as a reply and return the created message."""

    try:
        return await reply_to.reply(text)

    except discord.NotFound:
        # Message was deleted or is inaccessible; fall back to regular send

        logger.debug(
            "Reply target message not found, falling back to channel.send"
        )

        return await channel.send(text)


async def extract_attachments(
    message: discord.Message | None,
    attachment: discord.Attachment | None = None,
    *additional_attachments: discord.Attachment,
) -> list[tuple[bytes, str]]:
    """Extract attachments from a Discord message.

    Args:
        message: Discord message object possibly containing attachments.
        attachment: First attachment provided as a slash-command option.
        additional_attachments: Additional slash-command attachments.

    Returns:
        List of (bytes, mime_type) tuples for each attachment.
    """

    message_attachments = message.attachments if message else []
    all_attachments = list(message_attachments)
    for selected_attachment in (attachment, *additional_attachments):
        if (
            selected_attachment is not None
            and selected_attachment not in all_attachments
        ):
            all_attachments.append(selected_attachment)

    if not all_attachments:
        return []

    results = []

    for att in all_attachments:
        mime = att.content_type or ""

        mime_base = mime.split(";")[0].strip()

        try:
            data = await att.read()

            results.append((data, mime_base))

        except (discord.HTTPException, OSError, asyncio.TimeoutError) as e:
            logger.error(f"Failed to read attachment {att.filename}: {e}")

    return results
