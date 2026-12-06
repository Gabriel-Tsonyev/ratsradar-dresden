import csv
import json

import pytest

from ratsradar import config
from ratsradar.db import schreibe_klasse, verbinde
from ratsradar.klassifikation import Ergebnis
from ratsradar.messung import befund_umfang, guete, messe_test, wilson


def test_guete_zaehlt_richtig():
    g = guete([True, True, True, False, False], [True, True, False, True, False])
    assert (g["tp"], g["fp"], g["fn"], g["tn"]) == (2, 1, 1, 1)
    assert g["precision"] == pytest.approx(2 / 3) and g["recall"] == pytest.approx(2 / 3)


def test_keine_positiven_vorhersagen():
    assert guete([True, False], [False, False])["precision"] is None


def test_wilson_acht_von_zehn():
    lo, hi = wilson(8, 10)
    assert lo == pytest.approx(0.4902, abs=1e-3) and hi == pytest.approx(0.9433, abs=1e-3)


def test_wilson_ohne_faelle():
    assert wilson(0, 0) is None


def m(gesamt, mit, ohne):
    def g(pr):
        return {"precision": pr[0], "recall": pr[1]}
    return {"gesamt": g(gesamt), "mit_volltext": g(mit), "ohne_volltext": g(ohne)}


def test_schwelle_gesamt():
    assert befund_umfang(m(gesamt=(0.90, 0.86), mit=(0.95, 0.90), ohne=(0.80, 0.70))) == "gesamt"


def test_schwelle_nur_mit_volltext():
    assert befund_umfang(m(gesamt=(0.84, 0.90), mit=(0.90, 0.88), ohne=(0.70, 0.60))) == "nur_mit_volltext"


def test_schwelle_verfehlt_und_grenzwert():
    assert befund_umfang(m(gesamt=(0.84, 0.84), mit=(0.84, 0.90), ohne=(0.5, 0.5))) == "keiner"
    assert befund_umfang(m(gesamt=(0.85, 0.85), mit=(0.85, 0.85), ohne=(0.85, 0.85))) == "gesamt"


def test_schwelle_mit_none_ist_verfehlt():
    assert befund_umfang(m(gesamt=(None, 0.9), mit=(None, 0.9), ohne=(None, None))) == "keiner"


def erg(mob, ohne=False, fehler=None):
    return Ergebnis(mob, "radverkehr" if mob else "keines", ohne, fehler, 2.0, 1000, 80, 0.004)


@pytest.fixture
def con():
    c = verbinde(":memory:")
    # Vorhersagen: p1 richtig ja, p2 falsch ja, p3 richtig nein, p4 Fehler bei Label ja, p5 Entwicklung (zaehlt nicht)
    for vid, e in (("p1", erg(True)), ("p2", erg(True, ohne=True)), ("p3", erg(False)), ("p4", erg(None, fehler="exit 1")),
                   ("p5", erg(True))):
        schreibe_klasse(c, vid, e, None, "fassungA")
    return c


@pytest.fixture
def labels(tmp_path):
    pfad = tmp_path / "stichprobe.csv"
    zeilen = [("p1", "test", "kandidat", "Radweg A", 1), ("p2", "test", "zufall", "Kita B", 0),
              ("p3", "test", "zufall", "Haushalt C", 0), ("p4", "test", "kandidat", "Tempo D", 1),
              ("p5", "entwicklung", "kandidat", "Radweg E", 1)]
    with open(pfad, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["oparl_id", "satz", "schicht", "titel", "vorlagentyp", "pdf_pfad", "ohne_volltext",
                    "label_mobilitaet", "label_unterthema"])
        for vid, satz, schicht, titel, lab in zeilen:
            w.writerow([vid, satz, schicht, titel, "Vorlage", "", 1 if vid == "p2" else 0, lab, "radverkehr" if lab else "keines"])
    return pfad


def test_test_satz_wird_nur_einmal_gemessen(tmp_path, con, labels):
    messe_test(con, labels, tmp_path / "messung.json", prompt_fassung="fassungA")
    with pytest.raises(FileExistsError):
        messe_test(con, labels, tmp_path / "messung.json", prompt_fassung="fassungA")


def test_geloeschte_messdatei_erlaubt_keine_zweite_messung(tmp_path, con, labels):
    ziel = tmp_path / "messung.json"
    messe_test(con, labels, ziel, prompt_fassung="fassungA")
    ziel.unlink()
    with pytest.raises(FileExistsError, match="bereits gemessen"):
        messe_test(con, labels, ziel, prompt_fassung="fassungA")
    assert not ziel.exists()


def test_vorhandene_messdatei_traegt_sperre_in_datenbank_nach(tmp_path, con, labels):
    ziel = tmp_path / "messung.json"
    ziel.write_text('{"stand": "2026-12-05"}', encoding="utf-8")
    with pytest.raises(FileExistsError):
        messe_test(con, labels, ziel, prompt_fassung="fassungA")
    ziel.unlink()
    with pytest.raises(FileExistsError, match="2026-12-05"):
        messe_test(con, labels, ziel, prompt_fassung="fassungA")


def test_sperre_nachtragen_ohne_messung(tmp_path, con):
    from ratsradar.messung import sperre_nachtragen
    ziel = tmp_path / "messung.json"
    assert sperre_nachtragen(con, ziel) is False
    ziel.write_text("kaputt", encoding="utf-8")
    assert sperre_nachtragen(con, ziel) is True
    assert con.execute("select stand from messsperre").fetchone() == ("unbekannt",)


def test_gescheiterte_messung_setzt_keine_sperre(tmp_path, con, labels):
    con.execute("delete from klasse where vorlage_id = 'p3'")
    with pytest.raises(ValueError):
        messe_test(con, labels, tmp_path / "messung.json", prompt_fassung="fassungA")
    assert con.execute("select count(*) from messsperre").fetchone() == (0,)
    assert not (tmp_path / "messung.json").exists()


def test_messung_inhalt(tmp_path, con, labels):
    messe_test(con, labels, tmp_path / "messung.json", prompt_fassung="fassungA")
    r = json.loads((tmp_path / "messung.json").read_text(encoding="utf-8"))
    g = r["modell"]["gesamt"]
    # Fehler p4 bei Label ja zaehlt als verpasster Treffer, nie als stilles Nein ohne Spur
    assert (g["tp"], g["fp"], g["fn"], g["tn"]) == (1, 1, 1, 1)
    assert r["fallzahl_test"] == 4 and r["modell_fehler"] == 1
    assert r["modell"]["ohne_volltext"]["n"] == 1 and r["modell"]["mit_volltext"]["n"] == 3
    assert sorted(r["fehlfaelle"]) == ["p2", "p4"]
    assert r["modell_name"] == config.MODELL and r["prompt_fassung"] == "fassungA"
    assert set(r["titel_muster"]) >= {"gesamt", "mit_volltext", "ohne_volltext"}
    assert set(r["je_schicht"]) == {"kandidat", "zufall"}
    assert "befund_umfang" in r and "Radweg" not in json.dumps(r, ensure_ascii=False)


def test_ungelabelte_testzeile_bricht_ab(tmp_path, con, labels):
    text = labels.read_text(encoding="utf-8").replace("Tempo D,Vorlage,,0,1,", "Tempo D,Vorlage,,0,,")
    labels.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="Label"):
        messe_test(con, labels, tmp_path / "messung.json", prompt_fassung="fassungA")


def test_fehlende_vorhersage_bricht_ab(tmp_path, con, labels):
    con.execute("delete from klasse where vorlage_id = 'p3'")
    with pytest.raises(ValueError, match="Vorhersage"):
        messe_test(con, labels, tmp_path / "messung.json", prompt_fassung="fassungA")
