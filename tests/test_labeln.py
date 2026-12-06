import csv

from ratsradar import config
from ratsradar.labeln import lies, offene, reihenfolge, setze, speichere, werte_eingabe

KOPF = ["oparl_id", "satz", "schicht", "titel", "vorlagentyp", "pdf_pfad", "ohne_volltext", "label_mobilitaet", "label_unterthema"]


def datei(tmp_path, n=4):
    pfad = tmp_path / "s.csv"
    with open(pfad, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(KOPF)
        for i in range(n):
            w.writerow([f"p{i}", "test", "kandidat", f"Titel {i}", "Vorlage", "", 0, "1" if i == 0 else "", "oepnv" if i == 0 else ""])
    return pfad


def test_offene_ueberspringt_gelabelte(tmp_path):
    z = lies(datei(tmp_path))
    assert [x["oparl_id"] for x in offene(z)] == ["p1", "p2", "p3"]


def test_reihenfolge_fest_und_gemischt():
    ids = [f"p{i}" for i in range(50)]
    assert reihenfolge(ids) == reihenfolge(ids) and reihenfolge(ids) != ids and sorted(reihenfolge(ids)) == sorted(ids)


def test_eingabe_nein():
    assert werte_eingabe("0") == ("0", "keines")


def test_eingabe_ja_mit_unterthema():
    assert werte_eingabe("1 3") == ("1", config.UNTERTHEMEN[2])
    assert werte_eingabe("13") == ("1", config.UNTERTHEMEN[2])


def test_eingabe_ungueltig():
    for e in ("", "1", "1 9", "2", "ja", "1 0"):
        assert werte_eingabe(e) is None


def test_pfad_aus_argument_sonst_stichprobe():
    from ratsradar.labeln import PFAD, pfad_aus
    assert pfad_aus([]) == PFAD
    assert pfad_aus(["labels/handprobe.csv"]).name == "handprobe.csv"


def test_speichern_bleibt_lesbar_und_vollstaendig(tmp_path):
    pfad = datei(tmp_path)
    z = lies(pfad)
    setze(z, "p2", "0", "keines")
    speichere(z, pfad)
    neu = lies(pfad)
    assert len(neu) == 4 and list(neu[0]) == KOPF
    assert [(x["label_mobilitaet"], x["label_unterthema"]) for x in neu] == [("1", "oepnv"), ("", ""), ("0", "keines"), ("", "")]
    assert not list(tmp_path.glob("*.tmp"))
