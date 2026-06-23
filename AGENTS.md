# Agent Instructions for MelaStream

## What this project is

A desktop TV streaming app for Init7 IPTV. PySide6 for the GUI, libmpv (via python-mpv) for video playback. It runs on Linux and macOS.

## How to run it

```
uv sync && uv run melastream
```

You need `mpv` installed on the system (`pacman -S mpv` or `brew install mpv`).

## Code style

The following rules apply to all code in this project:

- **Offensive programming**: crash early and loud on internal errors. No silent fallbacks.
- **No implicit boolean casts**: `if len(x) > 0:` not `if x:`, unless `x` is already `bool`.
- **No properties**: use explicit methods. `@property` is forbidden.
- **All instance attributes in `__init__`**: never spawn attributes in other methods.
- **No unnecessary comments**: comments explain "why", never "what". No section separator comments unless the method is inherently long (paint methods, `__init__` building UI).
- **No unnecessary defaults**: don't initialize to `None` or `0` "just in case". If a value is always set before use, make that explicit.
- **Exceptions only at boundaries**: `try/except` only for external I/O (network, files, mpv API). Internal code should crash.
- **Type annotations**: annotate function signatures. Don't annotate when the type is obvious from the literal (`x = False` not `x: bool = False`).
- **Use `None` not sentinel values**: `int | None` with `None`, not `-1` as "no value".
- **Context managers for lifecycle**: classes with setup/teardown must be context managers with `_entered` guards. Use `ExitStack` for multi-resource cleanup. See `MpvGLWidget` for the pattern.

## Architecture

`MainWindow` is the orchestrator. It owns all state (volume, mute, pause, current channel) and pushes to mpv — never reads state back from mpv. mpv is a sink, the app is the source of truth.

`MpvGLWidget` is a context manager wrapping libmpv. It creates the player on `__enter__`, destroys it on `__exit__`. All public methods guard with `if not self._entered: raise RuntimeError(...)`. `MainWindow` manages its lifecycle via `ExitStack`.

Overlays (`ChannelListOverlay`, `PlaybackMenu`, `SettingsDialog`, `OsdBanner`, `SeekBar`) are children of `MpvGLWidget`. They render with `QPainter` on translucent backgrounds. They're sized to fill the parent via `MpvGLWidget.resizeEvent`. They communicate with `MainWindow` via Qt signals.

## Key files

- `main_window.py` — the big one. Key dispatch, panel management, signal wiring, lifecycle.
- `mpv_widget.py` — libmpv integration. OpenGL render context, playback controls.
- `channels.py` — XSPF parsing, channel grouping by region/language.
- `theme.py` — all colors and fonts live here. Never hardcode colors elsewhere.
- `config.py` — JSON config with XDG paths via `platformdirs`.

## External dependencies

- **python-mpv** (`mpv` on PyPI): ctypes wrapper around libmpv. The callback type for GL proc address is `mpv.MpvGlGetProcAddressFn`. Always check the actual source at `github.com/jaseg/python-mpv` before using API names — don't guess.
- **PySide6**: Qt 6 bindings. `QShortcut` is in `QtGui`, not `QtWidgets`. Event handler signatures must match Qt's expected types exactly (`QMouseEvent`, `QWheelEvent`, `QContextMenuEvent`, etc. — never `object`).
- **platformdirs**: XDG directory resolution. Never compute `~/.config` or `~/.cache` by hand.

## Testing

No tests yet. When adding tests, follow the code style: top-level `def test_*()` functions, test only the public API, contract-focused assertions, mocks in `*_mocks.py` files near the runtime module.
