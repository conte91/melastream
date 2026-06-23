from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QPen, QPaintEvent
from PySide6.QtWidgets import QWidget

from melastream import theme
from melastream.channels import Channel


class OsdBanner(QWidget):
    _BANNER_HEIGHT = 88
    _DISMISS_MS = 4000

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self._channel: Channel | None = None
        self._number_input = ""
        self._volume = 0
        self._muted = False
        self._seek_text = ""
        self._paused = False
        self._mode: str = "hidden"
        self._opacity = 0.0
        self._target_opacity = 0.0

        self._dismiss_timer = QTimer(self)
        self._dismiss_timer.setSingleShot(True)
        self._dismiss_timer.timeout.connect(self._start_fadeout)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._animate_opacity)

        self.hide()

    def show_channel(self, channel: Channel) -> None:
        self._channel = channel
        self._number_input = ""
        self._mode = "channel"
        self._target_opacity = 1.0
        self._anim_timer.start()
        self._dismiss_timer.start(self._DISMISS_MS)
        self.show()
        self.raise_()

    _VOLUME_DISMISS_MS = 1500

    def show_volume(self, volume: int, muted: bool) -> None:
        self._volume = volume
        self._muted = muted
        self._mode = "volume"
        self._target_opacity = 1.0
        self._anim_timer.start()
        self._dismiss_timer.start(self._VOLUME_DISMISS_MS)
        self.show()
        self.raise_()

    _SEEK_DISMISS_MS = 1200

    def show_paused(self) -> None:
        self._paused = True
        self._mode = "paused"
        self._target_opacity = 1.0
        self._anim_timer.start()
        self._dismiss_timer.stop()
        self.show()
        self.raise_()

    def hide_paused(self) -> None:
        if self._mode == "paused":
            self._paused = False
            self._start_fadeout()

    def show_seek(self, seconds: float) -> None:
        if seconds > 0:
            self._seek_text = f"\u25b6\u25b6 +{int(seconds)}s"
        else:
            self._seek_text = f"\u25c0\u25c0 {int(seconds)}s"
        self._mode = "seek"
        self._target_opacity = 1.0
        self._anim_timer.start()
        self._dismiss_timer.start(self._SEEK_DISMISS_MS)
        self.show()
        self.raise_()

    def show_number_input(self, digits: str) -> None:
        self._number_input = digits
        self._mode = "number_input"
        self._target_opacity = 1.0
        self._anim_timer.start()
        self._dismiss_timer.stop()
        self.show()
        self.raise_()

    def dismiss(self) -> None:
        self._start_fadeout()

    def _start_fadeout(self) -> None:
        self._target_opacity = 0.0
        self._anim_timer.start()

    def _animate_opacity(self) -> None:
        diff = self._target_opacity - self._opacity
        self._opacity += diff * 0.15
        if abs(diff) < 0.005:
            self._opacity = self._target_opacity
            self._anim_timer.stop()
            if self._opacity < 0.005:
                self._mode = "hidden"
                self.hide()
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._mode == "hidden":
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(self._opacity)

        if self._mode == "channel" and self._channel is not None:
            self._paint_channel_banner(p)
        elif self._mode == "number_input":
            self._paint_number_input(p)
        elif self._mode == "volume":
            self._paint_volume(p)
        elif self._mode == "paused":
            self._paint_paused(p)
        elif self._mode == "seek":
            self._paint_seek(p)

        p.end()

    def _paint_channel_banner(self, p: QPainter) -> None:
        w = self.width()
        h = self.height()
        bw = min(w - 96, 680)
        bh = self._BANNER_HEIGHT
        bx = (w - bw) / 2
        by = h - bh - 48

        rect = QRectF(bx, by, bw, bh)

        bg = QColor(theme.BG_PANEL)
        bg.setAlpha(230)
        p.setBrush(bg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(rect, 6, 6)

        p.setPen(QPen(QColor(theme.ACCENT), 2))
        p.drawLine(QPointF(bx + 16, by + 1), QPointF(bx + bw - 16, by + 1))

        assert self._channel is not None

        p.setFont(theme.font_osd_number())
        p.setPen(QColor(theme.ACCENT_BRIGHT))
        p.drawText(
            QRectF(bx + 24, by, 90, bh),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            str(self._channel.number),
        )

        p.setFont(theme.font_osd_name())
        p.setPen(QColor(theme.TEXT_BRIGHT))
        p.drawText(
            QRectF(bx + 120, by, bw - 200, bh),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._channel.name,
        )

        dot = QPointF(bx + bw - 36, by + bh / 2)
        glow = QColor(theme.LIVE_GREEN)
        glow.setAlpha(40)
        p.setBrush(glow)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(dot, 10, 10)
        p.setBrush(QColor(theme.LIVE_GREEN))
        p.drawEllipse(dot, 5, 5)

    def _paint_number_input(self, p: QPainter) -> None:
        w = self.width()
        h = self.height()
        bw = 280
        bh = 80
        bx = (w - bw) / 2
        by = h - bh - 48

        rect = QRectF(bx, by, bw, bh)

        bg = QColor(theme.BG_PANEL)
        bg.setAlpha(230)
        p.setBrush(bg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(rect, 6, 6)

        display = "  ".join(self._number_input + "_")
        p.setFont(theme.font_osd_number())
        p.setPen(QColor(theme.ACCENT_BRIGHT))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, display)

    def _paint_volume(self, p: QPainter) -> None:
        w = self.width()
        h = self.height()
        bw = 320
        bh = 64
        bx = (w - bw) / 2
        by = h - bh - 48

        rect = QRectF(bx, by, bw, bh)

        bg = QColor(theme.BG_PANEL)
        bg.setAlpha(230)
        p.setBrush(bg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(rect, 6, 6)

        p.setPen(QPen(QColor(theme.ACCENT), 2))
        p.drawLine(QPointF(bx + 16, by + 1), QPointF(bx + bw - 16, by + 1))

        label = "MUTED" if self._muted else f"{self._volume}%"
        p.setFont(theme.font_osd_name())
        p.setPen(QColor(theme.TEXT_DIM if self._muted else theme.TEXT_BRIGHT))
        p.drawText(
            QRectF(bx + 20, by + 8, 80, bh - 16),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )

        bar_x = bx + 108
        bar_y = by + (bh - 12) / 2
        bar_w = bw - 132
        bar_h = 12.0

        p.setBrush(QColor(theme.BG_BASE))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), 3, 3)

        fill_ratio = min(1.0, self._volume / 100.0)
        fill_color = theme.TEXT_DIM if self._muted else theme.ACCENT
        p.setBrush(QColor(fill_color))
        p.drawRoundedRect(QRectF(bar_x, bar_y, bar_w * fill_ratio, bar_h), 3, 3)

    def _paint_paused(self, p: QPainter) -> None:
        w = self.width()
        h = self.height()
        bw = 200
        bh = 64
        bx = (w - bw) / 2
        by = h - bh - 48

        rect = QRectF(bx, by, bw, bh)

        bg = QColor(theme.BG_PANEL)
        bg.setAlpha(230)
        p.setBrush(bg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(rect, 6, 6)

        p.setPen(QPen(QColor(theme.ACCENT), 2))
        p.drawLine(QPointF(bx + 16, by + 1), QPointF(bx + bw - 16, by + 1))

        # Pause bars
        bar_w = 6.0
        bar_h = 24.0
        bar_y = by + (bh - bar_h) / 2
        bar_x1 = bx + 28
        bar_x2 = bx + 42
        p.setBrush(QColor(theme.ACCENT_BRIGHT))
        p.drawRoundedRect(QRectF(bar_x1, bar_y, bar_w, bar_h), 2, 2)
        p.drawRoundedRect(QRectF(bar_x2, bar_y, bar_w, bar_h), 2, 2)

        p.setFont(theme.font_osd_name())
        p.setPen(QColor(theme.TEXT_BRIGHT))
        p.drawText(
            QRectF(bx + 60, by, bw - 80, bh),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "PAUSED",
        )

    def _paint_seek(self, p: QPainter) -> None:
        w = self.width()
        h = self.height()
        bw = 240
        bh = 64
        bx = (w - bw) / 2
        by = h - bh - 48

        rect = QRectF(bx, by, bw, bh)

        bg = QColor(theme.BG_PANEL)
        bg.setAlpha(230)
        p.setBrush(bg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(rect, 6, 6)

        p.setPen(QPen(QColor(theme.ACCENT), 2))
        p.drawLine(QPointF(bx + 16, by + 1), QPointF(bx + bw - 16, by + 1))

        p.setFont(theme.font_osd_name())
        p.setPen(QColor(theme.ACCENT_BRIGHT))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._seek_text)
