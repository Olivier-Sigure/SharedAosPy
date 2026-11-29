import pytest

from aospy.l3 import carnage as cg
from aospy.l3 import pairing
from aospy.l3.pairing_scores import PairingInput

US = ["u1", "u2", "u3", "u4", "u5", "u6"]
THEM = ["t1", "t2", "t3", "t4", "t5", "t6"]
MAPS = ["A", "B", "C"]


def test_intensity():
    assert cg.intensity(0.5, 0.9, 0.0, 6) == 0  # une des deux listes ne tue pas vite
    assert cg.intensity(cg.PLEIN, 0.9, 0.0, 6) == pytest.approx(1)
    assert cg.intensity(cg.PLEIN, 0.9, 3.0, 6) == pytest.approx(0.5)  # le combat désigne déjà un favori
    assert cg.intensity(0.9, 0.9, 6.0, 6) == 0


def _input(spread):
    score = {(u, t, m): 0.0 for u in US for t in THEM for m in MAPS}
    return PairingInput("Melusior", "X", 1, tuple(US), tuple(THEM), tuple(MAPS), score, spread=spread)


def _args(*extra):
    return pairing._parser().parse_args(["--team", "Melusior", "--ronde", "1", "--mode", "prudent", *extra])


def test_carnage_mode_shifts_value(monkeypatch):
    # u1 s'entretue avec toute liste adverse : sa partie compte ±λσ quel que soit l'appariement.
    inp = _input({(u, t): (8.0 if u == "u1" else 0.0) for u in US for t in THEM})
    monkeypatch.setattr(pairing, "build_input", lambda *a, **k: inp)
    seek = pairing.render(_args("--carnage", "chercher"))
    assert "**Valeur de la ronde** (somme des 6 parties) : +4.0" in seek
    assert "| u1 | t1 | 8.0 |" in seek and "sans préférence carnage : +0.0" in seek
    avoid = pairing.render(_args("--carnage", "eviter", "--risque", "1"))
    assert "**Valeur de la ronde** (somme des 6 parties) : −8.0" in avoid
    assert "Paires carnage" not in pairing.render(_args())
