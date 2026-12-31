from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any


APP_NAME = "Offline Stem Studio"
APP_VERSION = "2.0.0"

SUPPORTED_AUDIO_EXTS = {
    ".mp3", ".wav", ".flac", ".m4a", ".ogg", ".opus", ".aac", ".wma", ".aiff", ".aif"
}


def get_app_root() -> Path:
    """Return the portable application root directory.

    Works identically when running from source or as a PyInstaller frozen .exe,
    keeping ./models, ./bin, and config.json adjacent to the executable.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_assets_dir() -> Path:
    """Return bundled local assets directory."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidate = Path(meipass) / "assets"
            if candidate.exists():
                return candidate
    return get_app_root() / "assets"


APP_ROOT = get_app_root()
MODELS_DIR = APP_ROOT / "models"
BIN_DIR = APP_ROOT / "bin"
ASSETS_DIR = get_assets_dir()
ICONS_DIR = ASSETS_DIR / "icons"
CONFIG_PATH = APP_ROOT / "config.json"


def configure_offline_environment() -> None:
    """Lock the process to 100% offline local paths BEFORE importing torch/demucs.

    Prevents any runtime network access, telemetry, or model downloads.
    """
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    BIN_DIR.mkdir(parents=True, exist_ok=True)

    # Local model / cache directories
    os.environ["TORCH_HOME"] = str(MODELS_DIR)
    os.environ["DEMUCS_CACHE"] = str(MODELS_DIR)
    os.environ["HF_HOME"] = str(MODELS_DIR / "hf")
    os.environ["HF_HUB_CACHE"] = str(MODELS_DIR / "hub")
    os.environ["XDG_CACHE_HOME"] = str(MODELS_DIR / "cache")

    # Strict offline / no telemetry flags
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
    os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
    os.environ["DO_NOT_TRACK"] = "1"
    os.environ["PYTHONUNBUFFERED"] = "1"
    os.environ["PYTORCH_DISABLE_PER_THREAD_DEVICE_CHECK"] = "1"

    # Prepend bundled ./bin directory so ffmpeg/ffprobe resolve locally first
    bin_str = str(BIN_DIR)
    current_path = os.environ.get("PATH", "")
    parts = [p for p in current_path.split(os.pathsep) if p]
    if bin_str not in parts:
        os.environ["PATH"] = os.pathsep.join([bin_str] + parts)


def find_local_binary(name: str) -> Path | None:
    """Find a local binary inside ./bin first, then PATH as a last resort."""
    exe = f"{name}.exe" if os.name == "nt" and not name.lower().endswith(".exe") else name
    local = BIN_DIR / exe
    if local.is_file():
        return local
    found = shutil.which(name)
    return Path(found) if found else None


def get_ffmpeg_status() -> dict[str, Any]:
    """Check whether ffmpeg and ffprobe are available (preferring bundled ./bin)."""
    ffmpeg_local = BIN_DIR / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    ffprobe_local = BIN_DIR / ("ffprobe.exe" if os.name == "nt" else "ffprobe")
    ffmpeg_path = find_local_binary("ffmpeg")
    ffprobe_path = find_local_binary("ffprobe")
    return {
        "ffmpeg_path": ffmpeg_path,
        "ffprobe_path": ffprobe_path,
        "ffmpeg_bundled": ffmpeg_local.is_file(),
        "ffprobe_bundled": ffprobe_local.is_file(),
        "ready": ffmpeg_path is not None and ffprobe_path is not None,
    }


def default_config() -> dict[str, Any]:
    default_out = Path.home() / "Music" / "Separated Stems"
    return {
        "output_dir": str(default_out),
        "model": "htdemucs",
        "mode": "4stem",
        "output_format": "wav",
        "wav_bits": 16,
        "mp3_bitrate": 320,
        "preset": "balanced",
        "cpu_threads": max(1, (os.cpu_count() or 4) - 1),
        "window_width": 1240,
        "window_height": 780,
        "log_expanded": False,
        "create_track_subfolder": True,
    }


def load_config() -> dict[str, Any]:
    cfg = default_config()
    if CONFIG_PATH.is_file():
        try:
            loaded = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except Exception:
            pass
    return cfg


def save_config(cfg: dict[str, Any]) -> None:
    try:
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
