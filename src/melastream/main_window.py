import threading
from contextlib import ExitStack
from pathlib import Path

from PySide6.QtCore import Qt, Slot, Signal, QTimer, QEvent, QObject
from PySide6.QtGui import QKeyEvent, QCloseEvent, QContextMenuEvent, QResizeEvent, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QMainWindow, QMessageBox, QApplication

from melastream import theme
from melastream.channels import Channel, build_proxy_url, fetch_playlist, parse_xspf
from melastream.config import CACHE_DIR, Config, save_config
from melastream.mpv_widget import MpvGLWidget
from melastream.osd import OsdBanner
from melastream.channel_list_widget import ChannelListOverlay
from melastream.playback_menu import PlaybackMenu
from melastream.seek_bar import SeekBar
from melastream.settings_dialog import SettingsDialog


class MainWindow(QMainWindow):
    _channels_loaded = Signal(list)
    _channels_error = Signal(str)

    def __init__(self, config: Config) -> None:
        super().__init__()

        self._config = config
        self._channels: list[Channel] = []
        self._current_channel: Channel | None = None
        self._guide_open = False
        self._playback_open = False
        self._settings_open = False
        self._number_buffer = ""
        self._muted = False
        self._paused = False
        self._cursor_hidden = False

        self._exit_stack = ExitStack()

        self.setWindowTitle("MelaStream")
        self.setMinimumSize(854, 480)
        self.resize(config.window_width, config.window_height)
        self.setStyleSheet(f"background-color: {theme.BG_VOID};")
        self.setMouseTracking(True)

        # mpv registered first — cleaned up last (LIFO)
        self._video = self._exit_stack.enter_context(MpvGLWidget(self))
        self.setCentralWidget(self._video)

        # Timers registered after mpv — stopped before mpv shuts down (LIFO)
        self._cursor_timer = QTimer(self)
        self._cursor_timer.setSingleShot(True)
        self._cursor_timer.setInterval(3000)
        self._cursor_timer.timeout.connect(self._hide_cursor)
        self._exit_stack.callback(self._cursor_timer.stop)

        self._number_timer = QTimer(self)
        self._number_timer.setSingleShot(True)
        self._number_timer.setInterval(1500)
        self._number_timer.timeout.connect(self._tune_number_input)
        self._exit_stack.callback(self._number_timer.stop)

        self._cache_timer = QTimer(self)
        self._cache_timer.setInterval(500)
        self._cache_timer.timeout.connect(self._update_seek_bar)
        self._exit_stack.callback(self._cache_timer.stop)

        self._channel_list = ChannelListOverlay(self._video)
        self._playback_menu = PlaybackMenu(self._video)
        self._settings_dlg = SettingsDialog(self._video)
        self._seek_bar = SeekBar(self._video)
        self._osd = OsdBanner(self._video)

        self._channel_list.channel_selected.connect(self._on_channel_selected)
        self._channel_list.close_requested.connect(self._close_guide)
        self._playback_menu.audio_selected.connect(self._on_audio_selected)
        self._playback_menu.subtitle_selected.connect(self._on_subtitle_selected)
        self._playback_menu.volume_changed.connect(self._on_volume_changed)
        self._playback_menu.mute_toggled.connect(self._on_mute_toggled)
        self._playback_menu.settings_requested.connect(self._open_settings)
        self._playback_menu.close_requested.connect(self._close_playback)
        self._settings_dlg.settings_saved.connect(self._on_settings_saved)
        self._settings_dlg.close_requested.connect(self._close_settings)
        self._seek_bar.seek_requested.connect(self._on_seek_requested)
        self._seek_bar.go_live_requested.connect(self._go_live)
        self._channels_loaded.connect(self._on_channels_loaded)
        self._channels_error.connect(self._on_channels_error)

        self._video.set_volume(config.volume)

        app = QApplication.instance()
        assert app is not None
        app.installEventFilter(self)

        if config.start_fullscreen:
            self.showFullScreen()

        self._load_channels_async()

    # ── Channel loading ──────────────────────────────────────────────

    def _load_channels_async(self) -> None:
        url = self._config.playlist_url
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache = CACHE_DIR / "tvchannels.xspf"

        def worker() -> None:
            try:
                xml = fetch_playlist(url, cache)
                channels = parse_xspf(xml)
                self._channels_loaded.emit(channels)
            except Exception as exc:
                self._channels_error.emit(str(exc))

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

    @Slot(list)
    def _on_channels_loaded(self, channels: list[Channel]) -> None:
        self._channels = channels
        self._channel_list.set_channels(channels)

        if self._config.last_channel > 0:
            for ch in channels:
                if ch.number == self._config.last_channel:
                    self._tune_channel(ch)
                    return
        self._open_guide()

    @Slot(str)
    def _on_channels_error(self, error: str) -> None:
        QMessageBox.critical(self, "Failed to load channels", error)

    # ── Tuning ───────────────────────────────────────────────────────

    def _tune_channel(self, channel: Channel) -> None:
        self._current_channel = channel
        if self._config.udpxy_enabled:
            url = build_proxy_url(channel, self._config.udpxy_address)
        else:
            url = channel.location
        self._paused = False
        self._video.play(url)
        self._channel_list.set_playing(channel)
        self._osd.show_channel(channel)
        self._cache_timer.start()
        self._config.last_channel = channel.number
        self._save_config_async()

    def _on_channel_selected(self, channel: object) -> None:
        assert isinstance(channel, Channel)
        self._tune_channel(channel)
        self._close_guide()

    def _switch_channel(self, direction: int) -> None:
        if len(self._channels) == 0:
            return
        if self._current_channel is None:
            self._tune_channel(self._channels[0])
            return
        current_idx: int | None = None
        for i, ch in enumerate(self._channels):
            if ch.number == self._current_channel.number:
                current_idx = i
                break
        if current_idx is None:
            return
        new_idx = (current_idx + direction) % len(self._channels)
        self._tune_channel(self._channels[new_idx])

    # ── Direct number entry ──────────────────────────────────────────

    def _handle_digit(self, digit: str) -> None:
        self._number_buffer += digit
        self._osd.show_number_input(self._number_buffer)
        self._number_timer.start()

    def _tune_number_input(self) -> None:
        if len(self._number_buffer) == 0:
            return
        target = int(self._number_buffer)
        self._number_buffer = ""
        for ch in self._channels:
            if ch.number == target:
                self._tune_channel(ch)
                return
        self._osd.dismiss()

    # ── Panel management ─────────────────────────────────────────────

    def _open_guide(self) -> None:
        if self._playback_open:
            self._playback_menu.hide_menu()
            self._playback_open = False
        if self._settings_open:
            self._settings_dlg.hide_dialog()
            self._settings_open = False
        self._guide_open = True
        self._channel_list.show_list()

    def _close_guide(self) -> None:
        self._guide_open = False
        self._channel_list.hide_list()

    def _open_playback(self) -> None:
        if self._guide_open:
            self._channel_list.hide_list()
            self._guide_open = False
        if self._settings_open:
            self._settings_dlg.hide_dialog()
            self._settings_open = False
        self._playback_open = True
        self._playback_menu.set_state(
            self._video.get_audio_tracks(),
            self._video.get_subtitle_tracks(),
            self._config.volume,
            self._muted,
        )
        self._playback_menu.show_menu()

    def _close_playback(self) -> None:
        self._playback_open = False
        self._playback_menu.hide_menu()

    def _open_settings(self) -> None:
        if self._playback_open:
            self._playback_menu.hide_menu()
            self._playback_open = False
        self._settings_open = True
        self._settings_dlg.show_dialog(self._config)

    def _close_settings(self) -> None:
        self._settings_open = False

    # ── Playback callbacks ───────────────────────────────────────────

    def _on_audio_selected(self, track_id: int) -> None:
        self._video.set_audio_track(track_id)
        self._refresh_playback_menu()

    def _on_subtitle_selected(self, track_id: int) -> None:
        self._video.set_subtitle_track(track_id)
        self._refresh_playback_menu()

    def _on_volume_changed(self, volume: int) -> None:
        self._config.volume = volume
        self._video.set_volume(volume)
        self._playback_menu.update_volume(volume, self._muted)
        self._osd.show_volume(volume, self._muted)

    def _on_mute_toggled(self) -> None:
        self._muted = not self._muted
        self._video.set_muted(self._muted)
        self._playback_menu.update_volume(self._config.volume, self._muted)
        self._osd.show_volume(self._config.volume, self._muted)

    def _refresh_playback_menu(self) -> None:
        self._playback_menu.set_state(
            self._video.get_audio_tracks(),
            self._video.get_subtitle_tracks(),
            self._config.volume,
            self._muted,
        )

    # ── Settings callback ────────────────────────────────────────────

    def _on_settings_saved(self, config: object) -> None:
        assert isinstance(config, Config)
        old_playlist = self._config.playlist_url
        self._config = config
        save_config(config)

        if config.playlist_url != old_playlist:
            self._load_channels_async()

        if self._current_channel is not None:
            self._tune_channel(self._current_channel)

    # ── Config persistence ───────────────────────────────────────────

    def _save_config_async(self) -> None:
        cfg = self._config

        def worker() -> None:
            save_config(cfg)

        threading.Thread(target=worker, daemon=True).start()

    # ── Cursor auto-hide ─────────────────────────────────────────────

    def _hide_cursor(self) -> None:
        if not self._guide_open and not self._playback_open and not self._settings_open:
            self.setCursor(Qt.CursorShape.BlankCursor)
            self._cursor_hidden = True

    def _show_cursor(self) -> None:
        if self._cursor_hidden:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self._cursor_hidden = False
        self._cursor_timer.start()

    _EDGE_THRESHOLD = 10

    # ── Events ───────────────────────────────────────────────────────

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.MouseMove and not self._settings_open:
            assert isinstance(event, QMouseEvent)
            self._show_cursor()
            pos = self.mapFromGlobal(event.globalPosition().toPoint())
            if 0 <= pos.y() <= self.height():
                if pos.x() <= self._EDGE_THRESHOLD and not self._guide_open:
                    self._open_guide()
                elif pos.x() >= self.width() - self._EDGE_THRESHOLD and not self._playback_open:
                    self._open_playback()
                if pos.y() >= self.height() - 60:
                    self._seek_bar.show_bar()
        return super().eventFilter(watched, event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self._show_cursor()
        super().mouseMoveEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        if self._settings_open:
            return
        if self._guide_open:
            self._close_guide()
        elif self._playback_open:
            self._close_playback()
        else:
            self._open_playback()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()

        # Settings modal blocks all other keys
        if self._settings_open:
            return

        # ── Global keys ──
        if key == Qt.Key.Key_Q:
            self.close()
            return
        if key == Qt.Key.Key_F:
            if self.isFullScreen():
                self.showNormal()
            else:
                self.showFullScreen()
            return
        if key == Qt.Key.Key_M:
            self._muted = not self._muted
            self._video.set_muted(self._muted)
            self._osd.show_volume(self._config.volume, self._muted)
            if self._playback_open:
                self._playback_menu.update_volume(self._config.volume, self._muted)
            return

        # ── Panel toggles ──
        if key == Qt.Key.Key_G:
            if self._guide_open:
                self._close_guide()
            else:
                self._open_guide()
            return
        if key == Qt.Key.Key_P:
            if self._playback_open:
                self._close_playback()
            else:
                self._open_playback()
            return
        if key == Qt.Key.Key_S and not self._guide_open and not self._playback_open:
            self._open_settings()
            return

        # ── Escape cascade ──
        if key == Qt.Key.Key_Escape:
            if self._guide_open:
                self._close_guide()
            elif self._playback_open:
                self._close_playback()
            elif self.isFullScreen():
                self.showNormal()
            return

        # ── Watching-only keys (no panel open) ──
        if not self._guide_open and not self._playback_open:
            if key == Qt.Key.Key_Space:
                self._toggle_pause()
                return
            if key == Qt.Key.Key_Left:
                self._seek(-10)
                return
            if key == Qt.Key.Key_Right:
                self._seek(10)
                return
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._open_guide()
                return
            if key == Qt.Key.Key_Up:
                self._switch_channel(-1)
                return
            if key == Qt.Key.Key_Down:
                self._switch_channel(1)
                return
            if key == Qt.Key.Key_I:
                if self._current_channel is not None:
                    self._osd.show_channel(self._current_channel)
                return
            if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
                self._handle_digit(str(key - Qt.Key.Key_0))
                return
            if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
                self._adjust_volume(5)
                return
            if key == Qt.Key.Key_Minus:
                self._adjust_volume(-5)
                return

        super().keyPressEvent(event)

    def _toggle_pause(self) -> None:
        self._paused = not self._paused
        self._video.set_paused(self._paused)
        if self._paused:
            self._osd.show_paused()
        else:
            self._osd.hide_paused()

    def _seek(self, seconds: float) -> None:
        self._video.seek(seconds)
        self._osd.show_seek(seconds)

    def _on_seek_requested(self, offset: float) -> None:
        self._video.seek(offset)

    def _go_live(self) -> None:
        cache_ahead = self._video.get_cache_duration()
        if cache_ahead is not None and cache_ahead > 0:
            self._video.seek(cache_ahead)
        if self._paused:
            self._toggle_pause()

    def _update_seek_bar(self) -> None:
        self._seek_bar.set_cache_state(
            self._video.get_time_pos(),
            self._video.get_cache_duration(),
        )

    def _adjust_volume(self, delta: int) -> None:
        vol = max(0, min(150, self._config.volume + delta))
        self._config.volume = vol
        self._video.set_volume(vol)
        self._osd.show_volume(vol, self._muted)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if not self._guide_open and not self._playback_open and not self._settings_open:
            delta = event.angleDelta().y()
            self._adjust_volume(5 if delta > 0 else -5)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if not self.isFullScreen():
            self._config.window_width = event.size().width()
            self._config.window_height = event.size().height()

    def closeEvent(self, event: QCloseEvent) -> None:
        save_config(self._config)
        self._exit_stack.close()
        super().closeEvent(event)
