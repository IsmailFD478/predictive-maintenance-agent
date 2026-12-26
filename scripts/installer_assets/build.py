"""Génère les images de l'installateur (tracés originaux). Prérequis : rsvg-convert, Pillow.

Lancer depuis la racine du dépôt : python scripts/installer_assets/build.py
"""

import subprocess
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
BRAND = HERE.parents[1] / "scania/static"
SCALES = (1, 1.5, 2)

NAVY, INK, BLUE, RED = "#0B1F3A", "#14263D", "#1F4E8C", "#D6001C"
GREEN, AMBER, GREY = "#1B8A5A", "#B7791F", "#8A9BB0"


def disc(color, glyph):
    return (
        f'<circle cx="12" cy="12" r="10.5" fill="{color}"/>'
        f'<g fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" '
        f'stroke-linejoin="round">{glyph}</g>'
    )


def line(color, glyph, width=1.7):
    return (
        f'<g fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" '
        f'stroke-linejoin="round">{glyph}</g>'
    )


TICK = '<path d="M7.4 12.4l3.1 3.1 6.2-6.6"/>'
FOLDER = (
    '<path d="M3 7.5a2 2 0 0 1 2-2h4l2 2.3h8a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'
)
PACKAGE = (
    '<path d="M12 3l8 4.3v9.4L12 21l-8-4.3V7.3z"/><path d="M4 7.3l8 4.4 8-4.4M12 11.7V21"/>'
    '<path d="M8 5.2l8 4.4"/>'
)
SHIELD = '<path d="M12 3l7.5 2.7v5.6c0 4.6-3.1 7.9-7.5 9.7-4.4-1.8-7.5-5.1-7.5-9.7V5.7z"/>'
CHECKED_SHIELD = SHIELD + '<path d="M8.6 12.1l2.4 2.4 4.4-4.7"/>'
SERVERS = (
    '<rect x="3.5" y="4" width="17" height="6.6" rx="1.6"/>'
    '<rect x="3.5" y="13.4" width="17" height="6.6" rx="1.6"/>'
    '<path d="M7 7.3h.01M7 16.7h.01M11 7.3h5.5M11 16.7h5.5"/>'
)
CHART = '<path d="M4 4v16h16"/><path d="M7.5 14.5l3.4-4 3 2.6 5-6.6"/>'
MODEL = (
    '<circle cx="6" cy="6.5" r="2.3"/><circle cx="6" cy="17.5" r="2.3"/>'
    '<circle cx="18" cy="12" r="2.3"/><path d="M8.2 7.5l7.7 3.5M8.2 16.5l7.7-3.5"/>'
)

ICONS = {
    "ok": disc(GREEN, TICK),
    "error": disc(RED, '<path d="M8.6 8.6l6.8 6.8M15.4 8.6l-6.8 6.8"/>'),
    "warning": disc(AMBER, '<path d="M12 7v5.8M12 16.6v.01"/>'),
    "pending": '<circle cx="12" cy="12" r="9.5" fill="#fff" stroke="#C3CEDB" stroke-width="2"/>',
    "running": (
        f'<circle cx="12" cy="12" r="9.5" fill="#fff" stroke="{BLUE}" stroke-width="2"/>'
        f'<circle cx="12" cy="12" r="4.6" fill="{BLUE}"/>'
    ),
    "off": f'<circle cx="12" cy="12" r="9.5" fill="{GREY}"/><path d="M8 12h8" stroke="#fff" '
    'stroke-width="2.2" stroke-linecap="round"/>',
    "folder": line(BLUE, FOLDER),
    "package": line(BLUE, PACKAGE),
    "shield": line(BLUE, CHECKED_SHIELD),
    "servers": line(BLUE, SERVERS),
    "chart": line(BLUE, CHART),
    "model": line(BLUE, MODEL),
}


def rounded(fill, stroke="none", radius=7, size=24):
    inset = 0.5 if stroke != "none" else 0
    side = size - 2 * inset
    return (
        f'<rect x="{inset}" y="{inset}" width="{side}" height="{side}" rx="{radius}" '
        f'fill="{fill}" stroke="{stroke}"/>'
    )


# Images étirées par Tk sans déformer les coins (découpe en neuf zones).
SLICES = {
    "primary": rounded(RED),
    "primary_hover": rounded("#B50018"),
    "primary_off": rounded("#E3E8EF"),
    "navy": rounded(NAVY),
    "navy_hover": rounded("#16355F"),
    "secondary": rounded("#FFFFFF", "#C3CEDB"),
    "secondary_hover": rounded("#EEF3F9", "#9FB1C6"),
    "secondary_off": rounded("#F6F8FB", "#E3E8EF"),
    "card": rounded("#FFFFFF", "#DCE3EC", 9),
    "card_error": rounded("#FDF1F2", "#EDB4BC", 9),
    "card_ok": rounded("#EEF8F3", "#B4DCC9", 9),
    "field": rounded("#FFFFFF", "#C3CEDB", 6),
    "field_focus": rounded("#FFFFFF", BLUE, 6),
    "trough": rounded("#DFE6EF", radius=5, size=12),
    "bar": rounded(BLUE, radius=5, size=12),
    "bar_ok": rounded(GREEN, radius=5, size=12),
    "bar_error": rounded(RED, radius=5, size=12),
}


def render(name, body, box, size, scale):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {box} {box}">{body}</svg>'
    target = HERE / f"{name}@{scale:g}x.png"
    side = str(round(size * scale))
    subprocess.run(
        ["rsvg-convert", "-w", side, "-h", side, "-o", target], input=svg.encode(), check=True
    )


def main():
    for scale in SCALES:
        for name, body in ICONS.items():
            render(name, body, 24, 22, scale)
        for name in ("ok", "error"):
            render(name + "_big", ICONS[name], 24, 56, scale)
        for name, body in SLICES.items():
            box = 12 if name.startswith(("trough", "bar")) else 24
            render(name, body, box, box, scale)
        for name, height in (("brand-shield", 92), ("brand-wordmark", 42)):
            with Image.open(BRAND / f"{name}.png") as image:
                side = round(height * scale)
                size = (round(image.width * side / image.height), side)
                logo = image.convert("RGBA").resize(size, Image.Resampling.LANCZOS)
                logo.save(HERE / f"{name}@{scale:g}x.png", optimize=True)
    with Image.open(BRAND / "brand-shield.png") as shield:
        icon = Image.new("RGBA", (160, 160))
        icon.paste(shield, ((160 - shield.width) // 2, 0))
        icon.save(HERE / "scania.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128)])
        icon.save(HERE / "window.png")


if __name__ == "__main__":
    main()
