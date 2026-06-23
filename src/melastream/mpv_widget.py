import ctypes
import locale
import platform
from contextlib import ExitStack
from dataclasses import dataclass
from types import TracebackType

from PySide6.QtCore import Qt, Slot, QMetaObject
from PySide6.QtGui import QResizeEvent
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QWidget

import mpv


@dataclass(frozen=True)
class TrackInfo:
    id: int
    label: str
    active: bool


def _gl_proc_linux(name: bytes) -> int:
    egl_addr: int | None = None
    try:
        lib = ctypes.cdll.LoadLibrary("libEGL.so.1")
        lib.eglGetProcAddress.restype = ctypes.c_void_p
        lib.eglGetProcAddress.argtypes = [ctypes.c_char_p]
        egl_addr = lib.eglGetProcAddress(name)
    except OSError:
        pass

    if egl_addr is not None and egl_addr != 0:
        return egl_addr

    lib = ctypes.cdll.LoadLibrary("libGL.so.1")
    lib.glXGetProcAddressARB.restype = ctypes.c_void_p
    lib.glXGetProcAddressARB.argtypes = [ctypes.c_char_p]
    addr = lib.glXGetProcAddressARB(name)
    if addr is None:
        return 0
    return addr


def _gl_proc_darwin(name: bytes) -> int:
    lib = ctypes.cdll.LoadLibrary(
        "/System/Library/Frameworks/OpenGL.framework/OpenGL"
    )
    lib.CGLGetProcAddress.restype = ctypes.c_void_p
    lib.CGLGetProcAddress.argtypes = [ctypes.c_char_p]
    addr = lib.CGLGetProcAddress(name)
    if addr is None:
        return 0
    return addr


_PLATFORM = platform.system()

if _PLATFORM == "Linux":
    _resolve_gl_proc = _gl_proc_linux
elif _PLATFORM == "Darwin":
    _resolve_gl_proc = _gl_proc_darwin
else:
    raise RuntimeError(f"Unsupported platform: {_PLATFORM}")


def _gl_get_proc_address(_ctx: ctypes.c_void_p, name: bytes) -> int:
    return _resolve_gl_proc(name)


# Wrap as ctypes function pointer; must be kept alive at module level
_GL_PROC_ADDR_FN = mpv.MpvGlGetProcAddressFn(_gl_get_proc_address)


def _extract_tracks(raw_list: list[dict], track_type: str) -> list[TrackInfo]:
    result: list[TrackInfo] = []
    for t in raw_list:
        if t.get("type") != track_type:
            continue
        title = t.get("title", "")
        lang = t.get("lang", "")
        if len(title) > 0:
            label = title
        elif len(lang) > 0:
            label = lang.upper()
        else:
            label = f"Track {t['id']}"
        result.append(TrackInfo(
            id=t["id"],
            label=label,
            active=bool(t.get("selected", False)),
        ))
    return result


class MpvGLWidget(QOpenGLWidget):

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        locale.setlocale(locale.LC_NUMERIC, "C")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self._entered = False
        self._exit_stack: ExitStack | None = None
        self._player: mpv.MPV | None = None
        self._ctx: mpv.MpvRenderContext | None = None

    def __enter__(self) -> "MpvGLWidget":
        if self._entered:
            raise RuntimeError("MpvGLWidget already entered")
        self._exit_stack = ExitStack()
        self._player = mpv.MPV(
            vo="libmpv",
            hwdec="auto-safe",
            keep_open="yes",
            idle="yes",
            input_default_bindings=False,
            input_vo_keyboard=False,
            osc=False,
            osd_level=0,
            cache="yes",
            demuxer_max_bytes=2 * 1024**3,      # 2 GB forward buffer for timeshift
            demuxer_max_back_bytes=2 * 1024**3,  # 2 GB backward buffer
        )
        self._exit_stack.callback(self._player.terminate)
        self._entered = True
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if not self._entered:
            raise RuntimeError("MpvGLWidget.__exit__ called before __enter__")
        if self._ctx is not None:
            self._ctx.free()
            self._ctx = None
        assert self._exit_stack is not None
        self._exit_stack.close()
        self._exit_stack = None
        self._player = None
        self._entered = False

    def initializeGL(self) -> None:
        if not self._entered:
            raise RuntimeError("initializeGL called before entering MpvGLWidget")
        assert self._player is not None
        self._ctx = mpv.MpvRenderContext(
            self._player,
            "opengl",
            opengl_init_params={"get_proc_address": _GL_PROC_ADDR_FN},
        )
        self._ctx.update_cb = self._on_mpv_update

    def _on_mpv_update(self) -> None:
        QMetaObject.invokeMethod(
            self, "_do_update", Qt.ConnectionType.QueuedConnection
        )

    @Slot()
    def _do_update(self) -> None:
        if self.window().isMinimized():
            self.makeCurrent()
            if self._ctx is not None:
                self._ctx.render(flip_y=True, opengl_fbo={
                    "fbo": self.defaultFramebufferObject(),
                    "w": 1, "h": 1,
                })
            self.doneCurrent()
            return
        self.update()

    def paintGL(self) -> None:
        if self._ctx is None:
            return
        r = self.devicePixelRatio()
        self._ctx.render(flip_y=True, opengl_fbo={
            "fbo": self.defaultFramebufferObject(),
            "w": int(self.width() * r),
            "h": int(self.height() * r),
        })

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        for child in self.children():
            if isinstance(child, QWidget):
                child.resize(event.size())

    def play(self, url: str) -> None:
        if not self._entered:
            raise RuntimeError("play() called before entering MpvGLWidget")
        assert self._player is not None
        self._player.command("loadfile", url, "replace")

    def stop(self) -> None:
        if not self._entered:
            raise RuntimeError("stop() called before entering MpvGLWidget")
        assert self._player is not None
        self._player.command("stop")

    def get_audio_tracks(self) -> list[TrackInfo]:
        if not self._entered:
            raise RuntimeError("get_audio_tracks() called before entering MpvGLWidget")
        assert self._player is not None
        tl = self._player.track_list
        if tl is None:
            return []
        return _extract_tracks(tl, "audio")

    def get_subtitle_tracks(self) -> list[TrackInfo]:
        if not self._entered:
            raise RuntimeError("get_subtitle_tracks() called before entering MpvGLWidget")
        assert self._player is not None
        tl = self._player.track_list
        if tl is None:
            return []
        return _extract_tracks(tl, "sub")

    def set_audio_track(self, track_id: int) -> None:
        if not self._entered:
            raise RuntimeError("set_audio_track() called before entering MpvGLWidget")
        assert self._player is not None
        self._player.aid = track_id

    def set_subtitle_track(self, track_id: int) -> None:
        if not self._entered:
            raise RuntimeError("set_subtitle_track() called before entering MpvGLWidget")
        assert self._player is not None
        self._player.sid = track_id if track_id > 0 else "no"

    def set_volume(self, volume: int) -> None:
        if not self._entered:
            raise RuntimeError("set_volume() called before entering MpvGLWidget")
        assert self._player is not None
        self._player.volume = volume

    def set_muted(self, muted: bool) -> None:
        if not self._entered:
            raise RuntimeError("set_muted() called before entering MpvGLWidget")
        assert self._player is not None
        self._player.mute = muted

    def set_paused(self, paused: bool) -> None:
        if not self._entered:
            raise RuntimeError("set_paused() called before entering MpvGLWidget")
        assert self._player is not None
        self._player.pause = paused

    def seek(self, seconds: float) -> None:
        if not self._entered:
            raise RuntimeError("seek() called before entering MpvGLWidget")
        assert self._player is not None
        self._player.seek(seconds)

    def get_time_pos(self) -> float | None:
        if not self._entered:
            raise RuntimeError("get_time_pos() called before entering MpvGLWidget")
        assert self._player is not None
        return self._player.time_pos

    def get_cache_duration(self) -> float | None:
        if not self._entered:
            raise RuntimeError("get_cache_duration() called before entering MpvGLWidget")
        assert self._player is not None
        return self._player.demuxer_cache_duration
