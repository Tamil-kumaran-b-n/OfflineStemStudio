from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class HardwareInfo:
    has_cuda: bool
    device: str
    device_name: str
    vram_gb: float
    cpu_count: int
    recommended_threads: int
    badge_text: str


def detect_hardware() -> HardwareInfo:
    """Detect CUDA GPU or CPU details locally without any external calls."""
    cpu_count = os.cpu_count() or 4
    recommended_threads = max(1, cpu_count - 1 if cpu_count > 2 else cpu_count)

    try:
        import torch

        if torch.cuda.is_available():
            props = torch.cuda.get_device_name(0)
            try:
                mem_bytes = torch.cuda.get_device_properties(0).total_memory
                vram_gb = round(mem_bytes / (1024 ** 3), 1)
            except Exception:
                vram_gb = 0.0
            short_name = props.replace("NVIDIA GeForce ", "").replace("NVIDIA ", "").strip()
            badge = f"GPU: CUDA • {short_name}" + (f" ({vram_gb:.0f} GB)" if vram_gb > 0 else "")
            return HardwareInfo(
                has_cuda=True,
                device="cuda",
                device_name=props,
                vram_gb=vram_gb,
                cpu_count=cpu_count,
                recommended_threads=recommended_threads,
                badge_text=badge,
            )
    except Exception:
        pass

    return HardwareInfo(
        has_cuda=False,
        device="cpu",
        device_name="CPU",
        vram_gb=0.0,
        cpu_count=cpu_count,
        recommended_threads=recommended_threads,
        badge_text=f"CPU Mode • {cpu_count} Threads",
    )


def apply_cpu_threads(threads: int) -> None:
    """Safely configure PyTorch CPU thread count."""
    clamped = max(1, min(os.cpu_count() or 64, int(threads)))
    try:
        import torch

        torch.set_num_threads(clamped)
    except Exception:
        pass
