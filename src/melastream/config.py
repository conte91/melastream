import json
from dataclasses import dataclass, asdict
from pathlib import Path

from platformdirs import user_config_path, user_cache_path

_CONFIG_DIR = user_config_path("melastream")
_CONFIG_FILE = _CONFIG_DIR / "config.json"

CACHE_DIR = user_cache_path("melastream")


@dataclass
class Config:
    udpxy_enabled: bool = False
    udpxy_address: str = ""
    playlist_url: str = "https://api.init7.net/tvchannels.xspf"
    start_fullscreen: bool = True
    last_channel: int = 0
    volume: int = 100
    window_width: int = 1280
    window_height: int = 720


def load_config() -> Config:
    if not _CONFIG_FILE.exists():
        return Config()

    try:
        data = json.loads(_CONFIG_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return Config()

    kwargs: dict[str, object] = {}
    for field_name in Config.__dataclass_fields__:
        if field_name in data:
            kwargs[field_name] = data[field_name]
    return Config(**kwargs)


def save_config(config: Config) -> None:
    _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    _CONFIG_FILE.write_text(
        json.dumps(asdict(config), indent=2) + "\n",
        encoding="utf-8",
    )
