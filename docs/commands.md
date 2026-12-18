# Command Reference

This document follows ASD-STE100 Simplified Technical English.

Default prefix is `~`. Change it with `~prefix <symbol>`. Most commands work as both prefix and slash commands. `/setpersona` and `/autonomy` are slash-only because they use Discord UI interactions.

## AI Commands

AI commands are organized by command type in dedicated AI cog modules (`genai_generation`, `genai_persona`, `genai_memory`, `genai_channel`, `genai_autonomy`) and loaded through the aggregate `cogs.ai.genai` extension.

| Command                                                   | Action                                                                                          | Permissions   |
| :-------------------------------------------------------- | :---------------------------------------------------------------------------------------------- | :------------ |
| `~write <prompt>` (`/write`, alias `~w`)                  | Structured output using active persona; slash command accepts an optional file attachment       | Anyone        |
| `~ask <question>` (`/ask`, alias `~a`)                    | Conversational response using active persona; slash command accepts an optional file attachment | Anyone        |
| `~search <query>` (`/search`, alias `~s`)                 | Web search with AI summary                                                                      | Anyone        |
| `~separate <url>` (`/separate`, aliases `~sep`, `~stems`) | Vocal/instrumental separation via MVSEP                                                         | Anyone        |
| `/kbsearch <query> [persona] [limit]`                     | Search the local ChromaDB knowledge base                                                        | Administrator |
| `/kbadd <title> [content] [attachment]`                   | Add text or a PDF/EPUB/TXT/JSON/MD attachment to the local knowledge base (opens metadata modal) | Administrator |
| `/kblist [persona] [limit]`                               | List the newest knowledge base entries                                                          | Administrator |
| `/kbdelete <id>`                                          | Delete a knowledge base entry by ID                                                             | Administrator |
| `/kbpersona <persona> [limit]`                            | List all knowledge entries for a specific persona                                               | Administrator |

---

### `/kbadd` Metadata Fields

The `/kbadd` command accepts text or a supported attachment. It supports
PDF, EPUB, TXT, JSON, and MD files. The command auto-fills the title from the
attachment name or file metadata when the user does not provide one.

The command opens a review modal before ingestion. This modal lets the
administrator confirm the final metadata before the record is saved.

For EPUB files, Freesona reads XHTML files in the book's reading order and
extracts their text. It keeps detected chapter headings. When the document is
split into chunks, the chapter heading is stored with each chunk. Freesona can
also use the EPUB title and author metadata when those values exist.

EPUB extraction requires readable text in the book. It does not perform OCR on
scanned page images.

Freesona assigns a speaker only when a line has a recognized `Name: text`
prefix. It does not infer a speaker from a quote or its context. Other lines
remain unattributed and use the selected entry type, which defaults to
`narration`.

**Required:**
| Field | Description | Example |

| -------     | -------------                                                                   | ---------                      |
| Persona ID  | Persona identifier                                                              | `chisato_nishikigi`            |
| Source      | Original source reference                                                       | `Episode 06`                   |
| Source Type | `anime`, `novel`, `manga`, `game`, `guidebook`, `interview`, `website`, `other` | `anime`                        |
| Entry Type  | `dialogue`, `narration`, `event`, `relationship`, `description`                 | `dialogue`                     |
| Topics      | Comma-separated semantic topics                                                 | `friendship, optimism, coffee` |

**Optional:**
| Field | Description | Example |

| -------     | -------------                                                | ---------                      |
| Scene       | Scene/location description                                   | `Aquarium visit`               |
| Speaker     | Speaking character (auto-sets entry_type to dialogue)        | `Chisato`                      |
| Episode     | Episode number                                               | `06`                           |
| Chapter     | Chapter number/title                                         | `Chapter 12`                   |
| Timestamp   | Source timestamp                                             | `2023-01-15` or `S01E06 12:34` |
| Canon Level | `canon`, `semi-canon`, `non-canon`, `headcanon`, `alternate` | `canon`                        |
| Tags        | Comma-separated additional tags                              | `canon, emotional, key_moment` |

The command prefers `DEFAULT_PERSONA_ID` when the user does not supply a persona.
The resolved title, source, and source type pre-fill the modal to reduce typing.

Knowledge Base records are validated and persisted by
`utils/knowledge_base.py` in SQLite. New records are also indexed in ChromaDB
as a secondary index; an unavailable index does not discard the SQLite record.

## Conversion and Utility Commands

The optional `conversion` module loads `cogs.conversion.delphitools` and calls the
`delphitools` CLI. Majority of Delphitools commands are available as prefix commands. Twenty-five of them are also grouped under the slash command
`/tools` to stay within Discord's 100 global slash-command limit:

| Command        | Action                                                                                    | Permissions |
| :------------- | :---------------------------------------------------------------------------------------- | :---------- |
| `~imgconvert`  | Convert an attached image to PNG, JPG, WebP, GIF, BMP, TIFF, or ICO, with optional resize | Anyone      |
| `~watermark`   | Add text watermark to an attached image                                                   | Anyone      |
| `~palette`     | Generate a color palette using a selected strategy                                        | Anyone      |
| `~colorblind`  | Simulate protanopia, deuteranopia, tritanopia, or achromatopsia on an image               | Anyone      |
| `~qrgen`       | Generate a QR code from text                                                              | Anyone      |
| `~barcodegen`  | Generate a Code128, EAN13, or QR barcode                                                  | Anyone      |
| `~unitconvert` | Convert a numeric value between units                                                     | Anyone      |
| `~encode`      | Encode text as Base64, hexadecimal, or URL data                                           | Anyone      |
| `~decode`      | Decode Base64, hexadecimal, or URL data                                                   | Anyone      |
| `~hash`        | Generate an MD5, SHA-1, or SHA-256 hash                                                   | Anyone      |

The module requires the Delphitools executable. Each command applies the
configured subprocess timeout and Discord upload-size limit. Set
`DELPHITOOLS_EXECUTABLE` to the executable name or full path. The bot process
must be able to access the executable.
The interactive `/help` menu lists Delphitools commands under the **Tools**
category. Use `dt <command> --help` to show the options for a Delphitools
command. The bot commands in the table above are the commands that Freesona
exposes in Discord.

---

## RSS / News

| Command                      | Action                                          | Permissions   |
| :--------------------------- | :---------------------------------------------- | :------------ |
| `/rss latest <feed>`         | Show latest items from an RSS/Atom feed         | Anyone        |
| `/rss list`                  | List configured RSS feeds and auto-post channel | Anyone        |
| `/rss add <name> <url>`      | Add or update an RSS feed                       | Administrator |
| `/rss remove <name>`         | Remove an RSS feed                              | Administrator |
| `/rss setchannel <#channel>` | Set RSS auto-post channel                       | Administrator |
| `/rss clearchannel`          | Disable RSS auto-posting                        | Administrator |

## Conversation Channel

| Command                          | Action                                                  | Permissions   |
| :------------------------------- | :------------------------------------------------------ | :------------ |
| `/setchannel #channel`           | Set the AI conversation channel                         | Administrator |
| `/clearchannel`                  | Remove the conversation channel                         | Administrator |
| `/clearmemory`                   | Clear conversation history for this server              | Administrator |
| `/chatmode <all/mentions/smart>` | Set when the bot replies in the conversation channel    | Administrator |

The bot responds to messages in the configured conversation channel. `all` replies to every message; `mentions` replies only to direct mentions and replies to the bot; `smart` also responds to messages with attachments.

## Persona & Memory

| Command                                                           | Action                                                                 | Permissions                |
| :---------------------------------------------------------------- | :--------------------------------------------------------------------- | :------------------------- |
| `/setpersona`                                                     | Open the button-based persona editor                                   | Bot Owner                  |
| `/personalock` (`~personalock`, alias `~plock`)                   | Lock persona against changes                                           | Bot Owner                  |
| `/personaunlock` (`~personaunlock`, alias `~pulock`)              | Unlock persona                                                         | Bot Owner                  |
| `/personasave <name>` (`~personasave`, alias `~psave`)            | Save current persona as a preset                                       | Bot Owner                  |
| `/personaload <name>` (`~personaload`, alias `~pload`)            | Load a saved persona preset                                            | Bot Owner                  |
| `/personalist` (`~personalist`, alias `~plist`)                   | List saved persona presets                                             | Bot Owner                  |
| `/personadelete <name>` (`~personadelete`, alias `~pdel`)         | Delete a saved persona preset                                          | Bot Owner                  |
| `/debugpersona` (`~debugpersona`, alias `~pdeb`)                  | Show active persona, last prompt, provider/model, lock state, autonomy | Bot Owner                  |
| `/personareload` (`~personareload`, alias `~preload`)             | Reload persona from JSON file without rebooting                        | Bot Owner                  |
| `/memorylist [user]` (`~memorylist`, alias `~meml`)               | List long-term memory facts for a user                                 | User (own) / Administrator |
| `/memoryclear [user]` (`~memoryclear`, alias `~memcl`)            | Clear long-term memory facts for a user                                | User (own) / Administrator |
| `/memorydelete <index> [user]` (`~memorydelete`, alias `~memdel`) | Delete a specific memory fact by list number                           | User (own) / Administrator |
| `/migrate` (`~migrate`)                                           | Migrate legacy JSON memory to SQLite                                   | Administrator              |

## Runtime Controls

Commands are organized by granular system cogs (`cogs/system/*.py`). All are owner or administrator only unless noted.

### Module Management (`cogs/system/module.py`)

| Command                  | Action                                        | Permissions   |
| :----------------------- | :-------------------------------------------- | :------------ |
| `/module list`           | List enabled/disabled modules with load state | Administrator |
| `/module enable <name>`  | Enable and load a module                      | Administrator |
| `/module disable <name>` | Disable and unload a module                   | Administrator |
| `/module reload <name>`  | Reload an enabled module                      | Administrator |

### Model Management (`cogs/system/model.py`)

| Command                      | Action                                 | Permissions |
| :--------------------------- | :------------------------------------- | :---------- |
| `/model show`                | Show the active provider and model     | Bot Owner   |
| `/model set <name>`          | Set the active model (autocomplete)    | Bot Owner   |
| `/model reset`               | Reset to the environment/default model | Bot Owner   |
| `/model temperature <value>` | Set model temperature (0.0–2.0)        | Bot Owner   |
| `/model temperature_reset`   | Reset temperature to default (0.7)     | Bot Owner   |

### Provider Management (`cogs/system/provider.py`)

| Command                | Action                                                                                       | Permissions |
| :--------------------- | :------------------------------------------------------------------------------------------- | :---------- |
| `/provider show`       | Show the active AI provider                                                                  | Bot Owner   |
| `/provider set <name>` | Set the active provider (`gemini`, `openai`, `ollama`, `nim`, `azure`, `groq`, `openrouter`) | Bot Owner   |
| `/provider reset`      | Reset provider to the environment/default                                                    | Bot Owner   |

### Core System Commands (`cogs/system/core.py`)

| Command             | Action                                                                                     | Permissions |
| :------------------ | :----------------------------------------------------------------------------------------- | :---------- |
| `/sync`             | Sync global slash commands                                                                 | Bot Owner   |
| `/reboot`           | Gracefully shutdown the bot for restart (Owner only). Requires process manager to restart. | Bot Owner   |
| `/docs`             | Open the Freesona documentation website                                                    | Anyone      |

### Configuration Management (`cogs/system/config.py`)

| Command                     | Action                                                     | Permissions |
| :-------------------------- | :--------------------------------------------------------- | :---------- |
| `/config show [key]`        | Show all runtime config values, or a specific key          | Bot Owner   |
| `/config list`              | List all configurable keys with descriptions               | Bot Owner   |
| `/config set <key> <value>` | Set a config value (type-converted)                        | Bot Owner   |
| `/config reset <key>`       | Reset a config key to its default value                    | Bot Owner   |
| `/config edit`              | Open interactive button panel to edit config via modal     | Bot Owner   |
| `/config view`              | Open interactive dropdown to view a config value in detail | Bot Owner   |
| `/config reset-interactive` | Open interactive dropdown to reset a config key to default | Bot Owner   |
| `/config dump`              | Dump the current `config.json` contents                    | Bot Owner   |

`whitelist_bot_ids` accepts one bot ID or a JSON array of IDs. Use `[]` to
clear the allowlist. For example: `/config set whitelist_bot_ids 123456789012345678`.

### Logging Configuration (`cogs/system/logging.py`)

| Command                      | Action                                                                                       | Permissions |
| :--------------------------- | :------------------------------------------------------------------------------------------- | :---------- |
| `/logging status`            | Show current logging configuration and enabled sections                                      | Bot Owner   |
| `/logging enable <section>`  | Enable a logging section (general, config, ai, memory, media, moderation, security, webhook) | Bot Owner   |
| `/logging disable <section>` | Disable a logging section                                                                    | Bot Owner   |
| `/logging toggle <section>`  | Toggle a logging section on/off                                                              | Bot Owner   |
| `/logging setchannel <#ch>`  | Set the Discord channel for log output                                                       | Bot Owner   |
| `/logging clearchannel`      | Clear the Discord log channel setting                                                        | Bot Owner   |
| `/logging setlevel <level>`  | Set log level (DEBUG, INFO, WARNING, ERROR)                                                  | Bot Owner   |
| `/logging test [message]`    | Send a test log message to the configured channel                                            | Bot Owner   |

### Timezone (`cogs/system/timezone.py`)

| Command             | Action                                                   | Permissions   |
| :------------------ | :------------------------------------------------------- | :------------ |
| `/settimezone <tz>` | Set the bot's timezone (IANA format, e.g. `Asia/Manila`) | Administrator |
| `/timezone`         | Show the bot's currently configured timezone             | Anyone        |

Module and model names include slash-command autocomplete suggestions.

## Autonomy

| Command                                  | Action                   | Permissions   |
| :--------------------------------------- | :----------------------- | :------------ |
| `/autonomy on`                           | Enable autonomous mode   | Administrator |
| `/autonomy off`                          | Disable autonomous mode  | Administrator |
| `/autonomy frequency <low/default/high>` | Set confidence threshold | Administrator |

Autonomous mode uses a confidence-scored intent evaluator (not random chance). Thresholds: `low` = 0.70, `default` = 0.50, `high` = 0.35. A 120-second per-channel cooldown and 60-second per-user cooldown prevent the bot from dominating a conversation.

Before an unsolicited response, autonomy checks up to 20 recent channel
messages from the previous ten minutes and stays quiet when there is no human
chat to join.
Responses are brief channel messages with varied, context-aware conversational
approaches. Autonomy uses recent message exchanges handled by Freesona across
channels for each user in the same server. It does not share history between
users or servers.
Normal chat stores history by channel. Autonomy combines recent channel
history for the same user.
`/clearmemory` clears all conversation history for the server.

Freesona can add emoji reactions or GIFs to generated replies. It also responds
to user reactions on its own messages. It saves GIFs shared in each server and
reuses matching GIFs in later replies. GIF search falls back to gifs.so; set
`GIFS_SO_API_KEY` in `.env` to use an API key. Set `gif_responses_enabled` with
`/config set gif_responses_enabled false` to stop GIFs, or `true` to enable them.

## Moderation

| Command                                         | Action                                                      | Permissions      |
| :---------------------------------------------- | :---------------------------------------------------------- | :--------------- |
| `~purge <limit>`                                | Delete messages (1–1000)                                    | Manage Messages  |
| `~kick <member> [reason]`                       | Kick a member                                               | Kick Members     |
| `~ban <user> [delete_messages] [reason]`        | Ban a user; optionally delete message history (e.g. `7d`)   | Ban Members      |
| `~softban <member> [delete_messages] [reason]`  | Ban and immediately unban to purge messages (default: `7d`) | Ban Members      |
| `~unban <user> [reason]`                        | Unban a user                                                | Ban Members      |
| `~timeout <member> <duration> [reason]` (`~to`) | Timeout a member (e.g. `10m`, `1h`)                         | Moderate Members |
| `~removetimeout <member>` (`~rt`, `~rto`)       | Remove a timeout                                            | Moderate Members |
| `~slowmode <duration\|off>`                     | Set slowmode delay for the current channel                  | Manage Channels  |
| `~lock [reason]`                                | Lock the current channel                                    | Manage Channels  |
| `~unlock [reason]`                              | Unlock the current channel                                  | Manage Channels  |
| `~warn <member\|id> [reason]`                   | Issue a warning with a unique hex ID                        | Moderate Members |
| `~warns <member\|id>`                           | Show all warnings for a member                              | Moderate Members |
| `~delwarn <warn_id>`                            | Delete a warning by its hex ID                              | Moderate Members |
| `~clearwarns <member\|id>`                      | Clear all warnings for a member                             | Moderate Members |
| `~warnthresholds` (`~wt`)                       | View or edit auto-punishment thresholds via modal           | Administrator    |

Warn thresholds support `timeout <duration>`, `kick`, and `ban` actions triggered at configurable warning counts. Configured via `/warnthresholds` modal (slash command only).

## Utility & Fun

| Command                         | Action                                              | Permissions      |
| :------------------------------ | :-------------------------------------------------- | :--------------- |
| `~help [command]`               | Show help for commands                              | Anyone           |
| `~prefix <symbol>`              | Change command prefix                               | Administrator    |
| `~math <equation>`              | Solve an equation via Wolfram\|Alpha                | Anyone           |
| `~download <url>` (`~dl`)       | Download a video (1080p → 720p → 480p → compressed) | Anyone           |
| `~audio <url>` (`~mp3`)         | Download audio as MP3                               | Anyone           |
| `~ping`                         | Show bot and Discord API latency                    | Anyone           |
| `~hello`                        | Say hello back                                      | Anyone           |
| `~randommember`                 | Randomly select a server member                     | Mention Everyone |
| `~coinflip`                     | Flip a coin                                         | Anyone           |
| `~roll [sides]`                 | Roll a die (default: 6 sides)                       | Anyone           |
| `~pick <choice1, choice2, ...>` | Pick randomly from comma-separated choices          | Anyone           |
