from __future__ import annotations

import os
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PySide6.QtCore import QThread, Signal

from core.env import find_local_binary
from core.hardware import apply_cpu_threads
from core.models import ModelCache


@dataclass(frozen=True)
class SeparationJob:
    tracks: list[Path]
    model_name: str
    mode: str  # "2stem" | "4stem" | "6stem"
    output_dir: Path
    output_format: str  # "wav" | "mp3" | "flac"
    wav_bits: int
    mp3_bitrate: int
    device: str  # "cuda" | "cpu"
    shifts: int
    overlap: float
    segment: float | None
    cpu_threads: int
    create_track_subfolder: bool = True


def _sanitize_filename(name: str) -> str:
    invalid = '<>:"/\\|?*'
    cleaned = "".join("_" if ch in invalid else ch for ch in name).strip().rstrip(".")
    return cleaned or "track"


def _format_eta(seconds: float | None) -> str:
    if seconds is None or seconds < 0 or not np.isfinite(seconds):
        return "--:--"
    sec = int(round(seconds))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _read_audio_tensor(track_path: Path, target_sr: int, target_channels: int):
    """Load audio strictly offline using sphn first, then bundled ffmpeg fallback."""
    import sphn
    import torch
    from demucs.audio import convert_audio, convert_audio_channels

    errors: list[str] = []

    # Fast native Rust decoder (handles mp3, wav, flac, ogg with Unicode paths cleanly)
    try:
        data, sr = sphn.read(str(track_path))
        wav = torch.from_numpy(np.asarray(data, dtype=np.float32))
        if wav.ndim == 1:
            wav = wav.unsqueeze(0)
        wav = convert_audio(wav, int(sr), target_sr, target_channels)
        return wav
    except Exception as exc:
        errors.append(f"sphn: {exc}")

    # Fallback: bundled ./bin/ffmpeg.exe (handles m4a, aac, wma, aiff, etc.)
    ffmpeg = find_local_binary("ffmpeg")
    if ffmpeg is None:
        errors.append(
            "ffmpeg: not found in ./bin/ffmpeg.exe (needed to decode this audio format)."
        )
        raise RuntimeError("Could not decode audio file:\n" + "\n".join(errors))

    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".f32le", delete=False) as tf:
            tmp_path = Path(tf.name)
        cmd = [
            str(ffmpeg),
            "-y",
            "-loglevel", "error",
            "-i", str(track_path),
            "-vn",
            "-f", "f32le",
            "-acodec", "pcm_f32le",
            "-ac", str(target_channels),
            "-ar", str(target_sr),
            str(tmp_path),
        ]
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
        if res.returncode != 0:
            errors.append(f"ffmpeg: {(res.stderr or 'decode failed').strip()}")
            raise RuntimeError("Could not decode audio file:\n" + "\n".join(errors))

        raw = np.fromfile(str(tmp_path), dtype=np.float32)
        if raw.size == 0:
            raise RuntimeError("Decoded audio stream is empty.")
        wav = torch.from_numpy(raw).view(-1, target_channels).t().contiguous()
        wav = convert_audio_channels(wav, target_channels)
        return wav
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass


def _save_stem_file(
    tensor: Any,
    out_path: Path,
    sample_rate: int,
    output_format: str,
    wav_bits: int,
    mp3_bitrate: int,
) -> None:
    """Export stem audio strictly offline using pure local encoders / bundled ffmpeg."""
    from demucs.audio import encode_mp3, encode_wav, prevent_clip

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wav = prevent_clip(tensor.detach().cpu(), mode="rescale")

    fmt = output_format.lower()
    if fmt == "wav":
        encode_wav(wav, out_path, sample_rate, bits_per_sample=wav_bits, as_float=False)
        return
    if fmt == "mp3":
        encode_mp3(wav, out_path, samplerate=sample_rate, bitrate=mp3_bitrate, quality=2, verbose=False)
        return
    if fmt == "flac":
        # Prefer soundfile (libsndfile FLAC, zero subprocess overhead); fallback to local ffmpeg
        try:
            import soundfile as sf

            data = wav.clamp(-1.0, 1.0).t().contiguous().numpy()
            sf.write(str(out_path), data, sample_rate, format="FLAC", subtype="PCM_16")
            return
        except Exception:
            pass
        ffmpeg = find_local_binary("ffmpeg")
        if ffmpeg is None:
            raise RuntimeError("Exporting FLAC requires soundfile FLAC support or ./bin/ffmpeg.exe.")
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        pcm = (wav.clamp(-1.0, 1.0).t().contiguous().numpy() * 32767.0).astype("<i2").tobytes()
        cmd = [
            str(ffmpeg),
            "-y",
            "-loglevel", "error",
            "-f", "s16le",
            "-ar", str(sample_rate),
            "-ac", str(wav.shape[0]),
            "-i", "-",
            str(out_path),
        ]
        res = subprocess.run(
            cmd,
            input=pcm,
            capture_output=True,
            creationflags=creationflags,
        )
        if res.returncode != 0:
            err = res.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"FFmpeg FLAC export failed: {err}")
        return
    raise ValueError(f"Unsupported output format: {output_format}")


def _route_stems(raw_stems: dict[str, Any], mode: str) -> dict[str, Any]:
    """Map raw model stem tensors into 2-Stem, 4-Stem, or 6-Stem outputs."""
    import torch

    if mode == "2stem":
        vocals = raw_stems["vocals"]
        other_keys = [k for k in raw_stems.keys() if k != "vocals"]
        instrumental = torch.zeros_like(vocals)
        for k in other_keys:
            instrumental = instrumental + raw_stems[k]
        return {"vocals": vocals, "instrumental": instrumental}

    if mode == "4stem":
        out = {}
        for k in ("vocals", "drums", "bass"):
            if k in raw_stems:
                out[k] = raw_stems[k]
        other = None
        for k in raw_stems.keys():
            if k not in ("vocals", "drums", "bass"):
                other = raw_stems[k].clone() if other is None else other + raw_stems[k]
        if other is not None:
            out["other"] = other
        return out

    # 6-stem (or model-native stems)
    preferred = ("vocals", "drums", "bass", "guitar", "piano", "other")
    out = {}
    for k in preferred:
        if k in raw_stems:
            out[k] = raw_stems[k]
    for k, v in raw_stems.items():
        if k not in out:
            out[k] = v
    return out


class SeparationWorker(QThread):
    stage_changed = Signal(str)  # "loading" | "separating" | "exporting" | "done" | "error" | "cancelled"
    progress_updated = Signal(int, str, str)  # pct (0-100), status_text, eta_text
    log_message = Signal(str)
    track_status = Signal(int, str)  # track_index, status ("processing" | "done" | "error" | "cancelled")
    track_completed = Signal(dict)  # {title, input_path, output_dir, stems: {key: path}, model, mode, format, sr}
    batch_finished = Signal(bool, str)  # success, summary

    def __init__(self, job: SeparationJob, model_cache: ModelCache, parent=None):
        super().__init__(parent)
        self.job = job
        self.model_cache = model_cache
        self._cancel_requested = False

    def request_cancel(self) -> None:
        self._cancel_requested = True
        self.log_message.emit("Cancellation requested — stopping after current step...")

    def run(self) -> None:
        job = self.job
        total_tracks = len(job.tracks)
        if total_tracks == 0:
            self.batch_finished.emit(False, "No tracks in queue.")
            return

        apply_cpu_threads(job.cpu_threads)
        device = job.device
        self.log_message.emit(
            f"Starting batch ({total_tracks} track(s)) | Model: {job.model_name} | "
            f"Mode: {job.mode} | Device: {device.upper()} | Format: .{job.output_format} | "
            f"Shifts: {job.shifts} | Threads: {job.cpu_threads}"
        )

        # Stage 1: Load model strictly from local ./models/ (cached across tracks)
        self.stage_changed.emit("loading")
        self.progress_updated.emit(2, f"Loading local model '{job.model_name}'...", "--:--")
        try:
            model, info, was_cached = self.model_cache.get(
                job.model_name, device, log_cb=self.log_message.emit
            )
            if was_cached:
                self.progress_updated.emit(5, f"Model '{job.model_name}' ready (cached)", "--:--")
            else:
                self.progress_updated.emit(
                    8, f"Loaded '{job.model_name}' ({info.total_size_mb:.1f} MB)", "--:--"
                )
        except Exception as exc:
            self.stage_changed.emit("error")
            self.log_message.emit(f"ERROR loading model: {exc}")
            self.batch_finished.emit(False, str(exc))
            return

        if self._cancel_requested:
            self.stage_changed.emit("cancelled")
            self.batch_finished.emit(False, "Cancelled before starting separation.")
            return

        if job.mode == "6stem" and "guitar" not in model.sources:
            msg = (
                f"Model '{job.model_name}' only supports {len(model.sources)} stems "
                f"({', '.join(model.sources)}). Select 'htdemucs_6s' for 6-Stem mode."
            )
            self.stage_changed.emit("error")
            self.log_message.emit(f"ERROR: {msg}")
            self.batch_finished.emit(False, msg)
            return

        import torch
        from demucs.apply import apply_model

        # Compute effective segment safely against HTDemucs max_allowed_segment
        effective_segment: float | None = None
        if job.segment is not None:
            max_seg = getattr(model, "max_allowed_segment", float("inf"))
            effective_segment = min(float(job.segment), float(max_seg))

        job.output_dir.mkdir(parents=True, exist_ok=True)
        completed_count = 0
        failed_tracks: list[str] = []
        batch_start = time.monotonic()

        for idx, track_path in enumerate(job.tracks):
            if self._cancel_requested:
                self.track_status.emit(idx, "cancelled")
                break

            track_start = time.monotonic()
            track_name = track_path.stem
            safe_name = _sanitize_filename(track_name)
            self.track_status.emit(idx, "processing")
            self.log_message.emit(f"[{idx + 1}/{total_tracks}] Reading: {track_path.name}")

            # Overall slice reserved for this track inside 8%..100%
            slice_start = 8.0 + (idx / total_tracks) * 92.0
            slice_span = 92.0 / total_tracks

            try:
                if not track_path.is_file():
                    raise FileNotFoundError(f"Audio file not found: {track_path}")

                self.stage_changed.emit("loading")
                self.progress_updated.emit(
                    int(slice_start),
                    f"({idx + 1}/{total_tracks}) Reading {track_path.name}...",
                    _format_eta(None),
                )

                wav = _read_audio_tensor(track_path, model.samplerate, model.audio_channels)
                duration_sec = wav.shape[-1] / max(1, model.samplerate)
                self.log_message.emit(
                    f"  Audio loaded: {duration_sec:.1f}s @ {model.samplerate} Hz, {wav.shape[0]} ch"
                )

                if self._cancel_requested:
                    raise KeyboardInterrupt()

                # Track Demucs progress accurately across bag submodels, shifts, and segments
                self.stage_changed.emit("separating")
                sep_start_time = time.monotonic()
                n_models = len(model.models) if hasattr(model, "models") else 1
                n_shifts = max(1, int(job.shifts))
                total_units = max(1, n_models * n_shifts)
                last_emit_time = [0.0]

                def _progress_cb(state: dict) -> None:
                    if self._cancel_requested:
                        raise KeyboardInterrupt()
                    if state.get("state") != "end":
                        return
                    model_i = int(state.get("model_idx_in_bag", 0))
                    shift_i = int(state.get("shift_idx", 0))
                    seg_off = float(state.get("segment_offset", 0))
                    aud_len = max(1.0, float(state.get("audio_length", wav.shape[-1])))

                    seg_frac = max(0.0, min(1.0, (seg_off + model.samplerate * 4.0) / aud_len))
                    done_units = model_i * n_shifts + shift_i + seg_frac
                    track_frac = max(0.0, min(1.0, done_units / total_units))

                    now = time.monotonic()
                    if now - last_emit_time[0] < 0.12 and track_frac < 0.99:
                        return
                    last_emit_time[0] = now

                    pct = int(slice_start + track_frac * slice_span * 0.88)
                    elapsed_sep = now - sep_start_time
                    if track_frac > 0.03:
                        eta_track = elapsed_sep * (1.0 - track_frac) / track_frac
                        remaining_tracks = total_tracks - idx - 1
                        est_per_track = elapsed_sep / track_frac
                        eta_total = eta_track + remaining_tracks * est_per_track
                    else:
                        eta_total = None

                    status = (
                        f"({idx + 1}/{total_tracks}) Separating {track_name} "
                        f"— {int(track_frac * 100)}%"
                    )
                    self.progress_updated.emit(min(99, pct), status, _format_eta(eta_total))

                ref = wav.mean(0)
                mean = ref.mean()
                std = ref.std() + 1e-8
                norm_wav = ((wav - mean) / std).unsqueeze(0)

                try:
                    with torch.no_grad():
                        estimates = apply_model(
                            model,
                            norm_wav,
                            shifts=job.shifts,
                            split=True,
                            overlap=job.overlap,
                            segment=effective_segment,
                            device=device,
                            num_workers=0,
                            callback=_progress_cb,
                            callback_arg={"audio_length": wav.shape[1]},
                            progress=False,
                        )
                except RuntimeError as rt_err:
                    # Graceful CUDA OOM fallback hint / retry on CPU
                    if device == "cuda" and "out of memory" in str(rt_err).lower():
                        self.log_message.emit(
                            "CUDA out of memory! Falling back to CPU for this track..."
                        )
                        try:
                            torch.cuda.empty_cache()
                        except Exception:
                            pass
                        device = "cpu"
                        with torch.no_grad():
                            estimates = apply_model(
                                model,
                                norm_wav,
                                shifts=job.shifts,
                                split=True,
                                overlap=job.overlap,
                                segment=min(5.0, float(getattr(model, "max_allowed_segment", 5.0))),
                                device="cpu",
                                num_workers=0,
                                callback=_progress_cb,
                                callback_arg={"audio_length": wav.shape[1]},
                                progress=False,
                            )
                    else:
                        raise

                estimates = estimates * std + mean
                raw_stems = {
                    src: estimates[0, s_idx] for s_idx, src in enumerate(model.sources)
                }
                del estimates, norm_wav, wav

                routed = _route_stems(raw_stems, job.mode)
                self.log_message.emit(
                    f"  Exporting {len(routed)} stem(s) [{job.mode}]: {', '.join(routed.keys())}"
                )

                # Stage 3: Export stems
                self.stage_changed.emit("exporting")
                out_folder = job.output_dir / safe_name if job.create_track_subfolder else job.output_dir
                out_folder.mkdir(parents=True, exist_ok=True)

                stem_paths: dict[str, str] = {}
                stem_items = list(routed.items())
                for s_i, (stem_key, stem_tensor) in enumerate(stem_items, start=1):
                    if self._cancel_requested:
                        raise KeyboardInterrupt()
                    out_file = out_folder / f"{safe_name}_{stem_key}.{job.output_format}"
                    pct = int(
                        slice_start
                        + slice_span * (0.88 + 0.12 * (s_i / max(1, len(stem_items))))
                    )
                    self.progress_updated.emit(
                        min(99, pct),
                        f"({idx + 1}/{total_tracks}) Exporting {stem_key}.{job.output_format}...",
                        _format_eta(None),
                    )
                    _save_stem_file(
                        stem_tensor,
                        out_file,
                        model.samplerate,
                        job.output_format,
                        job.wav_bits,
                        job.mp3_bitrate,
                    )
                    stem_paths[stem_key] = str(out_file)

                del routed, raw_stems
                elapsed_track = time.monotonic() - track_start
                completed_count += 1
                self.track_status.emit(idx, "done")
                self.log_message.emit(
                    f"  Saved {len(stem_paths)} stems to '{out_folder}' in {elapsed_track:.1f}s"
                )
                self.track_completed.emit(
                    {
                        "title": track_name,
                        "input_path": str(track_path),
                        "output_dir": str(out_folder),
                        "stems": stem_paths,
                        "model": job.model_name,
                        "mode": job.mode,
                        "format": job.output_format,
                        "samplerate": int(model.samplerate),
                    }
                )
            except KeyboardInterrupt:
                self.track_status.emit(idx, "cancelled")
                self.stage_changed.emit("cancelled")
                self.log_message.emit("Separation cancelled by user.")
                self.batch_finished.emit(False, "Separation cancelled.")
                return
            except Exception as exc:
                failed_tracks.append(f"{track_path.name}: {exc}")
                self.track_status.emit(idx, "error")
                self.log_message.emit(f"  ERROR processing '{track_path.name}': {exc}")

        total_elapsed = time.monotonic() - batch_start
        if completed_count > 0 and not failed_tracks:
            self.stage_changed.emit("done")
            self.progress_updated.emit(
                100, f"Done — {completed_count} track(s) split in {total_elapsed:.1f}s", "0:00"
            )
            self.batch_finished.emit(
                True, f"Completed {completed_count} track(s) in {total_elapsed:.1f}s."
            )
        elif completed_count > 0:
            self.stage_changed.emit("done")
            self.progress_updated.emit(
                100,
                f"Done with warnings — {completed_count} ok, {len(failed_tracks)} failed",
                "0:00",
            )
            self.batch_finished.emit(
                True,
                f"Completed {completed_count} track(s), {len(failed_tracks)} failed:\n"
                + "\n".join(failed_tracks[:5]),
            )
        else:
            self.stage_changed.emit("error")
            self.batch_finished.emit(
                False,
                "All tracks failed:\n" + "\n".join(failed_tracks[:5]),
            )
