from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsBlurEffect,
    QGraphicsScene,
    QGraphicsPixmapItem,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)


def _blur_pixmap(pixmap: QPixmap, radius: float = 12.0) -> QPixmap:
    """Fast, smooth blurred copy of a QPixmap using a downscale + blur pass."""
    if pixmap.isNull():
        return pixmap
    # Downscale to 1/4 for speed on CPU, blur, then paint stretched back up
    small = pixmap.scaled(
        max(1, pixmap.width() // 4),
        max(1, pixmap.height() // 4),
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(small)
    blur = QGraphicsBlurEffect()
    blur.setBlurRadius(radius)
    item.setGraphicsEffect(blur)
    scene.addItem(item)

    result = QPixmap(small.size())
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    scene.render(painter)
    painter.end()
    return result


class BlurModalOverlay(QWidget):
    """Reusable full-window blurred backdrop overlay for in-app modals."""

    closed = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self._bg_pixmap: QPixmap | None = None
        self._content_widget: QWidget | None = None
        self._allow_backdrop_close = True

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.hide()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Centered modal card frame
        self.card = QFrame(self)
        self.card.setObjectName("inAppModalCard")
        self.card.setStyleSheet(
            """
            QFrame#inAppModalCard {
                background-color: #0f172a;
                border: 1px solid #1e293b;
                border-radius: 16px;
            }
            """
        )
        self.card.setMaximumWidth(640)
        self.card.setMinimumWidth(520)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)

        # Top bar with close button
        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(16, 10, 12, 0)
        top_bar.addStretch()
        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("ghostBtn")
        self.close_btn.setFixedSize(30, 30)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.close_modal)
        top_bar.addWidget(self.close_btn)
        card_layout.addLayout(top_bar)

        # Scrollable container so tall dialogs fit smaller laptop screens
        self.scroll = QScrollArea(self.card)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.scroll.viewport().setAutoFillBackground(False)
        card_layout.addWidget(self.scroll, 1)

        outer.addWidget(self.card)

    def show_widget(
        self,
        widget: QWidget,
        backdrop_source: QWidget,
        *,
        max_width: int = 680,
        allow_backdrop_close: bool = True,
    ) -> None:
        self._allow_backdrop_close = allow_backdrop_close
        self.card.setMaximumWidth(max_width)
        self.card.setMinimumWidth(min(540, max(360, self.parentWidget().width() - 80)) if self.parentWidget() else 540)

        parent = self.parentWidget()
        if parent is not None:
            self.setGeometry(0, 0, parent.width(), parent.height())
            max_h = max(420, parent.height() - 56)
            self.card.setMaximumHeight(max_h)
            self.card.setMinimumHeight(min(640, max_h))

        raw = backdrop_source.grab()
        self._bg_pixmap = _blur_pixmap(raw, radius=10.0)

        old = self.scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        widget.setMinimumHeight(widget.sizeHint().height())
        self._content_widget = widget
        self.scroll.setWidget(widget)

        self.show()
        self.raise_()
        self.card.raise_()
        self.setFocus()
        self.repaint()

    def close_modal(self) -> None:
        if not self.isVisible():
            return
        self.hide()
        self._bg_pixmap = None
        old = self.scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        self._content_widget = None
        self.closed.emit()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self._bg_pixmap is not None and not self._bg_pixmap.isNull():
            painter.drawPixmap(self.rect(), self._bg_pixmap)
        # Dark semi-transparent scrim over the blur
        painter.fillRect(self.rect(), QColor(6, 10, 18, 175))
        painter.end()

    def mousePressEvent(self, event) -> None:
        if self._allow_backdrop_close and not self.card.geometry().contains(event.pos()):
            self.close_modal()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and self._allow_backdrop_close:
            self.close_modal()
            event.accept()
            return
        super().keyPressEvent(event)