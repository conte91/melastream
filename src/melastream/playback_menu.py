from dataclasses import dataclass

from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, Signal
from PySide6.QtGui import (
    QPainter, QColor, QPen, QLinearGradient, QBrush,
    QPaintEvent, QKeyEvent, QWheelEvent, QMouseEvent,
)
from PySide6.QtWidgets import QWidget

from melastream import theme
from melastream.mpv_widget import TrackInfo


@dataclass
class _MenuItem:
    section: str   # "audio" | "subtitle" | "volume" | "settings"
    label: str
    track_id: int  # meaningful for audio/subtitle; 0 otherwise
    active: bool   # currently active track


_SECTION_LABELS: dict[str, str] = {
    "audio": "AUDIO TRACK",
    "subtitle": "SUBTITLES",
    "volume": "VOLUME",
    "settings": "",
}


class PlaybackMenu(QWidget):
    audio_selected = Signal(int)
    subtitle_selected = Signal(int)
    volume_changed = Signal(int)
    mute_toggled = Signal()
    settings_requested = Signal()
    close_requested = Signal()

    _PANEL_WIDTH = 360
    _ITEM_HEIGHT = 44
    _HEADER_HEIGHT = 80
    _SECTION_GAP = 36

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)

        self._items: list[_MenuItem] = []
        self._selected_idx = 0
        self._hover_idx: int | None = None
        self._volume = 100
        self._muted = False
        self._slide_progress = 0.0
        self._slide_target = 0.0

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._animate)

        self.hide()

    def set_state(
        self,
        audio_tracks: list[TrackInfo],
        subtitle_tracks: list[TrackInfo],
        volume: int,
        muted: bool,
    ) -> None:
        self._volume = volume
        self._muted = muted
        self._items = []

        for t in audio_tracks:
            self._items.append(_MenuItem("audio", t.label, t.id, t.active))

        any_sub_active = any(t.active for t in subtitle_tracks)
        self._items.append(_MenuItem("subtitle", "Off", 0, not any_sub_active))
        for t in subtitle_tracks:
            self._items.append(_MenuItem("subtitle", t.label, t.id, t.active))

        self._items.append(_MenuItem("volume", "", 0, False))
        self._items.append(_MenuItem("settings", "Settings", 0, False))

        if self._selected_idx >= len(self._items):
            self._selected_idx = max(0, len(self._items) - 1)
        self.update()

    def update_volume(self, volume: int, muted: bool) -> None:
        self._volume = volume
        self._muted = muted
        self.update()

    def show_menu(self) -> None:
        self._slide_target = 1.0
        self._anim_timer.start()
        self.show()
        self.raise_()
        self.setFocus()

    def hide_menu(self) -> None:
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

    # -- Input --

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()

        if key == Qt.Key.Key_Up and self._selected_idx > 0:
            self._selected_idx -= 1
            self.update()
        elif key == Qt.Key.Key_Down and self._selected_idx < len(self._items) - 1:
            self._selected_idx += 1
            self.update()
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            if self._selected_item_is("volume"):
                delta = 5 if key == Qt.Key.Key_Right else -5
                new_vol = max(0, min(150, self._volume + delta))
                self._volume = new_vol
                self.volume_changed.emit(new_vol)
                self.update()
            else:
                event.ignore()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._activate_selected()
        elif key == Qt.Key.Key_Escape:
            self.close_requested.emit()
        else:
            event.ignore()

    def _selected_item_is(self, section: str) -> bool:
        if len(self._items) == 0:
            return False
        return self._items[self._selected_idx].section == section

    def _activate_selected(self) -> None:
        if len(self._items) == 0:
            return
        item = self._items[self._selected_idx]
        if item.section == "audio":
            self.audio_selected.emit(item.track_id)
        elif item.section == "subtitle":
            self.subtitle_selected.emit(item.track_id)
        elif item.section == "volume":
            self.mute_toggled.emit()
        elif item.section == "settings":
            self.settings_requested.emit()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pw = self._PANEL_WIDTH
        panel_left = self.width() - int(pw * self._slide_progress)
        if event.position().x() < panel_left:
            self._hover_idx = None
            self.update()
            return

        hit = self._item_at_y(event.position().y())
        if hit != self._hover_idx:
            self._hover_idx = hit
            self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return

        pw = self._PANEL_WIDTH
        panel_left = self.width() - int(pw * self._slide_progress)
        if event.position().x() < panel_left:
            self.close_requested.emit()
            return

        hit = self._item_at_y(event.position().y())
        if hit is not None:
            self._selected_idx = hit
            self._activate_selected()

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta > 0:
            new_vol = min(150, self._volume + 5)
        else:
            new_vol = max(0, self._volume - 5)
        self._volume = new_vol
        self.volume_changed.emit(new_vol)
        self.update()

    def _item_at_y(self, y_pos: float) -> int | None:
        y = float(self._HEADER_HEIGHT)
        prev_section = ""
        for i, item in enumerate(self._items):
            if item.section != prev_section:
                y += self._SECTION_GAP
                prev_section = item.section
            if y <= y_pos < y + self._ITEM_HEIGHT:
                return i
            y += self._ITEM_HEIGHT
        return None

    # -- Paint --

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._slide_progress < 0.001:
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        pw = self._PANEL_WIDTH
        sx = self.width() - int(pw * self._slide_progress)

        # Scrim
        scrim = QColor(0, 0, 0, int(120 * self._slide_progress))
        p.fillRect(self.rect(), scrim)

        # Panel background
        bg = QColor(theme.BG_DEEP)
        bg.setAlpha(240)
        p.setBrush(bg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRect(QRectF(sx, 0, pw, self.height()))

        # Left edge accent
        p.setPen(QPen(QColor(theme.ACCENT_DIM), 1))
        p.drawLine(QPointF(sx, 0), QPointF(sx, self.height()))

        # Header
        p.setFont(theme.font_header())
        p.setPen(QColor(theme.ACCENT))
        p.drawText(
            QRectF(sx + 24, 28, pw - 48, 24),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "PLAYBACK",
        )

        # Decorative line
        line_y = 60.0
        grad = QLinearGradient(sx + pw - 24, 0, sx + 24, 0)
        grad.setColorAt(0.0, QColor(theme.ACCENT_DIM))
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(QPen(QBrush(grad), 1))
        p.drawLine(QPointF(sx + 24, line_y), QPointF(sx + pw - 24, line_y))

        # Items
        y = float(self._HEADER_HEIGHT)
        prev_section = ""

        for i, item in enumerate(self._items):
            # Section header
            if item.section != prev_section:
                label = _SECTION_LABELS.get(item.section, "")
                if len(label) > 0:
                    p.setFont(theme.font_header())
                    p.setPen(QColor(theme.TEXT_MUTED))
                    p.drawText(
                        QRectF(sx + 24, y + 10, pw - 48, 20),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                        label,
                    )
                else:
                    # Divider before settings
                    div_y = y + self._SECTION_GAP / 2
                    p.setPen(QPen(QColor(theme.DIVIDER), 1))
                    p.drawLine(QPointF(sx + 24, div_y), QPointF(sx + pw - 24, div_y))
                y += self._SECTION_GAP
                prev_section = item.section

            is_sel = i == self._selected_idx
            is_hover = self._hover_idx is not None and i == self._hover_idx and not is_sel

            # Row highlight
            if is_sel:
                sel_bg = QColor(theme.BG_RAISED)
                sel_bg.setAlpha(200)
                p.setBrush(sel_bg)
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRect(QRectF(sx, y, pw, self._ITEM_HEIGHT))
                p.setBrush(QColor(theme.ACCENT))
                p.drawRect(QRectF(sx + pw - 3, y + 6, 3, self._ITEM_HEIGHT - 12))
            elif is_hover:
                hov_bg = QColor(theme.BG_RAISED)
                hov_bg.setAlpha(100)
                p.setBrush(hov_bg)
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRect(QRectF(sx, y, pw, self._ITEM_HEIGHT))

            if item.section == "volume":
                self._paint_volume(p, sx, y, pw, is_sel)
            elif item.section == "settings":
                p.setFont(theme.font_channel_name())
                color = theme.TEXT_BRIGHT if is_sel else theme.TEXT_MUTED
                p.setPen(QColor(color))
                p.drawText(
                    QRectF(sx + 24, y, pw - 48, self._ITEM_HEIGHT),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    "\u2699  Settings",
                )
            else:
                # Audio / subtitle item
                p.setFont(theme.font_channel_name())
                color = theme.TEXT_BRIGHT if is_sel else theme.TEXT_PRIMARY
                p.setPen(QColor(color))
                p.drawText(
                    QRectF(sx + 24, y, pw - 72, self._ITEM_HEIGHT),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    item.label,
                )
                if item.active:
                    dot = QPointF(sx + pw - 28, y + self._ITEM_HEIGHT / 2)
                    p.setBrush(QColor(theme.LIVE_GREEN))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(dot, 4, 4)

            y += self._ITEM_HEIGHT

        p.end()

    def _paint_volume(self, p: QPainter, sx: int, y: float, pw: int, is_sel: bool) -> None:
        bar_x = float(sx + 24)
        bar_y = y + 16
        bar_w = float(pw - 96)
        bar_h = 12.0

        # Track
        p.setBrush(QColor(theme.BG_BASE))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), 3, 3)

        # Fill
        fill_ratio = min(1.0, self._volume / 100.0)
        fill_color = theme.TEXT_DIM if self._muted else (theme.ACCENT if is_sel else theme.ACCENT_DIM)
        p.setBrush(QColor(fill_color))
        p.drawRoundedRect(QRectF(bar_x, bar_y, bar_w * fill_ratio, bar_h), 3, 3)

        # Label
        vol_text = "MUTED" if self._muted else f"{self._volume}%"
        p.setFont(theme.font_channel_number())
        p.setPen(QColor(theme.TEXT_BRIGHT if is_sel else theme.TEXT_MUTED))
        p.drawText(
            QRectF(bar_x + bar_w + 8, y, 60, self._ITEM_HEIGHT),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            vol_text,
        )
