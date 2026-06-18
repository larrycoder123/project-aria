"""On-device speech-to-text for voice messages (optional, faster-whisper).

Lazy and self-contained: ARIA needs no extra setup unless a voice message
actually arrives and the optional `voice` dependency is installed. The model is
loaded once and cached; transcription runs in a worker thread so it never blocks
the event loop. Audio never leaves the machine.

Install the optional dependency with: `uv sync --extra voice`.
"""

import asyncio
import importlib.util
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from faster_whisper import WhisperModel

# Tiny model: ~75 MB, int8 on CPU, sub-second on short clips. Plenty for short
# voice commands and cheap to run locally; downloaded once on first use.
_MODEL_SIZE = "tiny"


def is_available() -> bool:
    """True if the optional faster-whisper dependency is installed."""
    return importlib.util.find_spec("faster_whisper") is not None


async def transcribe_audio(path: Path) -> str:
    """Transcribe an audio file to text on-device. Check is_available() first."""
    return await asyncio.to_thread(_transcribe_sync, path)


def _transcribe_sync(path: Path) -> str:
    model = _load_model()
    segments, _ = model.transcribe(str(path))
    return " ".join(segment.text.strip() for segment in segments).strip()


@lru_cache(maxsize=1)
def _load_model() -> "WhisperModel":
    """Load and cache the Whisper model (first call downloads it, ~75 MB)."""
    from faster_whisper import WhisperModel

    return WhisperModel(_MODEL_SIZE, device="cpu", compute_type="int8")
