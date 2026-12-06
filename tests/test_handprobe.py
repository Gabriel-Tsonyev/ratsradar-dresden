import csv
import json

import pytest

from ratsradar.db import schreibe_klasse, verbinde
from ratsradar.handprobe import schreibe_in_messung, vergleiche, waehle
from ratsradar.klassifikation import Ergebnis
from ratsradar.stichprobe import SPALTEN


def zeilen():
    aus = []
    for satz, je in (("entwicklung", 15), ("test", 35)):
        for schicht in ("kandidat", "zufall"):
            for i in range(je):
                aus.append({"oparl_id": f"{satz[0]}{schicht[0]}{i:02d}", "satz": satz, "schicht": schicht, "titel": "T",
                            "vorlagentyp": "Vorlage", "pdf_pfad": "", "ohne_volltext": "0",
                            "label_mobilitaet": "1", "label_unterthema": "oepnv"})
    return aus


def test_auswahl_nur_test_satz_zehn_je_schicht():
    a = waehle(zeilen())
    assert len(a) == 20 and all(z["satz"] == "test" for z in a)
    assert sum(z["schicht"] == "kandidat" for z in a) == 10 and sum(z["schicht"] == "zufall" for z in a) == 10


def test_auswahl_fest_und_unabhaengig_von_eingabereihenfolge():
    assert [z["oparl_id"] for z in waehle(zeilen())] == [z["oparl_id"] for z in waehle(list(reversed(zeilen())))]
    assert [z["oparl_id"] for z in waehle(zeilen(), startwert=1)] != [z["oparl_id"] for z in waehle(zeilen())]


def test_auswahl_traegt_keine_labels_weiter():
    assert all(z["label_mobilitaet"] == "" and z["label_unterthema"] == "" for z in waehle(zeilen()))
    assert set(waehle(zeilen())[0]) == set(SPALTEN)


def erg(mob, fehler=None):
    return Ergebnis(mob, "oepnv" if mob else "keines", False, fehler, 1.0, 1, 1, 0.0)


def test_vergleich_als_zaehlwerte():
    con = verbinde(":memory:")
    for vid, e in (("a", erg(True)), ("b", erg(False)), ("c", erg(True)), ("d", erg(None, fehler="exit 1"))):
        schreibe_klasse(con, vid, e, None, "F")
    hand = [{"oparl_id": "a", "label": True}, {"oparl_id": "b", "label": True},
            {"oparl_id": "c", "label": False}, {"oparl_id": "d", "label": False}]
    opus = {"a": True, "b": True, "c": True, "d": False}
    v = vergleiche(con, hand, opus, "F")
    # Modell: a gleich, b ungleich, c ungleich, d Fehler zaehlt als ungleich
    assert v["n"] == 4 and v["hand_gleich_referenz"] == 3 and v["hand_gleich_modell"] == 1
    assert v["abweichungen_referenz"] == ["c"] and v["abweichungen_modell"] == ["b", "c", "d"]


def test_vergleich_ohne_vorhersage_bricht_ab():
    con = verbinde(":memory:")
    with pytest.raises(ValueError, match="Vorhersage"):
        vergleiche(con, [{"oparl_id": "x", "label": True}], {"x": True}, "F")


def test_auswertung_prueft_anzahl_und_kennungen():
    from ratsradar.handprobe import pruefe_handprobe
    gezogen = [{"oparl_id": f"v{i}"} for i in range(20)]
    hand = [{"oparl_id": f"v{i}", "label": True} for i in range(20)]
    pruefe_handprobe(hand, gezogen, {f"v{i}": True for i in range(20)})
    with pytest.raises(ValueError, match="20"):
        pruefe_handprobe(hand[:19], gezogen, {f"v{i}": True for i in range(20)})
    with pytest.raises(ValueError, match="gezogen"):
        pruefe_handprobe(hand[:19] + [{"oparl_id": "fremd", "label": True}], gezogen,
                         {**{f"v{i}": True for i in range(20)}, "fremd": True})
    with pytest.raises(ValueError, match="doppelt"):
        pruefe_handprobe(hand[:19] + [hand[0]], gezogen, {f"v{i}": True for i in range(20)})
    with pytest.raises(ValueError, match="Referenz"):
        pruefe_handprobe(hand, gezogen, {f"v{i}": True for i in range(19)})


def test_main_auswerten_prueft_die_handprobe(monkeypatch):
    from ratsradar import handprobe, labeln, messung
    hand = [{"oparl_id": f"v{i}", "label": True} for i in range(19)]
    monkeypatch.setattr(handprobe, "lies_labels", lambda pfad, satz: hand)
    monkeypatch.setattr(labeln, "lies", lambda pfad: [])
    monkeypatch.setattr(handprobe, "waehle", lambda zeilen: [{"oparl_id": f"v{i}"} for i in range(20)])
    monkeypatch.setattr(handprobe.sys, "argv", ["handprobe", "auswerten"])
    with pytest.raises(ValueError, match="19 Zeilen"):
        handprobe.main()


def test_schreibt_eigenes_feld_und_laesst_rest_unberuehrt(tmp_path):
    pfad = tmp_path / "messung.json"
    pfad.write_text(json.dumps({"fallzahl_test": 70, "modell": {"gesamt": {"tp": 29}}}), encoding="utf-8")
    schreibe_in_messung(pfad, {"n": 20, "hand_gleich_referenz": 19})
    m = json.loads(pfad.read_text(encoding="utf-8"))
    assert m["handprobe"] == {"n": 20, "hand_gleich_referenz": 19} and m["fallzahl_test"] == 70
    assert m["modell"] == {"gesamt": {"tp": 29}}
