# Lain Autonomous v1

This branch adds a deliberately bounded opt-in MVP. Existing photo, voice, video,
Spotify and Telegram handlers remain in place. No secrets are stored in this repo.

## Telegram commands

- /arastir <public topic>: on-demand Researcher + Reviewer.
- /otonomac: enable one daily low-pressure check-in.
- /otonomkonu <public topic>: enable one daily research briefing instead.
- /otonomdurum: check mode and last recorded run.
- /otonomkapat: disable future autonomous messages.

Only the explicitly configured allowed Telegram user may use these commands in a private chat.
The autonomous process sends at most one message per Istanbul calendar day, between
18:00 and 23:00. A PostgreSQL atomic unique-day claim prevents duplicate deliveries.
A failed or ambiguous send is not retried that day. There is no monitoring of silence,
contact discovery, emergency escalation, arbitrary tool execution, or agent loop.

Researcher uses the existing Gemini search-grounding mechanism. Reviewer critiques
the draft and source list, not an independent source-page verification.
Each stage makes at most two model attempts. If the reviewer fails, the result is
clearly marked as unreviewed. Research topics are public, not private data.

## Enable scheduled runner after review

Run autonomy.py on a trusted scheduler; it is independent of Render sleeping.
For GitHub Actions, enable repository Actions if necessary, add these values under
Settings > Secrets and variables > Actions > Repository secrets, copying values
from your existing private environment, never committing them:

- DATABASE_URL
- TELEGRAM_BOT_TOKEN
- ALLOWED_TELEGRAM_USER_ID
- GEMINI_API_KEY (only required for research mode)

Set the repository variable LAIN_AUTONOMOUS_ENABLED to 1. Leave it unset or set it
to 0 to disable the runner. Optional variable LAIN_RESEARCH_MODELS overrides the
comma-separated model list. Merge this branch only after review. The workflow
runs on the default branch and can be delayed; on a public repository GitHub
may disable schedules after 60 days of no repository activity. Do not schedule
sensitive research topics; the model provider receives the requested query.

## Test without secrets or sending Telegram messages

    python -m py_compile main.py autonomy.py agent_research.py
    python -m unittest discover -s tests

Production needs live credentials and end-to-end testing. To prevent overwriting
the deployed webhook, don't run main.py locally while the production bot is live.
The existing Spotify playlist and YouTube work remain separate from this MVP.
