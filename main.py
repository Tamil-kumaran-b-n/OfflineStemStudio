from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

# CRITICAL: Configure 100% offline environment and local ./models + ./bin paths
# BEFORE importing torch, demucs, huggingface_hub, or PySide6!
from core.env import APP_NAME, SUPPORTED_AUDIO_EXTS, configure_offline_environment

configure_offline_environment()

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ui.main_window import AudioStemSplitterWindow


def _set_windows_app_id() -> None:
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "OfflineStemStudio.Desktop.2"
            )
        except Exception:
            pass


def _parse_cli_audio_files(argv: list[str]) -> list[Path]:
    files: list[Path] = []
    for arg in argv[1:]:
        p = Path(arg.strip().strip('"'))
        if p.is_file() and p.suffix.lower() in SUPPORTED_AUDIO_EXTS:
            files.append(p)
    return files


def main() -> None:
    _set_windows_app_id()
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("OfflineAudioTools")

    initial_files = _parse_cli_audio_files(sys.argv)
    win = AudioStemSplitterWindow(initial_files=initial_files)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
