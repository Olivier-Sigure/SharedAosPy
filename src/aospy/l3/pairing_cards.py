"""Cartes d'appariement à imprimer : 6 cartes par équipe, une A4 par équipe (`aospy l3 cartes`).

Une carte par joueur (`matchups.PLAYERS`) : faction en titre, monogramme, grande alliance (couleur du
cadre, lue en base via `repository.list_armies`), joueur et équipe. Format 66 × 120 mm (proche tarot),
3 × 2 par page, traits de coupe en coin. Par défaut nos deux équipes ; `--all` : les 9 équipes de la L3.

Nécessite l'extra `[roster]` (reportlab).

Usage : aospy l3 cartes [--team ÉQUIPE …] [--all] [--out FICHIER.pdf] [--db data/aospy.duckdb]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from . import matchups as mx
from .export_lists import OUR_FOLDERS

DEFAULT_OUT = mx.FOLDER / "Cartes d'appariement.pdf"
DEFAULT_DB = Path("data/aospy.duckdb")

#: (cadre, fond clair, libellé) par grande alliance.
ALLIANCE_STYLE = {
    "Order": ("#1f4e8c", "#eef2f8", "ORDRE"),
    "Chaos": ("#8c1f1f", "#f8eeee", "CHAOS"),
    "Death": ("#4b2d6b", "#f2eef6", "MORT"),
    "Destruction": ("#3f6b25", "#f0f5ec", "DESTRUCTION"),
}
PARCHMENT = "#f6efdf"
INK = "#2b2118"
CARD_W_MM, CARD_H_MM, COLS, ROWS = 66, 120, 3, 2
BACK_BLEED_MM = 4  # débord du fond des dos au-delà de la grille (tolérance de décalage recto verso)


BACK_FRAME, BACK_GOLD = "#23232f", "#b8973e"


# -- Emblèmes : symboles thématiques maison (pas de logo GW), en coordonnées unitaires [-1, 1].
# Primitives : ("poly", pts) rempli ; ("line", pts, épaisseur) ; ("disc", x, y, r) ; ("hole", x, y, r)
# = disque couleur de fond ; ("hpoly", pts) = polygone couleur de fond.
def _lens(w: float, h: float, rot: float = 0.0, n: int = 24) -> list[tuple[float, float]]:
    import math

    pts = [(w * math.sin(t), h * math.cos(t)) for t in (math.pi * i / n for i in range(n + 1))]
    pts += [(-x, y) for x, y in reversed(pts[1:-1])]
    c, s = math.cos(rot), math.sin(rot)
    return [(x * c - y * s, x * s + y * c) for x, y in pts]


def _ring(n: int, r: float, phase: float = 0.0) -> list[tuple[float, float]]:
    import math

    return [(r * math.cos(phase + 2 * math.pi * i / n), r * math.sin(phase + 2 * math.pi * i / n)) for i in range(n)]


def _rays(n: int, r0: float, r1: float, half: float) -> list:
    import math

    out = []
    for i in range(n):
        a = 2 * math.pi * i / n
        out.append(
            (
                "poly",
                [
                    (r0 * math.cos(a - half), r0 * math.sin(a - half)),
                    (r1 * math.cos(a), r1 * math.sin(a)),
                    (r0 * math.cos(a + half), r0 * math.sin(a + half)),
                ],
            )
        )
    return out


def _axe(rot: float) -> list:
    import math

    c, s = math.cos(rot), math.sin(rot)

    def t(pts):
        return [(x * c - y * s, x * s + y * c) for x, y in pts]

    return [
        ("line", t([(0, -0.85), (0, 0.8)]), 0.11),
        ("poly", t([(0.04, 0.75), (0.5, 0.9), (0.62, 0.55), (0.5, 0.2), (0.04, 0.35)])),
    ]


def _teeth(y: float, n: int, h: float, down: bool, w: float = 1.3) -> list:
    step = w / n
    return [
        (
            "poly",
            [
                (-w / 2 + i * step, y),
                (-w / 2 + (i + 0.5) * step, y - h if down else y + h),
                (-w / 2 + (i + 1) * step, y),
            ],
        )
        for i in range(n)
    ]


EMBLEMS: dict[str, list] = {
    "Stormcast Eternals": [
        ("poly", [(0.2, 0.9), (-0.45, -0.05), (-0.02, -0.05), (-0.22, -0.9), (0.48, 0.12), (0.05, 0.12), (0.4, 0.9)])
    ],
    "Slaves to Darkness": [("disc", 0, 0, 0.2)]
    + [("line", [(0, 0), p], 0.09) for p in _ring(8, 0.68)]
    + _rays(8, 0.55, 0.9, 0.17),
    "Skaven": [
        ("line", [(0, 0.8), (-0.72, -0.6), (0.72, -0.6), (0, 0.8)], 0.13),
        ("line", [(-0.42, -0.02), (0.42, -0.02)], 0.1),
        ("line", [(0, -0.6), (0, 0.35)], 0.1),
    ],
    "Sylvaneth": [
        ("poly", _lens(0.42, 0.85, -0.5)),
        ("line", [(-0.55, -0.9), (-0.36, -0.6)], 0.08),  # pétiole
        ("hline", [(-0.36, -0.6), (0.36, 0.6)], 0.05),  # nervure centrale
        ("hline", [(-0.12, -0.2), (-0.32, 0.05)], 0.04),
        ("hline", [(-0.12, -0.2), (0.15, -0.38)], 0.04),
        ("hline", [(0.1, 0.17), (-0.1, 0.42)], 0.04),
        ("hline", [(0.1, 0.17), (0.37, 0.0)], 0.04),
    ],
    "Disciples of Tzeentch": [("poly", _lens(0.48, 0.9, 1.5708)), ("hole", 0, 0, 0.32), ("disc", 0, 0, 0.18)],
    "Ossiarch Bonereapers": [
        ("line", [(-0.55, -0.55), (0.55, 0.55)], 0.16),
        ("line", [(-0.55, 0.55), (0.55, -0.55)], 0.16),
    ]
    + [
        ("disc", x * 0.6 + dx, y * 0.6 + dy, 0.13)
        for x, y in ((1, 1), (1, -1), (-1, 1), (-1, -1))
        for dx, dy in ((0.09 * -x, 0.09 * y), (0.09 * x, -0.09 * y))
    ],
    "Seraphon": [("disc", 0, 0, 0.36)] + _rays(12, 0.42, 0.9, 0.13) + [("hole", 0, 0, 0.16)],
    "Soulblight Gravelords": [
        ("disc", 0, -0.28, 0.48),
        ("poly", [(0, 0.88), (-0.43, -0.06), (0.43, -0.06)]),
        ("hole", -0.15, -0.35, 0.12),
    ],
    "Lumineth Realm-lords": [
        ("poly", [(0, 0.9), (0.5, 0.25), (0.35, -0.85), (-0.35, -0.85), (-0.5, 0.25)]),
        ("hline", [(-0.5, 0.25), (0, 0.05), (0.5, 0.25)], 0.05),
        ("hline", [(0, 0.05), (0, -0.85)], 0.05),
        ("hline", [(0, 0.9), (-0.2, 0.13)], 0.04),
        ("hline", [(0, 0.9), (0.2, 0.13)], 0.04),
    ],
    "Flesh-eater Courts": [
        (
            "poly",
            [
                (-0.65, -0.5),
                (0.65, -0.5),
                (0.65, -0.25),
                (0.75, 0.45),
                (0.33, 0.05),
                (0, 0.6),
                (-0.33, 0.05),
                (-0.75, 0.45),
                (-0.65, -0.25),
            ],
        ),
        ("disc", 0.75, 0.5, 0.1),
        ("disc", -0.75, 0.5, 0.1),
        ("disc", 0, 0.68, 0.11),
        ("hole", 0, -0.37, 0.08),
    ],
    "Idoneth Deepkin": [
        ("line", [(x / 10, 0.22 * __import__("math").sin(x / 10 * 4.7) + y) for x in range(-8, 9)], 0.1)
        for y in (0.45, 0, -0.45)
    ],
    "Ironjawz": [  # mâchoire de fer : deux plaques rivetées et leurs crocs
        ("poly", [(-0.7, 0.4), (0.7, 0.4), (0.7, 0.62), (-0.7, 0.62)]),
        ("poly", [(-0.7, -0.4), (0.7, -0.4), (0.7, -0.62), (-0.7, -0.62)]),
    ]
    + _teeth(0.41, 4, 0.36, True, 1.4)
    + _teeth(-0.41, 4, 0.36, False, 1.4)
    + [("hole", x, y, 0.05) for x in (-0.5, 0, 0.5) for y in (0.51, -0.51)],
    "Kruleboyz": [("disc", 0, 0, 0.75), ("hole", 0.32, 0.15, 0.62)],
    "Ogor Mawtribes": [("disc", 0, 0, 0.75), ("hole", 0, 0, 0.6)] + _rays(10, 0.6, 0.25, 0.25),
    "Blades of Khorne": _axe(0.6) + _axe(-0.6),
    "Daughters of Khaine": [
        ("poly", [(0, 0.95), (0.13, 0.3), (0, 0.2), (-0.13, 0.3)]),
        ("line", [(-0.4, 0.22), (0.4, 0.22)], 0.1),
        ("line", [(0, 0.2), (0, -0.6)], 0.12),
        ("disc", 0, -0.7, 0.13),
    ],
    "Sons of Behemat": [
        ("poly", [(-0.85, -0.55), (-0.25, 0.7), (0.3, -0.55)]),
        ("poly", [(-0.15, -0.55), (0.35, 0.4), (0.85, -0.55)]),
    ],
    "Cities of Sigmar": [
        (
            "poly",
            [
                (-0.45, -0.75),
                (0.45, -0.75),
                (0.45, 0.45),
                (0.6, 0.45),
                (0.6, 0.8),
                (0.35, 0.8),
                (0.35, 0.62),
                (0.12, 0.62),
                (0.12, 0.8),
                (-0.12, 0.8),
                (-0.12, 0.62),
                (-0.35, 0.62),
                (-0.35, 0.8),
                (-0.6, 0.8),
                (-0.6, 0.45),
                (-0.45, 0.45),
            ],
        ),
        ("hpoly", [(-0.15, -0.75), (0.15, -0.75), (0.15, -0.35), (0, -0.22), (-0.15, -0.35)]),
        ("hole", 0, 0.15, 0.1),
    ],
    "Nighthaunt": [
        ("line", [(-0.55, 0.8), (0.55, 0.8)], 0.1),
        ("line", [(-0.55, -0.8), (0.55, -0.8)], 0.1),
        ("poly", [(-0.45, 0.72), (0.45, 0.72), (0.06, 0), (0.45, -0.72), (-0.45, -0.72), (-0.06, 0)]),
        ("hpoly", [(-0.25, 0.55), (0.25, 0.55), (0, 0.2)]),
    ],
    "Hedonites of Slaanesh": [("disc", x, y, 0.3) for x, y in _ring(6, 0.42, 0.52)]
    + [("hole", 0, 0, 0.22), ("disc", 0, 0, 0.11)],
    "Kharadron Overlords": [("disc", 0, 0, 0.58)] + _rays(10, 0.55, 0.85, 0.12) + [("hole", 0, 0, 0.27)],
    "Maggotkin of Nurgle": [d for x, y in _ring(3, 0.4, 1.5708) for d in (("disc", x, y, 0.36), ("hole", x, y, 0.15))],
}
BACK_ROSE = "__dos__"
EMBLEMS[BACK_ROSE] = _rays(8, 0.3, 1.0, 0.12) + _rays(8, 0.25, 0.72, 0.2)


def draw_emblem(c, faction: str, cx: float, cy: float, s: float, fg, bg) -> bool:
    """Dessine l'emblème de `faction` (rayon `s`) ; False si la faction n'en a pas."""
    shapes = EMBLEMS.get(faction)
    if not shapes:
        return False
    c.saveState()
    c.setLineCap(1)
    c.setLineJoin(1)
    for sh in shapes:
        kind = sh[0]
        if kind in ("poly", "hpoly"):
            c.setFillColor(fg if kind == "poly" else bg)
            p = c.beginPath()
            (x0, y0), *rest = sh[1]
            p.moveTo(cx + x0 * s, cy + y0 * s)
            for x, y in rest:
                p.lineTo(cx + x * s, cy + y * s)
            p.close()
            c.drawPath(p, stroke=0, fill=1)
        elif kind in ("line", "hline"):
            c.setStrokeColor(fg if kind == "line" else bg)
            c.setLineWidth(sh[2] * s)
            p = c.beginPath()
            (x0, y0), *rest = sh[1]
            p.moveTo(cx + x0 * s, cy + y0 * s)
            for x, y in rest:
                p.lineTo(cx + x * s, cy + y * s)
            c.drawPath(p, stroke=1, fill=0)
        else:
            c.setFillColor(fg if kind == "disc" else bg)
            c.circle(cx + sh[1] * s, cy + sh[2] * s, sh[3] * s, stroke=0, fill=1)
    c.restoreState()
    return True


def monogram(faction: str) -> str:
    """Initiales des mots significatifs (« Flesh-eater Courts » → FEC, « Skaven » → SK)."""
    words = [w for w in faction.replace("-", " ").split() if w.lower() not in {"of", "the"}]
    return "".join(w[0] for w in words).upper() if len(words) > 1 else faction[:2].upper()


def teams_players(teams: list[str]) -> dict[str, list[tuple[str, str]]]:
    """(joueur, faction) par équipe demandée, dans l'ordre de `matchups.PLAYERS`."""
    out: dict[str, list[tuple[str, str]]] = {t: [] for t in teams}
    for player, (team, faction) in mx.PLAYERS.items():
        if team in out:
            out[team].append((player, faction))
    for team, players in out.items():
        if not players:
            raise SystemExit(f"Équipe inconnue : {team!r} (équipes : {sorted({t for t, _ in mx.PLAYERS.values()})})")
    return out


def alliances(db: Path) -> dict[str, str]:
    import duckdb

    from aospy.persistence.repository import list_armies

    con = duckdb.connect(str(db), read_only=True)
    try:
        return {a.name: a.grand_alliance for a in list_armies(con)}
    finally:
        con.close()


def _fit(c, text: str, font: str, size: float, max_w: float) -> float:
    from reportlab.pdfbase.pdfmetrics import stringWidth

    while size > 6 and stringWidth(text, font, size) > max_w:
        size -= 0.5
    return size


def _wrap_title(c, text: str, font: str, size: float, max_w: float) -> tuple[list[str], float]:
    """Une ligne si elle tient à ≥ 13 pt, sinon deux lignes coupées au mieux."""
    from reportlab.pdfbase.pdfmetrics import stringWidth

    if stringWidth(text, font, 13) <= max_w or " " not in text:
        return [text], _fit(c, text, font, size, max_w)
    words = text.split()
    best = min(
        ([" ".join(words[:i]), " ".join(words[i:])] for i in range(1, len(words))),
        key=lambda ls: max(stringWidth(s, font, size) for s in ls),
    )
    return best, min(_fit(c, s, font, size, max_w) for s in best)


def draw_card(c, x: float, y: float, w: float, h: float, player: str, faction: str, team: str, alliance: str) -> None:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.units import mm

    from aospy.tournament_kit.render.theme import CARD_TITLE_FONT

    frame, tint, label = ALLIANCE_STYLE.get(alliance, ("#555555", "#f0f0f0", alliance.upper()))
    frame_c, tint_c, ink = HexColor(frame), HexColor(tint), HexColor(INK)
    pad = 3 * mm
    # cadre
    c.setFillColor(frame_c)
    c.roundRect(x, y, w, h, 3 * mm, stroke=0, fill=1)
    c.setFillColor(HexColor(PARCHMENT))
    c.roundRect(x + pad, y + pad, w - 2 * pad, h - 2 * pad, 2 * mm, stroke=0, fill=1)
    inner_w = w - 4 * pad
    cx = x + w / 2
    # bandeau équipe
    band_h = 9 * mm
    by = y + h - pad - band_h
    c.setFillColor(frame_c)
    c.rect(x + pad, by, w - 2 * pad, band_h, stroke=0, fill=1)
    c.setFillColor(HexColor("#ffffff"))
    s = _fit(c, team, CARD_TITLE_FONT, 10, inner_w)
    c.setFont(CARD_TITLE_FONT, s)
    c.drawCentredString(cx, by + (band_h - s * 0.7) / 2, team)
    # titre faction
    lines, s = _wrap_title(c, faction, CARD_TITLE_FONT, 18, inner_w)
    c.setFillColor(ink)
    c.setFont(CARD_TITLE_FONT, s)
    ty = by - 6 * mm - s * 0.3
    for i, line in enumerate(lines):
        c.drawCentredString(cx, ty - i * s * 1.15, line)
    # illustration (caricature SVG de la faction), sinon médaillon + emblème
    top = ty - (len(lines) - 1) * s * 1.15 - 4 * mm
    bottom = y + pad + 18.5 * mm
    img = illustration(faction)
    if img is not None:
        pw, ph_ = w - 2 * pad - 3 * mm, top - bottom
        c.setFillColor(tint_c)
        c.setStrokeColor(frame_c)
        c.setLineWidth(1.2)
        c.roundRect(x + pad + 1.5 * mm, bottom, pw, ph_, 2 * mm, stroke=1, fill=1)
        iw, ih = img.getSize()
        k = min((pw - 2 * mm) / iw, (ph_ - 2 * mm) / ih)
        c.drawImage(img, cx - iw * k / 2, bottom + (ph_ - ih * k) / 2, iw * k, ih * k, mask="auto")
        c.setFillColor(frame_c)
        c.setFont("Helvetica-Bold", 7.5)
        c.drawCentredString(cx, bottom - 3.5 * mm, f"{monogram(faction)}  ·  {label}")
    else:
        _medallion(c, faction, cx, y + h * 0.47, frame_c, tint_c, label)
    # joueur
    c.setFillColor(ink)
    s = _fit(c, player, CARD_TITLE_FONT, 20, inner_w)
    c.setFont(CARD_TITLE_FONT, s)
    c.drawCentredString(cx, y + pad + 6.5 * mm, player)
    c.setStrokeColor(frame_c)
    c.setLineWidth(0.8)
    c.line(x + 2 * pad, y + pad + 4.5 * mm, x + w - 2 * pad, y + pad + 4.5 * mm)


ASSETS = Path(__file__).parent / "assets" / "factions"


def faction_slug(faction: str) -> str:
    return faction.lower().replace("-", "_").replace(" ", "_")


_IMG_CACHE: dict[str, object] = {}


def illustration(faction: str):
    """Caricature `assets/factions/<slug>.svg` rastérisée (ImageReader), ou None si absente / pas de moteur SVG.

    Moteur : pymupdf s'il est installé, sinon `rsvg-convert` (librsvg) s'il est dans le PATH.
    """
    if faction in _IMG_CACHE:
        return _IMG_CACHE[faction]
    import io
    import shutil
    import subprocess

    from reportlab.lib.utils import ImageReader

    svg = ASSETS / f"{faction_slug(faction)}.svg"
    png = None
    if svg.exists():
        try:
            import pymupdf

            png = pymupdf.open(str(svg)).load_page(0).get_pixmap(dpi=300, alpha=True).tobytes("png")
        except ImportError:
            if shutil.which("rsvg-convert"):
                png = subprocess.run(["rsvg-convert", "-w", "900", str(svg)], capture_output=True, check=True).stdout
    _IMG_CACHE[faction] = ImageReader(io.BytesIO(png)) if png else None
    return _IMG_CACHE[faction]


def _medallion(c, faction: str, cx: float, my: float, frame_c, tint_c, label: str) -> None:
    from reportlab.lib.units import mm

    from aospy.tournament_kit.render.theme import CARD_TITLE_FONT

    r = 19 * mm
    c.setFillColor(tint_c)
    c.setStrokeColor(frame_c)
    c.setLineWidth(2.2)
    c.circle(cx, my, r, stroke=1, fill=1)
    c.setLineWidth(0.6)
    c.circle(cx, my, r - 2 * mm, stroke=1, fill=0)
    mono = monogram(faction)
    c.setFillColor(frame_c)
    if not draw_emblem(c, faction, cx, my, r - 5.5 * mm, frame_c, tint_c):
        s = _fit(c, mono, CARD_TITLE_FONT, 34, 2 * r - 8 * mm)
        c.setFont(CARD_TITLE_FONT, s)
        c.drawCentredString(cx, my - s * 0.35, mono)
        mono = ""
    # grande alliance (+ sigle de la faction sous l'emblème)
    c.setFillColor(frame_c)
    c.setFont("Helvetica-Bold", 7.5)
    c.drawCentredString(cx, my - r - 5 * mm, f"{mono}  ·  {label}" if mono else label)


def team_initials(team: str) -> str:
    words = [
        w
        for w in team.replace("'", " ").split()
        if len(w) > 2 and w.lower() not in {"des", "les", "la", "le", "du", "de", "et"}
    ]
    return "".join(w[0] for w in words).upper()[:3] or team[:2].upper()


def draw_back(c, x: float, y: float, w: float, h: float, team: str) -> None:
    """Dos identique pour toutes les cartes de l'équipe : rien ne trahit la faction face cachée."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.units import mm

    from aospy.tournament_kit.render.theme import CARD_TITLE_FONT

    dark, gold = HexColor(BACK_FRAME), HexColor(BACK_GOLD)
    pad, cx, cy = 3 * mm, x + w / 2, y + h / 2
    c.setFillColor(dark)
    c.roundRect(x, y, w, h, 3 * mm, stroke=0, fill=1)
    c.setStrokeColor(gold)
    c.setLineWidth(0.8)
    c.roundRect(x + pad, y + pad, w - 2 * pad, h - 2 * pad, 2 * mm, stroke=1, fill=0)
    c.setLineWidth(0.4)
    c.roundRect(
        x + pad + 1.2 * mm,
        y + pad + 1.2 * mm,
        w - 2 * pad - 2.4 * mm,
        h - 2 * pad - 2.4 * mm,
        1.5 * mm,
        stroke=1,
        fill=0,
    )
    # rose des vents dorée + sigle d'équipe
    r = 22 * mm
    draw_emblem(c, BACK_ROSE, cx, cy + 6 * mm, r, gold, dark)
    c.setFillColor(dark)
    c.setStrokeColor(gold)
    c.setLineWidth(1.2)
    c.circle(cx, cy + 6 * mm, 11 * mm, stroke=1, fill=1)
    ini = team_initials(team)
    c.setFillColor(gold)
    s = _fit(c, ini, CARD_TITLE_FONT, 22, 18 * mm)
    c.setFont(CARD_TITLE_FONT, s)
    c.drawCentredString(cx, cy + 6 * mm - s * 0.35, ini)
    lines, s = _wrap_title(c, team, CARD_TITLE_FONT, 14, w - 6 * pad)
    c.setFont(CARD_TITLE_FONT, s)
    for i, line in enumerate(lines):
        c.drawCentredString(cx, y + 30 * mm - i * s * 1.15, line)
    c.setFont("Helvetica", 7)
    c.drawCentredString(cx, y + h - pad - 9 * mm, "LIGUE L3 CENTRE · AOSFF 2026-27")
    c.drawCentredString(cx, y + pad + 7 * mm, "Carte d'appariement")


def _cut_marks(c, x: float, y: float, w: float, h: float, gap: float) -> None:
    c.setStrokeColorRGB(0.6, 0.6, 0.6)
    c.setLineWidth(0.3)
    m = gap * 0.8
    for px in (x, x + w):
        for py in (y, y + h):
            dx = -1 if px == x else 1
            dy = -1 if py == y else 1
            c.line(px + dx * 0.5, py, px + dx * m, py)
            c.line(px, py + dy * 0.5, px, py + dy * m)


def build(out: Path, teams: list[str], db: Path = DEFAULT_DB, duplex: bool = True) -> dict[str, int]:
    """Écrit le PDF (par équipe : page des faces, puis page des dos si `duplex`) ; cartes par équipe."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    ga = alliances(db)
    data = teams_players(teams)
    out.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(out), pagesize=A4)
    c.setTitle("Cartes d'appariement L3")
    pw, ph = A4
    w, h = CARD_W_MM * mm, CARD_H_MM * mm
    gx = (pw - COLS * w) / (COLS + 1)
    gy = (ph - ROWS * h) / (ROWS + 1)
    for team, players in data.items():
        c.bookmarkPage(team)
        c.addOutlineEntry(team, team)
        slots = [
            (gx + (i % COLS) * (w + gx), ph - (i // COLS + 1) * (h + gy)) for i in range(len(players[: COLS * ROWS]))
        ]
        for (x, y), (player, faction) in zip(slots, players):
            _cut_marks(c, x, y, w, h, min(gx, gy))
            draw_card(c, x, y, w, h, player, faction, team, ga.get(faction, "?"))
        c.showPage()
        if duplex:  # dos identiques, grille symétrique : aligné en retournement bord long comme bord court
            # fond perdu : le recto verso d'une imprimante décale de 1-3 mm, le fond sombre couvre
            # gouttières et bords pour qu'une coupe aux traits du recto tombe toujours dans le dos
            bleed = BACK_BLEED_MM * mm
            x_min, y_min = min(x for x, _ in slots), min(y for _, y in slots)
            x_max, y_max = max(x for x, _ in slots) + w, max(y for _, y in slots) + h
            c.setFillColor(HexColor(BACK_FRAME))
            c.rect(x_min - bleed, y_min - bleed, x_max - x_min + 2 * bleed, y_max - y_min + 2 * bleed, stroke=0, fill=1)
            for x, y in slots:
                draw_back(c, x, y, w, h, team)
            c.showPage()
    c.save()
    return {t: len(p) for t, p in data.items()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aospy l3 cartes", description=__doc__.split("\n\n")[0])
    ap.add_argument("--team", action="append", help="équipe (répétable ; défaut : nos deux équipes)")
    ap.add_argument("--all", action="store_true", help="les 9 équipes de la L3")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="PDF de sortie (défaut : %(default)s)")
    ap.add_argument("--recto", action="store_true", help="faces seules, sans page de dos")
    ap.add_argument("--db", type=Path, default=DEFAULT_DB, help="base DuckDB (grandes alliances)")
    args = ap.parse_args(argv)
    try:
        import reportlab  # noqa: F401
    except ImportError:
        print('Cette commande nécessite l\'extra [roster] : pip install -e ".[roster]"')
        return 1
    if args.all:
        teams = sorted({t for t, _ in mx.PLAYERS.values()})
    else:
        teams = args.team or list(OUR_FOLDERS)
    for team, n in build(args.out, teams, args.db, duplex=not args.recto).items():
        print(f"{team} : {n} cartes")
    print(f"→ {args.out}")
    return 0
