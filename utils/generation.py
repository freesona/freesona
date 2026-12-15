#!/usr/bin/env python3

# utils/generation.py: Python module.

import asyncio
import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any

from dotenv import load_dotenv

try:
    from google import genai
    from google.genai import types

except ImportError:
    genai = None

    types = None


from providers.base import (
    MalformedResponseError as ProviderMalformedResponseError,
    ProviderError,
    RateLimitError as ProviderRateLimitError,
    ProviderTimeoutError,
    TransientError as ProviderTransientError,
)
from utils.kb_interface import KnowledgeBase
from utils.config import (
    get_kb_top_k,
    get_model_name,
    get_model_temperature,
    get_provider_model,
    get_provider_name,
    load_config,
)
from utils.conversation import (
    add_assistant_message,
    add_user_message,
    get_recent_image_attachments,
)
from utils.interaction import InteractionRequest
from utils.persona import PERSONA_DATA as GLOBAL_PERSONA_DATA
from utils.prompt_builder import build_system_prompt
from utils.providers import generate_text
from utils.security import sanitize_prompt

load_dotenv()


logger = logging.getLogger("FreesonaBot")

RESPONSE_ACTION_INSTRUCTIONS = (
    "When a single emoji reaction would add a natural tone to your reply, "
    "append one standalone control line in this exact format: "
    "[[reaction: 😀]]. If a GIF would add a natural visual reaction, "
    "you may "
    "also append one line like [[gif: slow clap]]. Use only emoji shown in "
    "the server emoji context or standard Unicode emoji. Omit either line "
    "when it would feel unnecessary. Never explain or quote control lines."
)


GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

BOT_NAME = os.getenv("BOT_NAME", "Bot")


PROVIDER = get_provider_name()


# Knowledge base config

KB_TOP_K = get_kb_top_k()

KB_ENABLED = os.getenv("KB_ENABLED", "true").lower() == "true"


# Global state tracking for rate limiting

call_timestamps: list[float] = []


# Split messaging - loaded from config


def _get_split_min_length() -> int:

    return int(load_config().get("generation_split_min_length", 280))


def _get_split_delay_base() -> float:

    return float(load_config().get("generation_split_delay_base", 1.2))


def _get_split_delay_per_char() -> float:

    return float(load_config().get("generation_split_delay_per_char", 0.012))


def _get_split_delay_max() -> float:

    return float(load_config().get("generation_split_delay_max", 3.5))


# Rate limiter - loaded from config


def _get_rate_limit() -> int:

    return int(load_config().get("generation_rate_limit", 5))


# Note: We no longer use Gemini's Interactions API for

# conversation continuity. Conversation history is now managed

# by Freesona's ConversationManager (utils/conversation.py)

# which provides provider-agnostic short-term memory for ALL

# providers. The client is kept for other Gemini-specific

# operations if needed.

client = None

if PROVIDER == "gemini" and genai is not None and GOOGLE_API_KEY:
    client = genai.Client(api_key=GOOGLE_API_KEY)


# ---------------------------------------------------------------------------

# Response types

# ---------------------------------------------------------------------------


@dataclass
class MessageSegment:
    text: str

    delay: float = _get_split_delay_base()

    typing: bool = True

    attachment: str | None = None


@dataclass
class ConversationResponse:
    segments: list[MessageSegment] = field(default_factory=list)

    reactions: list[str] = field(default_factory=list)

    suggested_gif: str | None = None

    @property
    def is_empty(self) -> bool:

        return not self.segments

    def first_text(self) -> str:

        return " ".join(s.text for s in self.segments)


# ---------------------------------------------------------------------------

# Error classes

# ---------------------------------------------------------------------------


class GenerationError(Exception):
    pass


class TransientError(GenerationError):
    pass


class RateLimitError(GenerationError):
    pass


class MalformedResponseError(GenerationError):
    pass


class TimeoutGenerationError(GenerationError):
    pass


def _classify_error(e: Exception) -> GenerationError:

    # Typed provider errors map directly to GenerationError subclasses

    if isinstance(e, ProviderRateLimitError):

        return RateLimitError(str(e))

    if isinstance(e, ProviderTimeoutError):

        return TimeoutGenerationError(str(e))

    if isinstance(e, ProviderTransientError):

        return TransientError(str(e))

    if isinstance(e, ProviderMalformedResponseError):

        return MalformedResponseError(str(e))

    if isinstance(e, ProviderError):

        return GenerationError(str(e))

    # Fall back to string matching for untyped exceptions

    msg = str(e).lower()

    if "429" in msg or "quota" in msg or "rate" in msg:

        return RateLimitError(str(e))

    if "timeout" in msg or "timed out" in msg:

        return TimeoutGenerationError(str(e))

    if "500" in msg or "503" in msg or "internal" in msg:

        return TransientError(str(e))

    return GenerationError(str(e))


_ERROR_MESSAGES: dict[type, str] = {
    RateLimitError: "Maybe pipe down on those requests. Try again in a bit.",
    TimeoutGenerationError: "I lost my train of thought. Try again?",
    TransientError: "Must have been the wind... Try again?",
    MalformedResponseError: "Say what now?",
    GenerationError: "Something went wrong. Try again.",
}


def _user_facing_error(e: GenerationError) -> str:

    return _ERROR_MESSAGES.get(type(e), _ERROR_MESSAGES[GenerationError])


# ---------------------------------------------------------------------------

# Rate limiter

# ---------------------------------------------------------------------------


async def rate_limit():

    global call_timestamps

    now = time.time()

    call_timestamps = [t for t in call_timestamps if now - t < 60]

    if len(call_timestamps) >= _get_rate_limit():
        wait_time = 60 - (now - call_timestamps[0])

        await asyncio.sleep(wait_time)

    call_timestamps.append(time.time())


# ---------------------------------------------------------------------------

# Text splitter + response builder

# ---------------------------------------------------------------------------


def split_into_segments(text: str) -> list[str]:

    if len(text) < _get_split_min_length():
        return [text]

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]

    if len(paragraphs) <= 1:
        sentences = re.split(r"(?<=[.!?])\s+", text)

        chunks: list[str] = []

        current = ""

        for s in sentences:
            if len(current) + len(s) > 220 and current:
                chunks.append(current.strip())

                current = s

            else:
                current = (current + " " + s).strip() if current else s

        if current:
            chunks.append(current.strip())

        return chunks if len(chunks) > 1 else [text]

    return paragraphs


def build_response(text: str) -> ConversationResponse:
    """Construct a ConversationResponse from generated text.

    Args:
        text: The raw text generated by the AI provider.

    Returns:
        ConversationResponse object containing the split segments.
    """
    reaction_matches = re.findall(
        r"\[\[reaction:\s*([^\]]+)\]\]", text, flags=re.IGNORECASE
    )
    gif_matches = re.findall(
        r"\[\[gif:\s*([^\]]+)\]\]", text, flags=re.IGNORECASE
    )
    text = re.sub(
        r"\[\[reaction:\s*[^\]]+\]\]", "", text, flags=re.IGNORECASE
    ).strip()
    text = re.sub(
        r"\[\[gif:\s*[^\]]+\]\]", "", text, flags=re.IGNORECASE
    ).strip()
    segments_text = split_into_segments(text)

    segments = []

    for seg in segments_text:
        delay = min(
            _get_split_delay_base() + len(seg) * _get_split_delay_per_char(),
            _get_split_delay_max(),
        )

        segments.append(MessageSegment(text=seg, delay=delay, typing=True))

    reactions = list(
        dict.fromkeys(
            item.strip() for item in reaction_matches if item.strip()
        )
    )
    suggested_gif = gif_matches[0].strip()[:120] if gif_matches else None
    return ConversationResponse(
        segments=segments,
        reactions=reactions[:2],
        suggested_gif=suggested_gif,
    )


def _strip_reasoning_tags(text: str) -> str:
    """

    Strip reasoning/thinking tags from AI output.



    Some models (especially reasoning models) output their

    thought process in XML-like tags such as <thought>,

    <thinking>, <reasoning>, etc. These should not be shown

    to users.

    """

    # Pattern matches: <thought>...</thought>, <thinking>...</thinking>,

    # <reasoning>...</reasoning>, and self-closing variants like

    # <thought/> or <thought id="1"/>

    reasoning_tags = [
        r"<thought>.*?</thought>",
        r"<thinking>.*?</thinking>",
        r"<reasoning>.*?</reasoning>",
        r"<reflection>.*?</reflection>",
        r"<analysis>.*?</analysis>",
        r"<internal_monologue>.*?</internal_monologue>",
        r"<scratchpad>.*?</scratchpad>",
        # Self-closing tags (with optional attributes)
        r"<thought(?:\s[^>]*)?\s*/>",
        r"<thinking(?:\s[^>]*)?\s*/>",
        r"<reasoning(?:\s[^>]*)?\s*/>",
        r"<reflection(?:\s[^>]*)?\s*/>",
        r"<analysis(?:\s[^>]*)?\s*/>",
        r"<internal_monologue(?:\s[^>]*)?\s*/>",
        r"<scratchpad(?:\s[^>]*)?\s*/>",
    ]

    for pattern in reasoning_tags:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE | re.DOTALL)

    # Clean up any extra whitespace left by removed tags

    text = re.sub(r"\n\s*\n\s*\n", "\n\n", text)  # Max 2 consecutive newlines

    text = text.strip()

    return text


def clean_text(text: str, limit: int = 4000) -> str:

    # Strip reasoning tags first

    text = _strip_reasoning_tags(text)

    if len(text) <= limit:
        return text

    cut = text[:limit]

    last_dot = cut.rfind(".")

    if last_dot > 1000:
        return cut[: last_dot + 1]

    return cut


# ---------------------------------------------------------------------------

# Knowledge Base Retrieval

# ---------------------------------------------------------------------------


async def retrieve_knowledge_context(
    query: str,
    persona: str,
    top_k: int = KB_TOP_K,
    kb: KnowledgeBase | None = None,
) -> str:
    """

    Retrieves relevant knowledge base entries for the given

    persona and query.



    Args:

        query: The user's message/query to search for.

        persona: The active persona identifier.

        top_k: Maximum number of entries to retrieve.

        kb: Optional knowledge base implementation. Defaults to

            ChromaKnowledgeBase.



    Returns:

        Formatted knowledge context string, or empty string

        if disabled/no results.

    """

    if not KB_ENABLED:
        return ""

    if not persona or not persona.strip():
        return ""

    if kb is None:
        from utils.kb_interface import ChromaKnowledgeBase

        kb = ChromaKnowledgeBase()

    try:
        # Run query off-thread to avoid blocking

        entries = await asyncio.to_thread(
            kb.query, query, limit=top_k, persona=persona
        )

        if not entries:
            return ""

        # Format entries as context

        lines = ["Relevant Canonical Context"]

        for i, entry in enumerate(entries, 1):
            meta = entry.get("metadata", {})

            document = entry.get("document", "").strip()

            source = meta.get("source", "unknown")

            entry_type = meta.get("entry_type", "unknown")

            scene = meta.get("scene", "")

            speaker = meta.get("speaker", "")

            chapter = meta.get("chapter", "")

            timestamp = meta.get("timestamp", "")

            canon_level = meta.get("canon_level", "")

            context_parts = [f"{i}. {document}"]

            details = []

            if source and source != "unknown":
                details.append(f"Source: {source}")

            if entry_type and entry_type != "unknown":
                details.append(f"Type: {entry_type}")

            if scene:
                details.append(f"Scene: {scene}")

            if speaker:
                details.append(f"Speaker: {speaker}")

            if chapter:
                details.append(f"Chapter: {chapter}")

            if timestamp:
                details.append(f"Timestamp: {timestamp}")

            if canon_level:
                details.append(f"Canon: {canon_level}")

            if details:
                context_parts.append(f"   ({', '.join(details)})")

            lines.extend(context_parts)

        return "\n".join(lines)

    except (RuntimeError, ValueError, OSError) as e:
        logger.warning(f"Knowledge base retrieval failed: {e}")

        return ""


# ---------------------------------------------------------------------------

# Core generation

# ---------------------------------------------------------------------------


async def generate(
    prompt: dict[str, Any] | str | None,
    *,
    current_persona: str,
    channel_id: int | None = None,
    guild_id: int | None = None,
    user_id: int | None = None,
    share_conversation_across_channels: bool = False,
    message_id: int | None = None,
    apply_persona: bool = True,
    instruction_prefix: str = "",
    enable_response_actions: bool = False,
    username: str = "",
    attachments: list[tuple[bytes, str]] | None = None,
    persona_id: str = "",
    guild_world_accessor: Any = None,
) -> ConversationResponse:

    await rate_limit()

    # Extract content and metadata from prompt dict (payload from listener)

    if isinstance(prompt, dict):
        text = prompt.get("content", "")

        mentions = prompt.get("mentions", [])

        reply = prompt.get("reply")

        embeds = prompt.get("embeds", [])

    else:
        text = prompt or ""

        mentions = []

        reply = None

        embeds = []

    text = sanitize_prompt(text)
    if enable_response_actions:
        instruction_prefix = "\n\n".join(
            part
            for part in (instruction_prefix, RESPONSE_ACTION_INSTRUCTIONS)
            if part
        )
    conversation_channel_id = (
        None if share_conversation_across_channels else channel_id
    )

    image_reference = re.search(
        r"\b(?:same|that|this|earlier|previous|before|uploaded)\b.{0,40}"
        r"\b(?:image|photo|picture|worksheet|diagram|screenshot)\b|"
        r"\b(?:image|photo|picture|worksheet|diagram|screenshot)\b.{0,40}"
        r"\b(?:same|that|this|earlier|previous|before|uploaded)\b",
        text,
        re.IGNORECASE,
    )

    if (
        not attachments
        and image_reference
        and guild_id
        and (channel_id or share_conversation_across_channels)
        and user_id
    ):
        attachments = await get_recent_image_attachments(
            guild_id, conversation_channel_id, user_id
        )
        if not attachments:
            limitation = (
                "The user refers to an image from earlier in the "
                "conversation, "
                "but its original image data is no longer available. "
                "Be honest "
                "about this; do not imply they never uploaded it."
            )
            instruction_prefix = "\n\n".join(
                part for part in (instruction_prefix, limitation) if part
            )

    # Add user message to conversation history (short-term memory)

    if guild_id and user_id and (
        channel_id or share_conversation_across_channels
    ):
        await add_user_message(
            guild_id,
            conversation_channel_id,
            user_id,
            text,
            message_id,
            username,
            mentions,
            reply,
            embeds,
            attachments,
        )

    # Build system prompt using PromptBuilder (includes conversation history

    # via ConversationHistoryProvider)

    persona = await build_system_prompt(
        current_persona=current_persona,
        persona_id=persona_id,
        guild_id=guild_id,
        channel_id=channel_id,
        share_conversation_across_channels=(
            share_conversation_across_channels
        ),
        user_id=user_id,
        username=username,
        apply_persona=apply_persona,
        instruction_prefix=instruction_prefix,
        kb_enabled=KB_ENABLED,
        kb_top_k=KB_TOP_K,
        user_message=text,
        persona_data=GLOBAL_PERSONA_DATA,
        guild_world_accessor=guild_world_accessor,
    )

    try:
        provider_name = get_provider_name()

        current_model = get_provider_model() or get_model_name()

        current_temperature = get_model_temperature()

        # All providers now use the same stateless generate_text

        # interface. Conversation history is injected via the system

        # prompt (ConversationHistoryProvider), NOT via provider-

        # specific APIs like Gemini's Interactions API. This makes

        # providers completely stateless and interchangeable.

        # Get previous interaction ID for multi-turn support

        previous_interaction_id = None

        if guild_id and user_id and (
            channel_id or share_conversation_across_channels
        ):
            from utils.conversation import get_last_interaction_id

            previous_interaction_id = await get_last_interaction_id(
                guild_id, conversation_channel_id, user_id
            )

        output = generate_text(
            text,
            system_prompt=persona,
            provider=provider_name,
            model=current_model,
            max_output_tokens=2048,
            temperature=current_temperature,
            attachments=attachments,
            instruction_prefix=instruction_prefix,
            username=username,
            user_id=user_id,
            extra_payload=(
                {"previous_interaction_id": previous_interaction_id}
                if previous_interaction_id
                else None
            ),
        )

        # Handle new return type (tuple of output_text, interaction_id)

        output_text = "Something went wrong."

        interaction_id: str | None = None

        if isinstance(output, tuple) and len(output) == 2:
            output_text, interaction_id = output

            if not isinstance(output_text, str):
                output_text = str(output_text)

        else:
            output_text = output or "Something went wrong."

        # Store interaction ID for next turn

        if (
            interaction_id
            and guild_id
            and user_id
            and (channel_id or share_conversation_across_channels)
        ):
            from utils.conversation import set_last_interaction_id

            await set_last_interaction_id(
                guild_id,
                conversation_channel_id,
                user_id,
                interaction_id,
            )

        # Strip reasoning tags before storing in conversation history

        output_text = _strip_reasoning_tags(output_text or "")

        response = build_response(
            clean_text(output_text or "Something went wrong.")
        )

        # Add assistant response to conversation history

        if (
            guild_id
            and user_id
            and response.first_text()
            and (channel_id or share_conversation_across_channels)
        ):
            await add_assistant_message(
                guild_id,
                conversation_channel_id,
                user_id,
                response.first_text(),
            )

        return response

    except Exception as e:
        logger.error(f"Generation error: {e}")

        raise _classify_error(e) from e


async def safe_generate(*args, **kwargs) -> ConversationResponse:
    """Safely generate a response, handling provider errors.

    Args:
        *args, **kwargs: Passed through to the underlying generate function.

    Returns:
        ConversationResponse containing the generated text or an error message.
    """
    try:
        if args and isinstance(args[0], InteractionRequest):
            if len(args) != 1:
                raise TypeError("safe_generate accepts one InteractionRequest")
            unexpected = set(kwargs) - {"guild_world_accessor"}
            if unexpected:
                names = ", ".join(sorted(unexpected))
                raise TypeError(
                    f"Unexpected InteractionRequest options: {names}"
                )

            request = args[0]
            prompt = {
                "content": request.content,
                "mentions": request.mentions,
                "reply": request.reply,
                "embeds": request.embeds,
            }
            return await generate(
                prompt,
                current_persona=request.current_persona,
                channel_id=request.channel_id,
                guild_id=request.guild_id,
                user_id=request.user_id,
                share_conversation_across_channels=(
                    request.share_conversation_across_channels
                ),
                message_id=request.message_id,
                apply_persona=request.apply_persona,
                instruction_prefix=request.instruction_prefix,
                enable_response_actions=request.enable_response_actions,
                username=request.username,
                attachments=request.attachments,
                persona_id=request.persona_id,
                guild_world_accessor=kwargs.get("guild_world_accessor"),
            )

        return await generate(*args, **kwargs)

    except GenerationError as e:
        return build_response(_user_facing_error(e))

    except (RuntimeError, ValueError, OSError) as e:
        logger.error(f"Unexpected error in safe_generate: {e}")

        return build_response("Something went wrong. Try again.")


__all__ = [
    "ConversationResponse",
    "build_response",
    "retrieve_knowledge_context",
    "safe_generate",
]
