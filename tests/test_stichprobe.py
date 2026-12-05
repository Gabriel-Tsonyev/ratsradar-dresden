import csv
from collections import Counter

import pytest

from ratsradar.muster import ist_kandidat
from ratsradar.stichprobe import schreibe_labeldatei, ziehe

VIELE = ([{"oparl_id": f"k{i}", "titel": f"Radweg Abschnitt {i}"} for i in range(400)]
         + [{"oparl_id": f"a{i}", "titel": f"Kita Haushalt {i}"} for i in range(4000)])
NUR_20_KANDIDATEN = VIELE[:20] + VIELE[400:]


def test_groessen_je_schicht_und_satz():
    a = ziehe(VIELE)
    z = Counter((x["schicht"], x["satz"]) for x in a)
    assert z == {("kandidat", "entwicklung"): 15, ("kandidat", "test"): 35, ("zufall", "entwicklung"): 15, ("zufall", "test"): 35}


def test_zufallsschicht_enthaelt_keine_kandidaten():
    assert not any(ist_kandidat(x["titel"]) for x in ziehe(VIELE) if x["schicht"] == "zufall")


def test_gleicher_startwert_gleiche_auswahl():
    assert [x["oparl_id"] for x in ziehe(VIELE)] == [x["oparl_id"] for x in ziehe(VIELE)]


def test_anderer_startwert_andere_auswahl():
    assert [x["oparl_id"] for x in ziehe(VIELE)] != [x["oparl_id"] for x in ziehe(VIELE, startwert=1)]


def test_zu_wenige_kandidaten_ist_fehler():
    with pytest.raises(ValueError, match="Kandidaten"):
        ziehe(NUR_20_KANDIDATEN)


def test_eingabefelder_bleiben_erhalten():
    a = ziehe([{**v, "vorlagentyp": "Vorlage"} for v in VIELE])
    assert all(x["vorlagentyp"] == "Vorlage" for x in a)


def test_labeldatei_spalten_und_leere_labels(tmp_path):
    a = [{**x, "vorlagentyp": "Vorlage", "pdf_pfad": "", "ohne_volltext": 1} for x in ziehe(VIELE)]
    schreibe_labeldatei(a, tmp_path / "s.csv")
    with open(tmp_path / "s.csv", encoding="utf-8", newline="") as f:
        zeilen = list(csv.DictReader(f))
    assert list(zeilen[0]) == ["oparl_id", "satz", "schicht", "titel", "vorlagentyp", "pdf_pfad", "ohne_volltext",
                               "label_mobilitaet", "label_unterthema"]
    assert len(zeilen) == 100 and all(z["label_mobilitaet"] == "" and z["label_unterthema"] == "" for z in zeilen)


def test_labeldatei_ueberschreibt_nie(tmp_path):
    (tmp_path / "s.csv").write_text("schon gelabelt", encoding="utf-8")
    with pytest.raises(FileExistsError):
        schreibe_labeldatei([], tmp_path / "s.csv")
