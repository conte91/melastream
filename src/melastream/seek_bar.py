from PySide6.QtCore import Qt, QTimer, QRectF, Signal
from PySide6.QtGui import QPainter, QColor, QPen, QPaintEvent, QMouseEvent
from PySide6.QtWidgets import QWidget

from melastream import theme

# The seek bar sits at the very bottom of the video.
# It shows the timeshift buffer: how far back and ahead is cached.
# Clicking on it seeks to that position within the cached range.
#
# Layout (when expanded):
# ┌────────────────────────────────────────────────────────┐
# │ ████████████████████████████▌░░░░░░░░░░░░░░░░░  LIVE  │
# └────────────────────────────────────────────────────────┘
#   ^--- back buffer ---^  ^pos   ^--- forward cache ---^


class SeekBar(QWidget):
    seek_requested = Signal(float)
    go_live_requested = Signal()

    _COLLAPSED_HEIGHT = 4
    _EXPANDED_HEIGHT = 28
    _BAR_MARGIN = 12
    _LIVE_BTN_WIDTH = 52
    _LIVE_BTN_HEIGHT = 22

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)

        self._time_pos: float | None = None
        self._cache_ahead = 0.0
        self._total_buffered = 0.0
        self._expanded = False
        self._bar_height = float(self._COLLAPSED_HEIGHT)
        self._target_height = float(self._COLLAPSED_HEIGHT)
        self._visible_state = False
        self._hover_ratio: float | None = None

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._animate)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(3000)
        self._hide_timer.timeout.connect(self._collapse)

        self._update_timer = QTimer(self)
        self._update_timer.setInterval(500)
        self._update_timer.timeout.connect(self._request_update)

        self.hide()

    def set_cache_state(self, time_pos: float | None, cache_ahead: float | None) -> None:
        self._time_pos = time_pos
        self._cache_ahead = cache_ahead if cache_ahead is not None else 0.0
        if time_pos is not None:
            self._total_buffered = time_pos + self._cache_ahead
        self.update()

    def show_bar(self) -> None:
        if not self._visible_state:
            self._visible_state = True
            self.show()
            self._update_timer.start()
        self._target_height = float(self._EXPANDED_HEIGHT)
        self._expanded = True
        self._anim_timer.start()
        self._hide_timer.start()

    def _collapse(self) -> None:
        self._target_height = float(self._COLLAPSED_HEIGHT)
        self._expanded = False
        self._anim_timer.start()

    def hide_bar(self) -> None:
        self._visible_state = False
        self._update_timer.stop()
        self._hide_timer.stop()
        self.hide()

    def _animate(self) -> None:
        diff = self._target_height - self._bar_height
        self._bar_height += diff * 0.2
        if abs(diff) < 0.5:
            self._bar_height = self._target_height
            self._anim_timer.stop()
        self.update()

    def _request_update(self) -> None:
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        bar_rect = self._bar_rect()
        if bar_rect is not None and bar_rect.contains(event.position()):
            x = event.position().x() - bar_rect.x()
            self._hover_ratio = max(0.0, min(1.0, x / bar_rect.width()))
        else:
            self._hover_ratio = None
        self._hide_timer.start()
        if not self._expanded:
            self.show_bar()
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return

        live_rect = self._live_btn_rect()
        if live_rect is not None and live_rect.contains(event.position()):
            self.go_live_requested.emit()
            return

        bar_rect = self._bar_rect()
        if bar_rect is None or self._total_buffered <= 0:
            return

        x = event.position().x() - bar_rect.x()
        ratio = max(0.0, min(1.0, x / bar_rect.width()))

        if self._time_pos is None:
            return

        target_time = ratio * self._total_buffered
        offset = target_time - self._time_pos
        self.seek_requested.emit(offset)

    def leaveEvent(self, event: object) -> None:
        self._hover_ratio = None
        self.update()

    def _bar_rect(self) -> QRectF | None:
        if self._total_buffered <= 0:
            return None
        m = self._BAR_MARGIN
        bh = self._bar_height
        bar_w = self.width() - m * 2 - self._LIVE_BTN_WIDTH - 16
        bar_y = self.height() - bh - 4
        return QRectF(m, bar_y, bar_w, bh)

    def _live_btn_rect(self) -> QRectF | None:
        bar = self._bar_rect()
        if bar is None or not self._expanded:
            return None
        btn_x = bar.x() + bar.width() + 8
        btn_y = bar.y() + (bar.height() - self._LIVE_BTN_HEIGHT) / 2
        return QRectF(btn_x, btn_y, self._LIVE_BTN_WIDTH, self._LIVE_BTN_HEIGHT)

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._total_buffered <= 0 or self._time_pos is None:
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        bar = self._bar_rect()
        if bar is None:
            p.end()
            return

        bh = self._bar_height

        # Track background
        track_bg = QColor(theme.BG_PANEL)
        track_bg.setAlpha(180)
        p.setBrush(track_bg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(bar, bh / 2, bh / 2)

        # Filled portion (from start to current position)
        pos_ratio = self._time_pos / self._total_buffered
        fill_w = bar.width() * pos_ratio
        fill_rect = QRectF(bar.x(), bar.y(), fill_w, bh)
        p.setBrush(QColor(theme.ACCENT))
        p.drawRoundedRect(fill_rect, bh / 2, bh / 2)

        # Forward cache (dimmer, from position to live edge)
        cache_ratio = self._cache_ahead / self._total_buffered
        cache_rect = QRectF(bar.x() + fill_w, bar.y(), bar.width() * cache_ratio, bh)
        cache_color = QColor(theme.ACCENT_DIM)
        cache_color.setAlpha(120)
        p.setBrush(cache_color)
        p.drawRoundedRect(cache_rect, bh / 2, bh / 2)

        # Position marker
        marker_x = bar.x() + fill_w
        marker_r = max(4.0, bh / 2 + 2)
        marker_y = bar.y() + bh / 2
        p.setBrush(QColor(theme.ACCENT_BRIGHT))
        p.drawEllipse(marker_x - marker_r, marker_y - marker_r, marker_r * 2, marker_r * 2)

        # Hover indicator
        if self._hover_ratio is not None and self._expanded:
            hover_x = bar.x() + bar.width() * self._hover_ratio
            hover_line = QColor(theme.TEXT_BRIGHT)
            hover_line.setAlpha(120)
            p.setPen(hover_line)
            p.drawLine(int(hover_x), int(bar.y()), int(hover_x), int(bar.y() + bh))

        live_rect = self._live_btn_rect()
        if live_rect is not None:
            at_live = pos_ratio > 0.95

            if at_live:
                p.setBrush(QColor(theme.LIVE_GREEN))
                p.setPen(Qt.PenStyle.NoPen)
            else:
                btn_bg = QColor(theme.BG_RAISED)
                btn_bg.setAlpha(200)
                p.setBrush(btn_bg)
                p.setPen(QPen(QColor(theme.TEXT_DIM), 1))

            p.drawRoundedRect(live_rect, live_rect.height() / 2, live_rect.height() / 2)

            p.setFont(theme.font_header())
            p.setPen(QColor(theme.BG_VOID if at_live else theme.TEXT_MUTED))
            p.drawText(live_rect, Qt.AlignmentFlag.AlignCenter, "LIVE")

        p.end()
