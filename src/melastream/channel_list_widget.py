from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, Signal
from PySide6.QtGui import (
    QPainter, QColor, QPen, QLinearGradient, QBrush,
    QPaintEvent, QKeyEvent, QWheelEvent, QMouseEvent,
)
from PySide6.QtWidgets import QWidget

from melastream import theme
from melastream.channels import Channel


class ChannelListOverlay(QWidget):
    channel_selected = Signal(object)
    close_requested = Signal()

    _PANEL_WIDTH = 380
    _ITEM_HEIGHT = 44
    _HEADER_HEIGHT = 80
    _GROUP_HEADER_HEIGHT = 32

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)

        self._channels: list[Channel] = []
        self._selected_idx = 0
        self._hover_idx: int | None = None
        self._scroll_offset = 0
        self._playing_channel: Channel | None = None
        self._slide_progress = 0.0
        self._slide_target = 0.0

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._animate)

        self.hide()

    def set_channels(self, channels: list[Channel]) -> None:
        self._channels = channels
        self._selected_idx = 0
        self._scroll_offset = 0
        self.update()

    def set_playing(self, channel: Channel | None) -> None:
        self._playing_channel = channel
        self.update()

    def show_list(self) -> None:
        self._slide_target = 1.0
        self._anim_timer.start()
        self.show()
        self.raise_()
        self.setFocus()

    def hide_list(self) -> None:
        self._slide_target = 0.0
        self._anim_timer.start()

    def _animate(self) -> None:
        diff = self._slide_target - self._slide_progress
        self._slide_progress += diff * 0.15
        if abs(diff) < 0.005:
            self._slide_progress = self._slide_target
            self._anim_timer.stop()
            if self._slide_progress < 0.005:
                self.hide()
        self.update()

    def _visible_count(self) -> int:
        available = self.height() - self._HEADER_HEIGHT - 20
        return max(1, available // self._ITEM_HEIGHT)

    def _ensure_visible(self) -> None:
        vis = self._visible_count()
        if self._selected_idx < self._scroll_offset:
            self._scroll_offset = self._selected_idx
        elif self._selected_idx >= self._scroll_offset + vis:
            self._scroll_offset = self._selected_idx - vis + 1

    def _is_group_start(self, idx: int) -> bool:
        if idx == 0:
            return True
        return self._channels[idx].group != self._channels[idx - 1].group

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()

        if key == Qt.Key.Key_Up and self._selected_idx > 0:
            self._selected_idx -= 1
            self._ensure_visible()
            self.update()
        elif key == Qt.Key.Key_Down and self._selected_idx < len(self._channels) - 1:
            self._selected_idx += 1
            self._ensure_visible()
            self.update()
        elif key == Qt.Key.Key_PageUp:
            self._selected_idx = max(0, self._selected_idx - self._visible_count())
            self._ensure_visible()
            self.update()
        elif key == Qt.Key.Key_PageDown:
            self._selected_idx = min(
                len(self._channels) - 1,
                self._selected_idx + self._visible_count(),
            )
            self._ensure_visible()
            self.update()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if len(self._channels) > 0:
                self.channel_selected.emit(self._channels[self._selected_idx])
        elif key == Qt.Key.Key_Escape:
            self.close_requested.emit()
        else:
            event.ignore()

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        step = 3
        if delta > 0:
            self._scroll_offset = max(0, self._scroll_offset - step)
        elif delta < 0:
            max_scroll = max(0, len(self._channels) - self._visible_count())
            self._scroll_offset = min(self._scroll_offset + step, max_scroll)
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        panel_right = int(self._PANEL_WIDTH * self._slide_progress)
        if event.position().x() > panel_right:
            self._hover_idx = None
            self.update()
            return

        y = event.position().y() - self._HEADER_HEIGHT
        if y < 0:
            self._hover_idx = None
        else:
            idx = int(y // self._ITEM_HEIGHT) + self._scroll_offset
            if 0 <= idx < len(self._channels):
                self._hover_idx = idx
            else:
                self._hover_idx = None
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return

        panel_right = int(self._PANEL_WIDTH * self._slide_progress)
        if event.position().x() > panel_right:
            self.close_requested.emit()
            return

        y = event.position().y() - self._HEADER_HEIGHT
        if y < 0:
            return
        idx = int(y // self._ITEM_HEIGHT) + self._scroll_offset
        if 0 <= idx < len(self._channels):
            self._selected_idx = idx
            self.channel_selected.emit(self._channels[idx])

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._slide_progress < 0.001:
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        pw = self._PANEL_WIDTH
        sx = int((self._slide_progress - 1.0) * pw)

        scrim = QColor(0, 0, 0, int(120 * self._slide_progress))
        p.fillRect(self.rect(), scrim)

        bg = QColor(theme.BG_DEEP)
        bg.setAlpha(240)
        p.setBrush(bg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRect(QRectF(sx, 0, pw, self.height()))

        p.setPen(QPen(QColor(theme.ACCENT_DIM), 1))
        p.drawLine(QPointF(sx + pw, 0), QPointF(sx + pw, self.height()))

        p.setFont(theme.font_header())
        p.setPen(QColor(theme.ACCENT))
        p.drawText(
            QRectF(sx + 24, 28, pw - 48, 24),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "CHANNELS",
        )

        line_y = 60.0
        grad = QLinearGradient(sx + 24, 0, sx + pw - 24, 0)
        grad.setColorAt(0.0, QColor(theme.ACCENT_DIM))
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(QPen(QBrush(grad), 1))
        p.drawLine(QPointF(sx + 24, line_y), QPointF(sx + pw - 24, line_y))

        y = float(self._HEADER_HEIGHT)
        max_y = float(self.height())

        for i in range(self._scroll_offset, len(self._channels)):
            ch = self._channels[i]

            if self._is_group_start(i):
                if y + self._GROUP_HEADER_HEIGHT > max_y:
                    break
                p.setFont(theme.font_header())
                p.setPen(QColor(theme.TEXT_MUTED))
                p.drawText(
                    QRectF(sx + 24, y + 8, pw - 48, self._GROUP_HEADER_HEIGHT - 8),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                    ch.group.upper(),
                )
                y += self._GROUP_HEADER_HEIGHT

            if y + self._ITEM_HEIGHT > max_y:
                break

            is_sel = i == self._selected_idx
            is_hover = self._hover_idx is not None and i == self._hover_idx and not is_sel
            is_playing = (
                self._playing_channel is not None
                and ch.number == self._playing_channel.number
            )

            if is_sel:
                sel_bg = QColor(theme.BG_RAISED)
                sel_bg.setAlpha(200)
                p.setBrush(sel_bg)
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRect(QRectF(sx, y, pw, self._ITEM_HEIGHT))
                p.setBrush(QColor(theme.ACCENT))
                p.drawRect(QRectF(sx, y + 6, 3, self._ITEM_HEIGHT - 12))
            elif is_hover:
                hov_bg = QColor(theme.BG_RAISED)
                hov_bg.setAlpha(100)
                p.setBrush(hov_bg)
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRect(QRectF(sx, y, pw, self._ITEM_HEIGHT))

            p.setFont(theme.font_channel_number())
            p.setPen(QColor(theme.ACCENT_BRIGHT if is_sel else theme.ACCENT_DIM))
            p.drawText(
                QRectF(sx + 16, y, 52, self._ITEM_HEIGHT),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{ch.number:3d}",
            )

            p.setFont(theme.font_channel_name())
            p.setPen(QColor(theme.TEXT_BRIGHT if is_sel else theme.TEXT_PRIMARY))
            p.drawText(
                QRectF(sx + 80, y, pw - 120, self._ITEM_HEIGHT),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                ch.name,
            )

            if is_playing:
                dot = QPointF(sx + pw - 24, y + self._ITEM_HEIGHT / 2)
                p.setBrush(QColor(theme.LIVE_GREEN))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(dot, 4, 4)

            y += self._ITEM_HEIGHT

        if self._scroll_offset > 0:
            tg = QLinearGradient(0, self._HEADER_HEIGHT, 0, self._HEADER_HEIGHT + 40)
            tg.setColorAt(0.0, QColor(theme.BG_DEEP))
            tg.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setBrush(tg)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRect(QRectF(sx, self._HEADER_HEIGHT, pw, 40))

        has_more_below = self._scroll_offset + self._visible_count() < len(self._channels)
        if has_more_below:
            bt = float(self.height() - 40)
            bg_grad = QLinearGradient(0, bt, 0, self.height())
            bg_grad.setColorAt(0.0, QColor(0, 0, 0, 0))
            bg_grad.setColorAt(1.0, QColor(theme.BG_DEEP))
            p.setBrush(bg_grad)
            p.drawRect(QRectF(sx, bt, pw, 40))

        total = len(self._channels)
        vis = self._visible_count()
        if total > vis:
            track_top = float(self._HEADER_HEIGHT + 8)
            track_h = float(self.height() - self._HEADER_HEIGHT - 16)
            thumb_ratio = vis / total
            thumb_h = max(24.0, track_h * thumb_ratio)
            scroll_range = max(1, total - vis)
            thumb_y = track_top + (self._scroll_offset / scroll_range) * (track_h - thumb_h)
            sb_x = float(sx + pw - 6)

            p.setBrush(QColor(theme.BG_BASE))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(sb_x, track_top, 3, track_h), 1.5, 1.5)
            p.setBrush(QColor(theme.ACCENT_DIM))
            p.drawRoundedRect(QRectF(sb_x, thumb_y, 3, thumb_h), 1.5, 1.5)

        p.end()
