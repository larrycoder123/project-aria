# ARIA container image. Build: docker build -t aria .
# Run (Telegram bot or web app): see docs/deploy.md.
#
# The terminal channel needs a TTY, so deploy the telegram or web channel.
FROM python:3.13-slim

# Pinned uv for fast, reproducible installs from the lockfile.
COPY --from=ghcr.io/astral-sh/uv:0.9.9 /uv /uvx /bin/

WORKDIR /app

# Install dependencies first as a cached layer (lockfile only, not the project).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev

# Then the source, and install the project itself.
COPY . .
RUN uv sync --frozen --no-dev

# Persist the SQLite DB, memory blocks, and Google tokens across restarts by
# mounting a volume here (platformdirs user_data_dir for the root user).
VOLUME ["/root/.local/share/aria"]

# The web channel listens here; harmless for the telegram channel.
EXPOSE 8765

# Provider/channel come from a mounted .aria.toml; secrets from env (see deploy.md).
# --no-sync uses the venv baked at build time instead of re-syncing on every start.
ENTRYPOINT ["uv", "run", "--no-sync", "aria"]
