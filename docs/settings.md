# Settings, config, and API keys

How ARIA's editable settings and provider keys are stored, and how the web
Settings panel shares them with the running program.

## What's stored, and where

| Data | Lives in | Edited from |
|---|---|---|
| `provider`, `model`, `temperature`, `timezone`, `permission_mode`, `scheduler_daily_briefing`, `scheduler_weekly_review` | the in-memory `Config` (one per process) **and** `.aria.toml` on disk | `.aria.toml`, the web Settings panel, or the terminal slash commands (`/model`, `/provider`, `/temperature`) |
| `max_iterations` | `Config` + `.aria.toml` | `.aria.toml` only (not exposed in the web panel) |
| Provider API keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`) | environment variables, or a `0600` `secrets.json` in the user data dir | the environment, or the web Settings "API keys" form |

Two rules that never bend:

- **API keys never go in `.aria.toml`** and are never sent back to the browser.
  The Settings panel only shows each key's *source* (`env` / `file` / `unset`),
  never its value.
- `.aria.toml` (project) is the durable source of truth for non-secret settings.
  On startup the config cascade is `.aria.toml` > `~/.config/aria/config.toml` >
  built-in defaults.

## How the web Settings panel shares state with the running app

The web channel runs **in the same process** as the agent, so it holds the same
in-memory `Config` and `CommandContext`. That shared object is how a change in
the browser reaches the running agent, with no IPC layer.

```mermaid
sequenceDiagram
    participant UI as Browser (Settings)
    participant API as Web channel (in-process)
    participant Ctx as CommandContext (live Config)
    participant Disk as .aria.toml / secrets.json

    UI->>API: GET /api/settings (bearer token)
    API->>Ctx: read live Config
    API-->>UI: values + key sources (never key values)

    UI->>API: POST /api/settings (changed fields only)
    alt model / temperature
        API->>Ctx: apply to the live agent now
        API->>Disk: persist to .aria.toml
        API-->>UI: saved (in effect immediately)
    else provider / permission_mode / scheduler
        API->>Disk: persist to .aria.toml
        API->>Ctx: update in-memory Config (agent NOT rebuilt)
        API-->>UI: saved, restart required
    end

    UI->>API: POST /api/settings/keys
    API->>Disk: write secrets.json (0600)
    API-->>UI: saved, restart required (key is read at next startup)
```

## Live vs restart-required

| Field | Applies | Why |
|---|---|---|
| `model`, `temperature` | **immediately** | `CommandContext.set_model` / `set_temperature` mutate the live `agent.provider` |
| `provider`, `permission_mode`, `timezone`, `scheduler_*` | **after restart** | each wires up at startup (a new provider client/key, the permission check, the prompt's date line, APScheduler jobs); the panel shows "restart to apply" |
| API keys | **after restart** | the provider client reads its key when it is built at startup |

Scheduler times are interpreted in the configured **`timezone`** (default UTC), the
same zone used for date reasoning and Google Calendar event times.

The read-only `/settings` command prints the current effective config in any
channel, including the active provider's key source (`env` / `file` / `unset`).

## Where this lives in the code

- `channels/web.py` — `GET`/`POST /api/settings`, `POST /api/settings/keys`, and
  the `_apply_settings` / `_settings_payload` helpers.
- `commands/context.py` — `CommandContext` setters; note the deliberate split
  between live setters (`set_model`, `set_temperature`) and persist-only ones
  (`set_provider_persist`, `set_permission_mode`, `set_scheduler_*`).
- `config.py` — `save_setting`, plus the config cascade and precedence.
- `secrets.py` — `key_status` and `save_provider_key` (env-first, with a `0600`
  file fallback).
