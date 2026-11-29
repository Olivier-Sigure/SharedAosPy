"""Arbre de déverrouillage d'une sous-section de choix (Dîme de Sang des
Blades of Khorne) : schéma placé sous le titre de la sous-section, avant ses
cartes, comme la page du battletome (paliers de gauche à droite, une flèche
par prérequis — plusieurs flèches entrantes = l'une ou l'autre suffit).

Les liens sont relus dans les textes des aptitudes (« Prérequis : A ou B »
des textes simplifiés, « …if you have unlocked ‘A’ or ‘B’ » de Wahapedia) :
aucune donnée propre à une faction ici. Une aptitude sans prérequis et de
coût non nul dépend des aptitudes de coût 0 (déjà déverrouillées) : c'est la
lecture du battletome, où « Soif de Meurtre » est la racine de l'arbre."""

from __future__ import annotations

import re

from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Flowable

from ..sources.wahapedia_lookup import AbilityEntry
from .text import tr
from .theme import _BADGE_BLOOD, _STEEL

_TAG_RE = re.compile(r"<[^>]+>")
_FR_PREREQ_RE = re.compile(r"Prérequis\s*:\s*(.+?)(?:\.\s|\.$|$)", re.IGNORECASE)
_EN_PREREQ_RE = re.compile(r"if you have unlocked (.+?)\.(?:\s|$)", re.IGNORECASE)
_SPLIT_RE = re.compile(r"\s+(?:ou|or)\s+", re.IGNORECASE)

_LEGEND = "Arbre de déverrouillage : flèche = prérequis ; plusieurs flèches entrantes = l'une ou l'autre suffit."

_NODE_H = 6.2 * mm
_NODE_VGAP = 2.2 * mm
_COL_GAP = 9 * mm
_PAD = 2 * mm
_LEGEND_H = 4 * mm
_FONT = "Helvetica-Bold"
_FONT_SIZE = 7.5
_MIN_FONT_SIZE = 5.5
_NODE_FILL = colors.HexColor("#f9e3e3")
_BLOOD = colors.HexColor(_BADGE_BLOOD)


def _plain(text: str) -> str:
    return " ".join(_TAG_RE.sub(" ", text).split())


def _key(name: str) -> str:
    return _plain(name).strip(" ‘’'\"«»").casefold()


def _prerequisites(ab: AbilityEntry) -> list[str]:
    text = _plain(ab.description)
    m = _FR_PREREQ_RE.search(text) or _EN_PREREQ_RE.search(text)
    if not m:
        return []
    return [_key(part) for part in _SPLIT_RE.split(m.group(1)) if part.strip()]


def _cost(ab: AbilityEntry) -> int | None:
    try:
        return int(ab.points)
    except (TypeError, ValueError):
        return None


class UnlockTree(Flowable):
    """Paliers (colonnes) de gauche à droite ; chaque nœud : coût dans une
    goutte pleine + nom, flèches courbes du prérequis vers l'aptitude."""

    def __init__(self, columns: list[list[AbilityEntry]], edges: list[tuple[str, str]], width: float):
        super().__init__()
        self.columns = columns
        self.edges = edges
        self.width = width
        rows = max(len(c) for c in columns)
        self.height = 2 * _PAD + rows * _NODE_H + (rows - 1) * _NODE_VGAP + _LEGEND_H

    def wrap(self, avail_width, avail_height):
        return self.width, self.height

    def _layout(self) -> dict[str, tuple[float, float, float]]:
        """`_key(nom)` → (x, y bas, largeur) de chaque nœud."""
        n = len(self.columns)
        node_w = (self.width - 2 * _PAD - (n - 1) * _COL_GAP) / n
        tree_h = self.height - _LEGEND_H - 2 * _PAD
        pos = {}
        for i, col in enumerate(self.columns):
            x = _PAD + i * (node_w + _COL_GAP)
            col_h = len(col) * _NODE_H + (len(col) - 1) * _NODE_VGAP
            top = _LEGEND_H + _PAD + (tree_h + col_h) / 2
            for j, ab in enumerate(col):
                pos[_key(ab.name)] = (x, top - (j + 1) * _NODE_H - j * _NODE_VGAP, node_w)
        return pos

    def draw(self):
        c = self.canv
        pos = self._layout()
        # flèches d'abord, les nœuds par-dessus
        c.setStrokeColor(_BLOOD)
        c.setFillColor(_BLOOD)
        c.setLineWidth(0.9)
        for parent, child in self.edges:
            px, py, pw = pos[parent]
            cx, cy, _ = pos[child]
            x0, y0 = px + pw, py + _NODE_H / 2
            x1, y1 = cx - 1.2 * mm, cy + _NODE_H / 2
            mid = (x0 + x1) / 2
            c.bezier(x0, y0, mid, y0, mid, y1, x1, y1)
            p = c.beginPath()
            p.moveTo(cx, y1)
            p.lineTo(x1, y1 + 0.9 * mm)
            p.lineTo(x1, y1 - 0.9 * mm)
            p.close()
            c.drawPath(p, stroke=0, fill=1)
        for col in self.columns:
            for ab in col:
                x, y, w = pos[_key(ab.name)]
                c.setFillColor(_NODE_FILL)
                c.setStrokeColor(_BLOOD)
                c.setLineWidth(0.7)
                c.roundRect(x, y, w, _NODE_H, 1.4 * mm, stroke=1, fill=1)
                r = _NODE_H * 0.36
                bx = x + _NODE_H / 2
                c.setFillColor(_BLOOD)
                c.circle(bx, y + _NODE_H / 2, r, stroke=0, fill=1)
                c.setFillColor(colors.white)
                c.setFont(_FONT, 7.5)
                c.drawCentredString(bx, y + _NODE_H / 2 - 2.6, ab.points)
                name = _plain(ab.name)
                avail = w - _NODE_H - 1.5 * mm
                size = _FONT_SIZE
                while size > _MIN_FONT_SIZE and stringWidth(name, _FONT, size) > avail:
                    size -= 0.25
                c.setFillColor(colors.black)
                c.setFont(_FONT, size)
                c.drawString(x + _NODE_H, y + _NODE_H / 2 - size * 0.35, name)
        c.setFillColor(colors.HexColor(_STEEL) if isinstance(_STEEL, str) else _STEEL)
        c.setFont("Helvetica-Oblique", 6.5)
        c.drawString(_PAD, 1.2 * mm, tr(_LEGEND))


def unlock_tree(abilities: list[AbilityEntry], width: float) -> UnlockTree | None:
    """Schéma de l'arbre si au moins une aptitude de `abilities` nomme un
    prérequis présent dans la sous-section, sinon `None`."""
    # seules les aptitudes à coût sont des nœuds (« Des Crânes pour le Trône de
    # Crânes », qui sert à déverrouiller, n'en a pas)
    by_key = {_key(ab.name): ab for ab in abilities if _cost(ab) is not None}
    parents = {k: [p for p in _prerequisites(ab) if p in by_key] for k, ab in by_key.items()}
    if not any(parents.values()):
        return None
    roots = [k for k, ab in by_key.items() if not parents[k] and _cost(ab) == 0]
    for k, ab in by_key.items():
        if not parents[k] and k not in roots:
            parents[k] = list(roots)

    depth: dict[str, int] = {}

    def level(k: str, seen: frozenset = frozenset()) -> int:
        if k not in depth:
            ps = [p for p in parents[k] if p not in seen]
            depth[k] = 1 + max((level(p, seen | {k}) for p in ps), default=-1)
        return depth[k]

    columns: list[list[AbilityEntry]] = []
    for k, ab in by_key.items():
        d = level(k)
        while len(columns) <= d:
            columns.append([])
        columns[d].append(ab)
    edges = [(p, k) for k in by_key for p in parents[k]]
    return UnlockTree([c for c in columns if c], edges, width)
