# MelaStream

A TV-like streaming interface for Init7 IPTV (TV7). Built with PySide6 and libmpv.

Channel guide, playback controls, timeshift buffering, and a broadcast-noir aesthetic.

## Requirements

- Python 3.12+
- mpv (with libmpv) installed on the system
- An Init7 internet connection with TV7 enabled

### Linux (Arch)

```
sudo pacman -S mpv
```

### macOS

```
brew install mpv
```

## Install

```
uv sync
uv run melastream
```

Or with pip:

```
pip install -e .
melastream
```

## Usage

The app starts, fetches the Init7 channel list, and either resumes your last channel or opens the guide.

### Keyboard

| Key | Action |
|---|---|
| Enter | Open channel guide |
| Up / Down | Switch channel (watching) or navigate (guide open) |
| Left / Right | Seek -10s / +10s |
| Space | Pause / play |
| G | Toggle channel guide |
| P | Toggle playback menu (audio tracks, subtitles, volume) |
| S | Open settings |
| F | Toggle fullscreen |
| M | Mute / unmute |
| +/- | Volume up / down |
| 0-9 | Direct channel number entry |
| I | Show channel info OSD |
| Q | Quit |
| Escape | Close panel / exit fullscreen |

### Mouse

- Move to **left edge** to open the channel guide
- Move to **right edge** to open the playback menu
- **Right-click** toggles the playback menu
- **Scroll wheel** adjusts volume
- Move to **bottom edge** to show the seek bar
- Click the **seek bar** to jump within the buffer
- Click **LIVE** pill to jump back to the live edge
- Cursor auto-hides after 3 seconds

### Timeshift

MelaStream buffers up to 2 GB in each direction. Pause during ads, wait for them to finish, then skip ahead with the seek bar or arrow keys.

## Configuration

Settings are stored in `$XDG_CONFIG_HOME/melastream/config.json` (usually `~/.config/melastream/config.json`). You can edit them in the app via the settings panel (S key or from the playback menu).

- **UDPXY Proxy**: enable/disable and set the address of your udpxy instance. When disabled, plays directly from multicast.
- **Playlist URL**: the XSPF playlist URL (default: Init7's `tvchannels.xspf`)
- **Start Fullscreen**: whether to launch in fullscreen mode

The playlist is cached in `$XDG_CACHE_HOME/melastream/` and refreshed weekly.

## Architecture

```
src/melastream/
    app.py                  QApplication bootstrap
    main_window.py          Orchestrator: panels, keys, mouse, lifecycle
    mpv_widget.py           QOpenGLWidget + libmpv render API (context manager)
    channels.py             XSPF parser, channel model, region grouping
    config.py               XDG-aware JSON config (platformdirs)
    theme.py                Color palette + font definitions
    channel_list_widget.py  Left panel: channel guide with group headers
    playback_menu.py        Right panel: audio/subs/volume
    settings_dialog.py      Modal: proxy, playlist, fullscreen settings
    osd.py                  Bottom banner: channel info, volume, pause, seek
    seek_bar.py             Bottom seek bar with LIVE button
```

All video rendering goes through mpv's OpenGL render API — the app owns the GL context, mpv renders frames into it. Overlays are QPainter-based QWidgets on top of the GL surface.

## License

AGPL-3.0-only. See [LICENSE](LICENSE).
