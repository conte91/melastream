from PySide6.QtGui import QFont


# ---------------------------------------------------------------------------
# Color palette — "Broadcast Control Room"
#
# Deep navy/blue-black foundations with warm amber accents,
# inspired by vintage VU meters and broadcast monitor tally lights.
# ---------------------------------------------------------------------------

# Foundations
BG_VOID = "#040810"
BG_DEEP = "#080e18"
BG_BASE = "#0c1420"
BG_PANEL = "#101c2e"
BG_RAISED = "#162640"
BG_HOVER = "#1c3050"

# Amber accents
ACCENT = "#c8902e"
ACCENT_BRIGHT = "#e8aa40"
ACCENT_DIM = "#785820"

# Text
TEXT_BRIGHT = "#f0ece4"
TEXT_PRIMARY = "#c8c4ba"
TEXT_MUTED = "#687890"
TEXT_DIM = "#3a4a5e"

# Status
LIVE_GREEN = "#38a858"

# Structural
BORDER = "#182840"
DIVIDER = "#1e3048"


# ---------------------------------------------------------------------------
# Font families — ordered by preference, with generic style hint as fallback.
# ---------------------------------------------------------------------------

_DISPLAY_FAMILIES = [
    "IBM Plex Mono",
    "JetBrains Mono",
    "Fira Code",
    "Cascadia Code",
]

_BODY_FAMILIES = [
    "Cantarell",
    "Noto Sans",
    "Segoe UI",
    "Helvetica Neue",
]


def _make_font(
    families: list[str],
    hint: QFont.StyleHint,
    pixel_size: int,
    weight: QFont.Weight,
) -> QFont:
    f = QFont()
    f.setFamilies(families)
    f.setStyleHint(hint)
    f.setPixelSize(pixel_size)
    f.setWeight(weight)
    return f


def font_channel_number() -> QFont:
    return _make_font(_DISPLAY_FAMILIES, QFont.StyleHint.Monospace, 15, QFont.Weight.Bold)


def font_channel_name() -> QFont:
    return _make_font(_BODY_FAMILIES, QFont.StyleHint.SansSerif, 15, QFont.Weight.Normal)


def font_osd_number() -> QFont:
    return _make_font(_DISPLAY_FAMILIES, QFont.StyleHint.Monospace, 42, QFont.Weight.Bold)


def font_osd_name() -> QFont:
    return _make_font(_BODY_FAMILIES, QFont.StyleHint.SansSerif, 22, QFont.Weight.Medium)


def font_header() -> QFont:
    f = _make_font(_DISPLAY_FAMILIES, QFont.StyleHint.Monospace, 11, QFont.Weight.Medium)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3.0)
    return f
