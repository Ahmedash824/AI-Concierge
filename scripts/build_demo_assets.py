"""Generate the illustrated SVG placeholders used by the demo tenants (no external images needed)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "tenants"

LINE = 'fill="none" stroke="#FFF8EC" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"'


def card(name: str, c1: str, c2: str, motif: str, w: int = 800, h: int = 560) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>
<radialGradient id="glow" cx="0.75" cy="0.2" r="0.6"><stop offset="0" stop-color="#FFFFFF" stop-opacity="0.35"/><stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></radialGradient></defs>
<rect width="{w}" height="{h}" fill="url(#g)"/><rect width="{w}" height="{h}" fill="url(#glow)"/>
<path d="M0 {h - 70} C {w * 0.25} {h - 110}, {w * 0.5} {h - 30}, {w} {h - 80} L {w} {h} L 0 {h} Z" fill="#000" opacity=".12"/>
<g transform="translate({w / 2 - 120} {h / 2 - 135})" opacity=".92">{motif}</g>
<title>{name}</title></svg>"""


MOTIFS = {
    "room": f'<path {LINE} d="M10 200 V90 M10 150 H230 V200 M230 150 V120 a30 30 0 0 0 -30 -30 H90 V150 M30 120 a20 20 0 1 0 40 0 a20 20 0 1 0 -40 0"/>',
    "honeymoon": f'<circle {LINE} cx="90" cy="135" r="60"/><circle {LINE} cx="150" cy="135" r="60"/><path {LINE} d="M120 40 l10 -20 l10 20"/>',
    "family": f'<circle {LINE} cx="60" cy="80" r="26"/><circle {LINE} cx="180" cy="80" r="26"/><circle {LINE} cx="100" cy="150" r="18"/><circle {LINE} cx="140" cy="150" r="18"/><path {LINE} d="M20 230 c0-60 80-60 80-60 M220 230 c0-60 -80-60 -80-60 M80 240 c0-30 80-30 80 0"/>',
    "weddings": f'<path {LINE} d="M30 240 V110 a90 90 0 0 1 180 0 V240 M70 240 V120 a50 50 0 0 1 100 0 V240"/><path {LINE} d="M120 30 v-20"/>',
    "dining": f'<circle {LINE} cx="120" cy="130" r="80"/><circle {LINE} cx="120" cy="130" r="45"/><path {LINE} d="M10 50 v60 q0 20 15 20 v110 M25 50 v55 M40 50 v60 q0 20 -15 20 M230 50 q-30 30 -20 90 h20 v100"/>',
    "spa": f'<path {LINE} d="M120 210 c-60 -20 -90 -70 -80 -120 c40 10 70 40 80 90 c10 -50 40 -80 80 -90 c10 50 -20 100 -80 120 z M120 210 c-20 -40 -20 -90 0 -150 c20 60 20 110 0 150"/>',
    "padel": f'<path {LINE} d="M70 40 a70 80 0 1 1 0 1 M110 190 l-60 60"/><circle {LINE} cx="200" cy="70" r="18"/>',
    "pool": f'<path {LINE} d="M10 190 q30 -25 60 0 t60 0 t60 0 t60 0 M10 235 q30 -25 60 0 t60 0 t60 0 t60 0 M70 170 V40 a25 25 0 0 1 50 0 M150 170 V40 a25 25 0 0 1 50 0 M70 90 H150 M70 130 H150"/>',
}

PALETTES = {
    "room": ("#16324F", "#3F6E8C"),
    "honeymoon": ("#7A3B4F", "#C9A45C"),
    "family": ("#2D6A6A", "#86B6A6"),
    "weddings": ("#5B4B7A", "#C9A45C"),
    "dining": ("#7A4A2B", "#C98E4E"),
    "spa": ("#3E5C4E", "#A7C4A0"),
    "padel": ("#1F4E79", "#4FA3C7"),
    "pool": ("#0F5C78", "#5FC1D6"),
}

HERO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 900" width="1200" height="900" preserveAspectRatio="xMidYMid slice">
<defs>
<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0E2235"/><stop offset=".55" stop-color="#28506F"/><stop offset=".8" stop-color="#C98E5A"/><stop offset="1" stop-color="#E9C48A"/></linearGradient>
<linearGradient id="sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2E6F8E"/><stop offset="1" stop-color="#0F3550"/></linearGradient>
<radialGradient id="sun" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#FFE9B8"/><stop offset=".6" stop-color="#F3C677"/><stop offset="1" stop-color="#F3C677" stop-opacity="0"/></radialGradient>
</defs>
<rect width="1200" height="900" fill="url(#sky)"/>
<circle cx="820" cy="560" r="170" fill="url(#sun)"/>
<path d="M0 560 C 200 520, 360 600, 560 560 S 900 520, 1200 565 L1200 900 L0 900 Z" fill="#B78558" opacity=".55"/>
<rect y="610" width="1200" height="290" fill="url(#sea)"/>
<g stroke="#F6D9A6" stroke-width="3" opacity=".55" stroke-linecap="round">
<path d="M620 640 h400"/><path d="M680 672 h300"/><path d="M720 704 h220"/><path d="M760 736 h140"/>
</g>
<g fill="#0B1B2A" opacity=".9">
<g transform="translate(230 0)"><path d="M150 900 C 160 760, 175 650, 200 560 l10 2 C 190 660, 182 770, 178 900 Z"/>
<path d="M205 560 c-60 -20 -120 0 -160 40 c60 -25 110 -25 160 -40z M205 560 c-20 -60 -70 -90 -130 -95 c55 25 95 55 130 95z M205 560 c30 -60 90 -80 150 -75 c-60 15 -110 40 -150 75z M205 560 c60 -15 120 10 150 55 c-50 -30 -100 -40 -150 -55z M205 560 c10 -50 0 -100 -30 -140 c45 35 55 90 30 140z"/></g>
<path d="M0 900 L0 820 C 120 800, 260 830, 420 900 Z"/>
</g>
</svg>"""


def main() -> None:
    out = ROOT / "hotel-demo" / "assets"
    out.mkdir(parents=True, exist_ok=True)
    (out / "hero.svg").write_text(HERO, encoding="utf-8")
    for name, (c1, c2) in PALETTES.items():
        (out / f"{name}.svg").write_text(card(name, c1, c2, MOTIFS[name]), encoding="utf-8")
    print("assets written to", out)


if __name__ == "__main__":
    main()
