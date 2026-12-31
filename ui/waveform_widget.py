from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class StemWaveBar(QWidget):
    """High-DPI interactive waveform seek bar for a single stem."""

    seek_requested = Signal(float)

    def __init__(self, color: QColor, bins: int = 240, parent=None):
        super().__init__(parent)
        self.color = color
        self.bins = bins
        self.peaks = np.zeros(bins, dtype=np.float32)
        self.progress = 0.0
        self.active = True
        self.hover_x: float | None = None
        self.setMinimumHeight(46)
        self.setMaximumHeight(54)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def set_audio(self, audio: np.ndarray) -> None:
        if audio.size == 0:
            self.peaks = np.zeros(self.bins, dtype=np.float32)
            self.update()
            return
        mono = np.max(np.abs(audio), axis=1) if audio.ndim == 2 else np.abs(audio)
        n = mono.shape[0]
        if n < self.bins:
            padded = np.zeros(self.bins, dtype=np.float32)
            padded[:n] = mono
            peaks = padded
        else:
            trim = (n // self.bins) * self.bins
            peaks = mono[:trim].reshape(self.bins, -1).max(axis=1)
        peak_max = float(peaks.max()) if peaks.size else 0.0
        if peak_max > 1e-6:
            # Slight dynamic compression makes quiet stems readable too
            peaks = np.clip((peaks / peak_max) ** 0.85, 0.0, 1.0)
        self.peaks = peaks.astype(np.float32)
        self.update()

    def set_progress(self, ratio: float) -> None:
        ratio = max(0.0, min(1.0, float(ratio)))
        if abs(ratio - self.progress) > 0.0008:
            self.progress = ratio
            self.update()

    def set_active(self, active: bool) -> None:
        if self.active != active:
            self.active = active
            self.update()

    def _ratio_from_x(self, x: float) -> float:
        return max(0.0, min(1.0, x / max(1.0, float(self.width()))))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            r = self._ratio_from_x(event.position().x())
            self.set_progress(r)
            self.seek_requested.emit(r)

    def mouseMoveEvent(self, event) -> None:
        self.hover_x = event.position().x()
        if event.buttons() & Qt.MouseButton.LeftButton:
            r = self._ratio_from_x(self.hover_x)
            self.set_progress(r)
            self.seek_requested.emit(r)
        else:
            self.update()

    def leaveEvent(self, event) -> None:
        self.hover_x = None
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        h = float(self.height())
        mid_y = h * 0.5

        bg_path = QPainterPath()
        bg_path.addRoundedRect(0.5, 0.5, max(1.0, w - 1.0), max(1.0, h - 1.0), 8, 8)
        painter.fillPath(bg_path, QColor("#0d121b"))

        painter.save()
        painter.setClipPath(bg_path)

        played_x = self.progress * w
        if self.active:
            tint = QColor(self.color)
            tint.setAlpha(28)
            painter.fillRect(0, 0, int(played_x), int(h), tint)

        # Draw crisp symmetric rounded waveform bars
        step = w / float(self.bins)
        bar_w = max(1.4, min(3.2, step * 0.62))
        unplayed_color = QColor(self.color if self.active else "#475569")
        unplayed_color.setAlpha(95 if self.active else 55)
        played_color = QColor(self.color if self.active else "#64748b")
        played_color.setAlpha(235 if self.active else 95)

        unplayed_pen = QPen(unplayed_color, bar_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        played_pen = QPen(played_color, bar_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)

        for i in range(self.bins):
            x = i * step + step * 0.5
            amp = max(2.0, float(self.peaks[i]) * (h * 0.40))
            painter.setPen(played_pen if x <= played_x else unplayed_pen)
            painter.drawLine(int(x), int(mid_y - amp), int(x), int(mid_y + amp))

        # Subtle hover guide
        if self.hover_x is not None:
            painter.setPen(QPen(QColor(255, 255, 255, 55), 1))
            painter.drawLine(int(self.hover_x), 0, int(self.hover_x), int(h))

        # Playhead line
        head_color = QColor("#f8fafc") if self.active else QColor("#94a3b8")
        painter.setPen(QPen(head_color, 1.8))
        painter.drawLine(int(played_x), 0, int(played_x), int(h))

        painter.restore()
        painter.setPen(QPen(QColor("#1f2b3e"), 1))
        painter.drawPath(bg_path)
