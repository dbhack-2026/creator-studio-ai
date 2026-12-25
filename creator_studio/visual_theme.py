"""Bounded, persisted visual identity for local editorial clips."""
from .limits import cloud_mode

THEMES = {
    "midnight_teal": {
        "base": (18,26,39), "gradient": (9,13,17), "accent": (94,224,206),
        "secondary": (244,188,112), "muted": (137,157,176), "outline": (37,53,68),
        "white": (244,246,249), "caption_bg": (12,22,33),
    },
    "graphite_amber": {
        "base": (36,29,24), "gradient": (12,10,8), "accent": (255,190,98),
        "secondary": (129,207,222), "muted": (184,168,150), "outline": (72,55,42),
        "white": (248,244,236), "caption_bg": (39,29,21),
    },
}


def validate_theme(value):
    if value is None:
        return None
    if not isinstance(value,str) or value not in THEMES:
        raise ValueError("Unsupported visual theme")
    if cloud_mode():
        raise ValueError("Visual themes are local-only")
    return value


def palette(theme):
    return THEMES[theme] if theme else THEMES["midnight_teal"]


def static_palette(theme, fallback):
    if not theme:
        return fallback
    p=palette(theme)
    return p["base"],p["gradient"],p["accent"],p["outline"]


def gradient_at(p,t):
    return tuple(a+int(b*t) for a,b in zip(p["base"],p["gradient"]))


def ass_bgr(rgb):
    return "".join(f"{x:02X}" for x in reversed(rgb))
