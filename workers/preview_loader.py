from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import QThread, Signal


def _read_preview_audio(path: Path) -> tuple[np.ndarray, int]:
    """Decode WAV/FLAC/MP3 stem files locally without freezing the UI."""
    # Try soundfile first (fast for WAV/FLAC)
    try:
        import soundfile as sf

        data, sr = sf.read(str(path), dtype="float32", always_2d=True)
        if data.shape[1] == 1:
            data = np.repeat(data, 2, axis=1)
        else:
            data = np.ascontiguousarray(data[:, :2])
        return data, int(sr)
    except Exception:
        pass

    # Fallback: sphn (handles MP3/OGG natively offline)
    import sphn

    data, sr = sphn.read(str(path))
    arr = np.asarray(data, dtype=np.float32)
    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=1)
    else:
        # sphn returns (channels, frames)
        arr = arr.T
        if arr.shape[1] == 1:
            arr = np.repeat(arr, 2, axis=1)
        else:
            arr = np.ascontiguousarray(arr[:, :2])
    return arr, int(sr)


class PreviewLoaderWorker(QThread):
    loaded = Signal(dict, int, int, str)  # stems_audio, sample_rate, total_frames, title
    failed = Signal(str)

    def __init__(self, stem_paths: dict[str, str], title: str, parent=None):
        super().__init__(parent)
        self.stem_paths = stem_paths
        self.title = title

    def run(self) -> None:
        try:
            loaded: dict[str, np.ndarray] = {}
            lengths: list[int] = []
            sr = 44100
            for key, path_str in self.stem_paths.items():
                p = Path(path_str)
                if not p.is_file():
                    continue
                arr, sr = _read_preview_audio(p)
                loaded[key] = arr
                lengths.append(arr.shape[0])
            if not loaded:
                self.failed.emit("No stem files found on disk for preview.")
                return
            total_frames = min(lengths)
            self.loaded.emit(loaded, sr, total_frames, self.title)
        except Exception as exc:
            self.failed.emit(str(exc))
