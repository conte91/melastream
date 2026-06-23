from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QColor, QPaintEvent, QKeySequence, QShortcut, QMouseEvent, QResizeEvent
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QFrame,
)

from melastream import theme
from melastream.config import Config


def _qss_fonts(families: list[str]) -> str:
    return ", ".join(f'"{f}"' for f in families)


class SettingsDialog(QWidget):
    settings_saved = Signal(object)
    close_requested = Signal()

    _CARD_WIDTH = 480

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._config: Config | None = None
        self._opacity = 0.0
        self._target_opacity = 0.0

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._animate)

        # Escape shortcut works even when a QLineEdit has focus
        esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        esc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        esc.activated.connect(self._on_cancel)
        self._esc_shortcut = esc

        self._card = QFrame(self)
        self._card.setObjectName("settings_card")
        self._card.setFixedWidth(self._CARD_WIDTH)

        layout = QVBoxLayout(self._card)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)

        # Title
        title = QLabel("S E T T I N G S")
        title.setObjectName("settings_title")
        layout.addWidget(title)

        _add_divider(layout)

        # UDPXY toggle
        layout.addWidget(_section_label("UDPXY Proxy"))
        toggle_row = QHBoxLayout()
        toggle_row.setSpacing(8)
        self._btn_udpxy_on = _toggle_btn("Enabled")
        self._btn_udpxy_on.clicked.connect(lambda: self._set_udpxy(True))
        self._btn_udpxy_off = _toggle_btn("Disabled")
        self._btn_udpxy_off.clicked.connect(lambda: self._set_udpxy(False))
        toggle_row.addWidget(self._btn_udpxy_on)
        toggle_row.addWidget(self._btn_udpxy_off)
        layout.addLayout(toggle_row)

        # Proxy address
        layout.addWidget(_section_label("Proxy Address"))
        self._addr_input = QLineEdit()
        self._addr_input.setObjectName("settings_input")
        layout.addWidget(self._addr_input)

        # Playlist URL
        layout.addWidget(_section_label("Playlist URL"))
        self._playlist_input = QLineEdit()
        self._playlist_input.setObjectName("settings_input")
        layout.addWidget(self._playlist_input)

        # Fullscreen toggle
        layout.addWidget(_section_label("Start Fullscreen"))
        fs_row = QHBoxLayout()
        fs_row.setSpacing(8)
        self._btn_fs_on = _toggle_btn("Yes")
        self._btn_fs_on.clicked.connect(lambda: self._set_fs(True))
        self._btn_fs_off = _toggle_btn("No")
        self._btn_fs_off.clicked.connect(lambda: self._set_fs(False))
        fs_row.addWidget(self._btn_fs_on)
        fs_row.addWidget(self._btn_fs_off)
        layout.addLayout(fs_row)

        _add_divider(layout)

        # Action buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self._btn_cancel = QPushButton("Cancel")
        self._btn_cancel.setObjectName("btn_cancel")
        self._btn_cancel.clicked.connect(self._on_cancel)
        self._btn_save = QPushButton("Save")
        self._btn_save.setObjectName("btn_save")
        self._btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(self._btn_cancel)
        btn_row.addWidget(self._btn_save)
        layout.addLayout(btn_row)

        self._card.setStyleSheet(_build_stylesheet())
        self._card.hide()
        self.hide()

    # -- Toggle helpers --

    def _set_udpxy(self, enabled: bool) -> None:
        self._btn_udpxy_on.setChecked(enabled)
        self._btn_udpxy_off.setChecked(not enabled)
        self._addr_input.setEnabled(enabled)

    def _set_fs(self, enabled: bool) -> None:
        self._btn_fs_on.setChecked(enabled)
        self._btn_fs_off.setChecked(not enabled)

    # -- Show / hide --

    def show_dialog(self, config: Config) -> None:
        self._config = config
        self._addr_input.setText(config.udpxy_address)
        self._playlist_input.setText(config.playlist_url)
        self._set_udpxy(config.udpxy_enabled)
        self._set_fs(config.start_fullscreen)

        self._target_opacity = 1.0
        self._anim_timer.start()
        self.show()
        self.raise_()
        self._reposition_card()
        self._card.show()
        self._addr_input.setFocus()

    def hide_dialog(self) -> None:
        self._target_opacity = 0.0
        self._anim_timer.start()

    def _animate(self) -> None:
        diff = self._target_opacity - self._opacity
        self._opacity += diff * 0.18
        if abs(diff) < 0.005:
            self._opacity = self._target_opacity
            self._anim_timer.stop()
            if self._opacity < 0.005:
                self._card.hide()
                self.hide()
        self.update()

    def _reposition_card(self) -> None:
        cx = (self.width() - self._card.width()) // 2
        cy = (self.height() - self._card.sizeHint().height()) // 2
        self._card.move(cx, cy)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self._card.isVisible():
            self._reposition_card()

    # -- Actions --

    def _on_save(self) -> None:
        assert self._config is not None
        new = Config(
            udpxy_enabled=self._btn_udpxy_on.isChecked(),
            udpxy_address=self._addr_input.text(),
            playlist_url=self._playlist_input.text(),
            start_fullscreen=self._btn_fs_on.isChecked(),
            last_channel=self._config.last_channel,
            volume=self._config.volume,
            window_width=self._config.window_width,
            window_height=self._config.window_height,
        )
        self.settings_saved.emit(new)
        self.hide_dialog()

    def _on_cancel(self) -> None:
        self.close_requested.emit()
        self.hide_dialog()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        card_geo = self._card.geometry()
        if not card_geo.contains(event.position().toPoint()):
            self._on_cancel()

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        scrim = QColor(0, 0, 0, int(180 * self._opacity))
        p.fillRect(self.rect(), scrim)
        p.end()


# -- Helpers for building the card UI --

def _section_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("settings_label")
    return lbl


def _toggle_btn(text: str) -> QPushButton:
    btn = QPushButton(text)
    btn.setObjectName("toggle_btn")
    btn.setCheckable(True)
    return btn


def _add_divider(layout: QVBoxLayout) -> None:
    div = QFrame()
    div.setFrameShape(QFrame.Shape.HLine)
    div.setObjectName("settings_divider")
    layout.addWidget(div)


def _build_stylesheet() -> str:
    mono = _qss_fonts(theme._DISPLAY_FAMILIES)
    body = _qss_fonts(theme._BODY_FAMILIES)

    return f"""
        #settings_card {{
            background-color: {theme.BG_PANEL};
            border: 1px solid {theme.BORDER};
            border-radius: 8px;
        }}
        #settings_title {{
            color: {theme.ACCENT};
            font-family: {mono};
            font-size: 11px;
            font-weight: 500;
            letter-spacing: 3px;
            padding-bottom: 4px;
        }}
        #settings_divider {{
            border: none;
            border-top: 1px solid {theme.DIVIDER};
            margin: 4px 0;
        }}
        #settings_label {{
            color: {theme.TEXT_MUTED};
            font-family: {body};
            font-size: 12px;
            margin-bottom: 0;
        }}
        #settings_input {{
            background-color: {theme.BG_BASE};
            color: {theme.TEXT_BRIGHT};
            border: 1px solid {theme.BORDER};
            border-radius: 4px;
            padding: 8px 12px;
            font-family: {mono};
            font-size: 13px;
            selection-background-color: {theme.ACCENT_DIM};
        }}
        #settings_input:focus {{
            border-color: {theme.ACCENT};
        }}
        #settings_input:disabled {{
            color: {theme.TEXT_DIM};
            background-color: {theme.BG_VOID};
        }}
        #toggle_btn {{
            background-color: {theme.BG_BASE};
            color: {theme.TEXT_MUTED};
            border: 1px solid {theme.BORDER};
            border-radius: 4px;
            padding: 8px 16px;
            font-family: {body};
            font-size: 13px;
        }}
        #toggle_btn:checked {{
            background-color: {theme.ACCENT};
            color: {theme.BG_VOID};
            border-color: {theme.ACCENT};
            font-weight: bold;
        }}
        #toggle_btn:hover {{
            border-color: {theme.ACCENT_DIM};
        }}
        #btn_cancel {{
            background-color: {theme.BG_RAISED};
            color: {theme.TEXT_PRIMARY};
            border: 1px solid {theme.BORDER};
            border-radius: 4px;
            padding: 8px 24px;
            font-family: {body};
            font-size: 13px;
        }}
        #btn_cancel:hover {{
            background-color: {theme.BG_HOVER};
            border-color: {theme.ACCENT_DIM};
        }}
        #btn_save {{
            background-color: {theme.ACCENT};
            color: {theme.BG_VOID};
            border: 1px solid {theme.ACCENT};
            border-radius: 4px;
            padding: 8px 24px;
            font-family: {body};
            font-size: 13px;
            font-weight: bold;
        }}
        #btn_save:hover {{
            background-color: {theme.ACCENT_BRIGHT};
            border-color: {theme.ACCENT_BRIGHT};
        }}
    """
