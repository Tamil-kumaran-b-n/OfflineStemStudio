from __future__ import annotations

import gc
from dataclasses import dataclass

import numpy as np
from scipy import ndimage, signal


@dataclass(frozen=True)
class ClarifySettings:
    highpass_hz: float = 90.0       # 0 = off
    lowpass_hz: float = 7000.0      # >= nyquist/2 = off
    presence_db: float = 2.5        # -6..+6 dB around 2.2 kHz
    presence_freq_hz: float = 2200.0
    pad_reduction: float = 0.45     # 0.0..1.0 sustained synth/pad suppression
    bleed_gate: float = 0.25        # 0.0..1.0 soft noise/bleed gate strength


CLARIFY_PRESETS: dict[str, tuple[str, ClarifySettings]] = {
    "guitar_clear": (
        "Guitar — Clear / De-Synth",
        ClarifySettings(
            highpass_hz=95.0,
            lowpass_hz=6800.0,
            presence_db=3.0,
            presence_freq_hz=2300.0,
            pad_reduction=0.55,
            bleed_gate=0.30,
        ),
    ),
    "guitar_heavy": (
        "Guitar — Strong Synth Reduction",
        ClarifySettings(
            highpass_hz=120.0,
            lowpass_hz=5600.0,
            presence_db=3.5,
            presence_freq_hz=2400.0,
            pad_reduction=0.80,
            bleed_gate=0.50,
        ),
    ),
    "guitar_acoustic": (
        "Guitar — Acoustic Bright",
        ClarifySettings(
            highpass_hz=85.0,
            lowpass_hz=9500.0,
            presence_db=2.5,
            presence_freq_hz=3000.0,
            pad_reduction=0.35,
            bleed_gate=0.20,
        ),
    ),
    "vocals_crisp": (
        "Vocals — Crisp / De-Mud",
        ClarifySettings(
            highpass_hz=100.0,
            lowpass_hz=14000.0,
            presence_db=2.0,
            presence_freq_hz=3200.0,
            pad_reduction=0.25,
            bleed_gate=0.25,
        ),
    ),
    "piano_clean": (
        "Piano — Clean Keys",
        ClarifySettings(
            highpass_hz=70.0,
            lowpass_hz=9000.0,
            presence_db=2.0,
            presence_freq_hz=2000.0,
            pad_reduction=0.40,
            bleed_gate=0.20,
        ),
    ),
    "bass_tight": (
        "Bass — Tight Low-End",
        ClarifySettings(
            highpass_hz=32.0,
            lowpass_hz=900.0,
            presence_db=1.5,
            presence_freq_hz=650.0,
            pad_reduction=0.15,
            bleed_gate=0.20,
        ),
    ),
    "subtle": (
        "Subtle Polish",
        ClarifySettings(
            highpass_hz=75.0,
            lowpass_hz=10000.0,
            presence_db=1.5,
            presence_freq_hz=2200.0,
            pad_reduction=0.20,
            bleed_gate=0.12,
        ),
    ),
}


def default_preset_for_stem(stem_key: str) -> str:
    k = stem_key.lower()
    if k == "guitar":
        return "guitar_clear"
    if k == "vocals":
        return "vocals_crisp"
    if k == "piano":
        return "piano_clean"
    if k == "bass":
        return "bass_tight"
    return "subtle"


def _peaking_eq_sos(freq: float, gain_db: float, q: float, sr: int) -> np.ndarray | None:
    if abs(gain_db) < 0.05 or freq <= 20.0 or freq >= sr * 0.48:
        return None
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * freq / sr
    alpha = np.sin(w0) / (2.0 * q)
    cos_w0 = np.cos(w0)
    b0 = 1.0 + alpha * A
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * A
    a0 = 1.0 + alpha / A
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / A
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)


def _apply_sos_chunked(x: np.ndarray, sos: np.ndarray, sr: int) -> np.ndarray:
    """Apply zero-phase SOS filter in small float64 chunks for low peak RAM."""
    n = x.shape[0]
    chunk = max(sr * 20, 44100)  # 20 s per chunk (~7 MB float64)
    pad = min(n, sr * 1)         # 1 s context overlap prevents seam artifacts
    if n <= chunk + pad * 2:
        return signal.sosfiltfilt(sos, x.astype(np.float64)).astype(np.float32)

    out = np.empty(n, dtype=np.float32)
    for start in range(0, n, chunk):
        end = min(n, start + chunk)
        p_start = max(0, start - pad)
        p_end = min(n, end + pad)
        seg = signal.sosfiltfilt(sos, x[p_start:p_end].astype(np.float64))
        out[start:end] = seg[start - p_start : end - p_start].astype(np.float32)
    return out


def _suppress_sustained_pads_1d(x: np.ndarray, sr: int, strength: float) -> np.ndarray:
    """Fast, low-RAM chunked STFT sustained-pad masking on a single channel."""
    strength = float(np.clip(strength, 0.0, 1.0))
    if strength < 0.01:
        return x

    n = x.shape[0]
    n_fft = 2048
    hop = 1024  # 50% overlap -> 2x faster & half the RAM, still artifact-free with Hann window
    floor = np.float32(1.0 - 0.85 * strength)
    alpha = np.float32(0.8 + 1.4 * strength)
    strength_f = np.float32(strength)

    # ~1.0s temporal median window estimated via fast 4x strided blocks -> ~20x faster than full median_filter
    win_frames = max(9, int(round((1.0 * sr) / hop)))
    chunk = max(sr * 20, n_fft * 16)
    pad = int(sr * 1.0)
    out = np.empty(n, dtype=np.float32)

    for start in range(0, n, chunk):
        end = min(n, start + chunk)
        p_start = max(0, start - pad)
        p_end = min(n, end + pad)
        seg = x[p_start:p_end]

        freqs, _times, Z = signal.stft(
            seg, fs=sr, nperseg=n_fft, noverlap=n_fft - hop, boundary="zeros"
        )
        mag = np.abs(Z).astype(np.float32)
        n_f, n_t = mag.shape

        # Compute fast temporal median on ~0.5s sub-blocks and smoothly interpolate back
        if n_t > 6:
            block = max(4, min(win_frames // 2, n_t))
            centers = []
            medians = []
            for bs in range(0, n_t, block):
                be = min(n_t, bs + block)
                # Use overlapping ±half-block window (~1.0s total) for steady pad floor
                ws = max(0, bs - block // 2)
                we = min(n_t, be + block // 2)
                centers.append(0.5 * (bs + be - 1))
                medians.append(np.percentile(mag[:, ws:we], 40, axis=1).astype(np.float32))
            if len(medians) == 1:
                pad_floor = np.repeat(medians[0][:, None], n_t, axis=1)
            else:
                med_arr = np.stack(medians, axis=1)  # (n_f, n_blocks)
                c_arr = np.asarray(centers, dtype=np.float32)
                t_idx = np.arange(n_t, dtype=np.float32)
                pad_floor = np.empty((n_f, n_t), dtype=np.float32)
                # Vectorized piecewise-linear interpolation between block centers
                pos = np.interp(t_idx, c_arr, np.arange(len(c_arr), dtype=np.float32))
                lo = np.floor(pos).astype(np.int32)
                hi = np.minimum(lo + 1, len(c_arr) - 1)
                frac = (pos - lo).astype(np.float32)[None, :]
                pad_floor = med_arr[:, lo] * (1.0 - frac) + med_arr[:, hi] * frac
        else:
            pad_floor = np.repeat(np.median(mag, axis=1, keepdims=True).astype(np.float32), n_t, axis=1)

        band_weight = np.ones_like(freqs, dtype=np.float32)
        band_weight[(freqs < 160.0) | (freqs > 4800.0)] = 1.18
        pad_est = pad_floor * band_weight[:, None]

        mask = np.clip((mag - alpha * pad_est * strength_f) / (mag + np.float32(1e-7)), floor, np.float32(1.0))
        mask = ndimage.gaussian_filter(mask, sigma=(0.9, 0.7))

        _, y = signal.istft(
            Z * mask, fs=sr, nperseg=n_fft, noverlap=n_fft - hop, boundary=True
        )
        slice_start = start - p_start
        slice_end = slice_start + (end - start)
        if y.shape[0] >= slice_end:
            out[start:end] = y[slice_start:slice_end].astype(np.float32)
        else:
            valid = max(0, y.shape[0] - slice_start)
            out[start : start + valid] = y[slice_start : slice_start + valid].astype(np.float32)
            if valid < (end - start):
                out[start + valid : end] = 0.0
    return out


def _apply_soft_bleed_gate_inplace(audio: np.ndarray, sr: int, strength: float) -> None:
    """Memory-light RMS soft expander computed in short frames (~5 ms hop)."""
    strength = float(np.clip(strength, 0.0, 1.0))
    if strength < 0.01:
        return

    n, channels = audio.shape
    hop = max(128, int(sr * 0.005))  # 5 ms envelope resolution -> tiny array
    n_blocks = (n + hop - 1) // hop
    env = np.empty(n_blocks, dtype=np.float32)

    for b in range(n_blocks):
        s = b * hop
        e = min(n, s + hop)
        block = audio[s:e]
        env[b] = float(np.sqrt(np.mean(block * block) + 1e-12))

    # Smooth envelope over ~15 ms (3 blocks)
    env = np.convolve(env, np.ones(3, dtype=np.float32) / 3.0, mode="same")
    ref_level = float(np.percentile(env, 90))
    if ref_level < 1e-5:
        return

    threshold = ref_level * (0.04 + 0.16 * strength)
    floor = 1.0 - 0.82 * strength
    ratio = np.clip(env / max(threshold, 1e-7), 0.0, 1.0)
    gain_blocks = floor + (1.0 - floor) * (ratio ** 1.6)
    # Smooth transitions (~25 ms = 5 blocks)
    gain_blocks = np.convolve(gain_blocks, np.ones(5, dtype=np.float32) / 5.0, mode="same")
    gain_blocks = np.clip(gain_blocks, floor, 1.0)

    # Apply interpolated gain in chunks so peak RAM stays tiny
    centers = (np.arange(n_blocks, dtype=np.float32) + 0.5) * hop
    chunk = max(sr * 15, hop * 64)
    for start in range(0, n, chunk):
        end = min(n, start + chunk)
        idx = np.arange(start, end, dtype=np.float32)
        g = np.interp(idx, centers, gain_blocks).astype(np.float32)
        for ch in range(channels):
            audio[start:end, ch] *= g


def process_clarify(audio: np.ndarray, sr: int, settings: ClarifySettings) -> np.ndarray:
    """Low-RAM, zero-phase EQ + sustained-pad reduction + soft bleed gate offline.

    Processes one channel at a time in overlapping chunks to avoid large float64
    allocations even on long tracks. Returns float32 array of identical shape.
    """
    if audio.size == 0:
        return audio.copy()

    gc.collect()
    n, channels = audio.shape
    orig_peak = float(np.max(np.abs(audio)))
    nyq = sr * 0.5

    # Build combined SOS filter chain once (zero-phase precision in small chunks)
    sos_parts: list[np.ndarray] = []
    if settings.highpass_hz > 10.0 and settings.highpass_hz < nyq * 0.9:
        sos_parts.append(signal.butter(4, settings.highpass_hz / nyq, btype="highpass", output="sos"))
    if settings.lowpass_hz > 200.0 and settings.lowpass_hz < nyq * 0.92:
        sos_parts.append(signal.butter(4, settings.lowpass_hz / nyq, btype="lowpass", output="sos"))
    sos_eq = _peaking_eq_sos(settings.presence_freq_hz, settings.presence_db, q=1.15, sr=sr)
    if sos_eq is not None:
        sos_parts.append(sos_eq)
    sos_chain = np.vstack(sos_parts) if sos_parts else None

    out = np.empty((n, channels), dtype=np.float32)
    for ch in range(channels):
        x = np.asarray(audio[:, ch], dtype=np.float32)
        if sos_chain is not None:
            x = _apply_sos_chunked(x, sos_chain, sr)
        if settings.pad_reduction > 0.01:
            x = _suppress_sustained_pads_1d(x, sr, settings.pad_reduction)
        out[:, ch] = x

    if settings.bleed_gate > 0.01:
        _apply_soft_bleed_gate_inplace(out, sr, settings.bleed_gate)

    # Gentle safety limiter / level match (in-place)
    new_peak = float(np.max(np.abs(out)))
    if new_peak > 0.98:
        out *= np.float32(0.98 / new_peak)
    elif new_peak > 1e-5 and orig_peak > 1e-5 and new_peak > orig_peak * 1.15:
        out *= np.float32((orig_peak * 1.05) / new_peak)

    gc.collect()
    return np.ascontiguousarray(out, dtype=np.float32)
