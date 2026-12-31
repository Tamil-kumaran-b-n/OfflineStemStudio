from __future__ import annotations

import threading
import numpy as np


class AudioEngine:
    """Thread-safe real-time multi-stem audio mixer supporting 2, 4, or 6+ stems."""

    def __init__(self, on_finished):
        self.on_finished = on_finished
        self.audio_lock = threading.Lock()
        self.stream = None
        self.is_playing = False
        self.cursor_frame = 0
        self.total_frames = 0
        self.sample_rate = 44100
        self.stem_keys: list[str] = []
        self.stem_audio: dict[str, np.ndarray] = {}
        self.target_gains: dict[str, float] = {}
        self.current_gains: dict[str, float] = {}
        self.error_message: str | None = None

        try:
            import sounddevice as sd

            self.sd = sd
            self.available = True
        except Exception as exc:
            self.sd = None
            self.available = False
            self.error_message = str(exc)

    def load_stems(self, stems: dict[str, np.ndarray], sample_rate: int, total_frames: int) -> None:
        self.stop()
        with self.audio_lock:
            self.stem_keys = list(stems.keys())
            self.stem_audio = stems
            self.sample_rate = sample_rate
            self.total_frames = total_frames
            self.cursor_frame = 0
            self.target_gains = {k: 1.0 for k in self.stem_keys}
            self.current_gains = {k: 1.0 for k in self.stem_keys}

    def clear(self) -> None:
        self.stop()
        with self.audio_lock:
            self.stem_keys = []
            self.stem_audio = {}
            self.total_frames = 0
            self.cursor_frame = 0
            self.target_gains = {}
            self.current_gains = {}

    def set_target_gains(self, gains: dict[str, float]) -> None:
        with self.audio_lock:
            for k, v in gains.items():
                if k in self.stem_audio:
                    self.target_gains[k] = float(v)

    def seek_frame(self, frame: int) -> None:
        with self.audio_lock:
            self.cursor_frame = max(0, min(self.total_frames, int(frame)))

    def snapshot(self) -> tuple[int, int, bool, int]:
        with self.audio_lock:
            return self.cursor_frame, self.total_frames, self.is_playing, self.sample_rate

    def _callback(self, outdata, frames, time_info, status) -> None:
        done = False
        with self.audio_lock:
            if not self.is_playing or not self.stem_audio or self.cursor_frame >= self.total_frames:
                outdata.fill(0)
                if self.is_playing and self.cursor_frame >= self.total_frames:
                    self.is_playing = False
                    done = True
                else:
                    return
            else:
                start = self.cursor_frame
                end = min(start + frames, self.total_frames)
                n = end - start
                mix = np.zeros((frames, 2), dtype="float32")
                for stem in self.stem_keys:
                    arr = self.stem_audio.get(stem)
                    if arr is None:
                        continue
                    g0 = self.current_gains.get(stem, 1.0)
                    g1 = self.target_gains.get(stem, 1.0)
                    if g0 == 0.0 and g1 == 0.0:
                        continue
                    seg = arr[start:end]
                    if abs(g1 - g0) < 1e-4:
                        mix[:n] += seg * g1
                    else:
                        ramp = np.linspace(g0, g1, n, dtype="float32")[:, None]
                        mix[:n] += seg * ramp
                    self.current_gains[stem] = g1
                self.cursor_frame = end
                if self.cursor_frame >= self.total_frames:
                    self.is_playing = False
                    done = True
                np.clip(mix, -1.0, 1.0, out=mix)
                outdata[:] = mix
        if done and self.on_finished:
            self.on_finished()

    def play(self) -> tuple[bool, str]:
        if not self.available:
            return False, f"Audio output unavailable: {self.error_message or 'sounddevice missing'}"
        if not self.stem_audio or self.total_frames <= 0:
            return False, "No stems loaded."
        if self.is_playing:
            return True, ""

        with self.audio_lock:
            if self.cursor_frame >= self.total_frames:
                self.cursor_frame = 0
            self.current_gains = dict(self.target_gains)
            self.is_playing = True
            sr = self.sample_rate

        self.close_stream()
        try:
            self.stream = self.sd.OutputStream(
                samplerate=sr,
                channels=2,
                dtype="float32",
                blocksize=1024,
                callback=self._callback,
            )
            self.stream.start()
            return True, ""
        except Exception as exc:
            with self.audio_lock:
                self.is_playing = False
            self.close_stream()
            return False, f"Could not open audio output device:\n{exc}"

    def pause(self) -> None:
        with self.audio_lock:
            self.is_playing = False
        self.close_stream()

    def stop(self) -> None:
        with self.audio_lock:
            self.is_playing = False
            self.cursor_frame = 0
        self.close_stream()

    def close_stream(self) -> None:
        s = self.stream
        self.stream = None
        if s is not None:
            try:
                s.stop()
                s.close()
            except Exception:
                pass
