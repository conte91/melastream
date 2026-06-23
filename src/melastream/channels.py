from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree
import time
import urllib.request

_XSPF_NS = "http://xspf.org/ns/0/"
_MAX_CACHE_AGE_SECONDS = 7 * 24 * 60 * 60


@dataclass(frozen=True)
class Channel:
    number: int
    name: str
    location: str  # raw from XSPF, e.g. "udp://@239.77.0.77:5000"
    group: str = ""


# Prefix → group. Order matters: first match wins.
_GROUP_RULES: list[tuple[list[str], str]] = [
    (["SRF"], "Swiss German"),
    (["RTS"], "Swiss French"),
    (["RSI"], "Swiss Italian"),
    (["3+", "4+", "5+", "6+", "S1", "SWISS 1", "Puls 8", "Helvetia", "Swiss Sport",
      "blue Zoom D", "7+", "TV 24", "TV 25", "STAR TV"], "Swiss General"),
    (["TeleZüri", "Tele Bärn", "Telebasel", "Tele M1", "Tele Top", "TVO", "Tele Z",
      "Tele 1", "TV Südostschweiz", "TeleBielingue", "ShF", "Tele D", "Kanal 9",
      "TeleTicino"], "Swiss Regional"),
    (["la télé", "léman bleu", "Canal Alpha", "Télé Versoix", "TVM3",
      "blue Zoom F"], "Swiss Romande"),
    (["Das Erste", "ZDF", "3Sat", "arte D", "ARD", "SWR", "BR Fernsehen", "WDR",
      "NDR", "MDR", "rbb", "hr Fernsehen", "SR Fernsehen", "Radio Bremen",
      "Phoenix", "tagesschau", "ZDFinfo", "ZDFneo", "ONE", "KiKA"], "Germany Public"),
    (["RTL", "SAT.1", "ProSieben", "RTLZWEI", "Kabel Eins", "VOX", "NITRO",
      "Sixx", "RTL up", "Super RTL", "TOGGO", "DMAX", "TLC", "N24",
      "Tele 5", "Comedy Central", "MTV", "DF1", "Deluxe"], "Germany Commercial"),
    (["ORF", "Servus TV"], "Austria"),
    (["TF 1", "France 2", "France 3", "France 4", "France 5", "M6", "arte F",
      "CANAL+", "W9", "TMC", "TFX", "6ter", "RMC", "BFM", "France 24 E",
      "France 24", "TV5MONDE", "Gulli", "KTO", "CARAC"], "France"),
    (["Rai", "LA 7", "La 7", "TV8", "Canale", "Rete 4", "Italia", "TV2000",
      "Telelombardia", "TGCOM", "Boing", "Super!", "frisbee", "K2", "Cartoonito",
      "Warner TV", "Focus", "TOPcrime", "La 5", "IRIS", "DMAX italia", "Real Time",
      "NOVE", "Giallo", "Deejay TV", "RadioItaliaTV", "RTL 102.5",
      "Sportitalia", "Super Tennis"], "Italy"),
    (["BBC", "ITV", "Channel 4", "Channel 5", "E4", "Film 4", "5 STAR",
      "5 USA", "CBBC", "Cbeebies", "More4"], "United Kingdom"),
    (["CNN", "CNBC", "Bloomberg", "Sky News", "euronews E", "Al Jazeera English",
      "DW Europe"], "News International"),
    (["TRT", "KANAL 7", "HABERTURK", "Eurostar", "CNN Türk", "Euro D",
      "TGRT", "Beyaz", "Sterk"], "Turkey"),
    (["TVE", "Canal 24 Horas", "TVGA", "RTP"], "Spain & Portugal"),
    (["BVN", "TVR", "TVP", "Polonia", "Duna", "BN", "TVCG", "TV4E",
      "RTK", "RTSH"], "Eastern Europe"),
    (["Kuwait", "Al Arabiya", "Abu Dhabi", "Al Sharqiya", "Dubai TV",
      "Saudi", "Jordan", "Oman", "Qatar", "Sharjah"], "Middle East"),
    (["Eurosport", "SPORT1"], "Sport"),
]


def _classify_channel(name: str) -> str:
    for prefixes, group in _GROUP_RULES:
        for prefix in prefixes:
            if name.startswith(prefix):
                return group
    return "Other"


def build_proxy_url(channel: Channel, proxy_base: str) -> str:
    """Build the udpxy proxy URL for a channel's multicast address."""
    addr = channel.location
    if "://" in addr:
        addr = addr.split("://", maxsplit=1)[1]
    if addr.startswith("@"):
        addr = addr[1:]
    return f"{proxy_base}/udp/{addr}"


def fetch_playlist(playlist_url: str, cache_path: Path) -> str:
    """Fetch XSPF playlist, using a file cache with 7-day expiry."""
    if cache_path.exists():
        age_seconds = time.time() - cache_path.stat().st_mtime
        if age_seconds < _MAX_CACHE_AGE_SECONDS:
            return cache_path.read_text(encoding="utf-8")
        cache_path.unlink()

    with urllib.request.urlopen(playlist_url, timeout=15) as resp:
        data = resp.read().decode("utf-8")

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(data, encoding="utf-8")
    return data


def parse_xspf(xml_data: str) -> list[Channel]:
    """Parse XSPF playlist XML into a sorted list of Channels."""
    root = ElementTree.fromstring(xml_data)
    ns = f"{{{_XSPF_NS}}}"

    tracklist = root.find(f"{ns}trackList")
    if tracklist is None:
        raise ValueError("No <trackList> element found in XSPF")

    channels: list[Channel] = []
    for i, track in enumerate(tracklist.findall(f"{ns}track")):
        title_el = track.find(f"{ns}title")
        location_el = track.find(f"{ns}location")

        if title_el is None or title_el.text is None:
            continue
        if location_el is None or location_el.text is None:
            continue

        name = title_el.text.strip()
        channels.append(Channel(
            number=i + 1,
            name=name,
            location=location_el.text.strip(),
            group=_classify_channel(name),
        ))

    return _sort_by_group(channels)


# Groups are displayed in this order
_GROUP_ORDER = [
    "Swiss German", "Swiss French", "Swiss Italian", "Swiss General",
    "Swiss Regional", "Swiss Romande",
    "Germany Public", "Germany Commercial", "Austria",
    "France", "Italy", "United Kingdom",
    "News International", "Sport",
    "Turkey", "Spain & Portugal", "Eastern Europe", "Middle East",
    "Other",
]


def _sort_by_group(channels: list[Channel]) -> list[Channel]:
    order_map = {g: i for i, g in enumerate(_GROUP_ORDER)}
    fallback = len(_GROUP_ORDER)

    sorted_channels = sorted(
        channels,
        key=lambda ch: (order_map.get(ch.group, fallback), ch.number),
    )

    # Re-number sequentially after sorting
    return [
        Channel(number=i + 1, name=ch.name, location=ch.location, group=ch.group)
        for i, ch in enumerate(sorted_channels)
    ]
