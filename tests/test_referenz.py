import csv

from ratsradar.klassifikation import Ergebnis, befehl
from ratsradar.referenz import REFERENZ_MODELL, erzeuge

KOPF = ["oparl_id", "satz", "schicht", "titel", "vorlagentyp", "pdf_pfad", "ohne_volltext", "label_mobilitaet", "label_unterthema"]


def test_befehl_mit_anderem_modell_und_effort():
    cmd = befehl(modell=REFERENZ_MODELL, effort="high")
    assert cmd[cmd.index("--model") + 1] == REFERENZ_MODELL and cmd[cmd.index("--effort") + 1] == "high"


def test_befehl_standard_ohne_effort():
    assert "--effort" not in befehl()


def quelle(tmp_path):
    pfad = tmp_path / "stichprobe.csv"
    with open(pfad, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(KOPF)
        for i in range(3):
            w.writerow([f"p{i}", "test", "zufall", f"T{i}", "Vorlage", "", 1, "0" if i == 0 else "", ""])
    return pfad


def test_erzeugt_labels_in_eigener_datei_und_laesst_quelle_unberuehrt(tmp_path):
    q = quelle(tmp_path)
    vorher = q.read_bytes()
    aufrufe = []

    def k(titel, typ, text, **kw):
        aufrufe.append(kw)
        return Ergebnis(titel == "T1", "oepnv" if titel == "T1" else "keines", True, None, 1.0, 1, 1, 0.0)
    ziel = tmp_path / "opus.csv"
    erzeuge(q, ziel, klassifiziere=k)
    zeilen = list(csv.DictReader(open(ziel, encoding="utf-8")))
    assert [(z["label_mobilitaet"], z["label_unterthema"]) for z in zeilen] == [("0", "keines"), ("1", "oepnv"), ("0", "keines")]
    assert q.read_bytes() == vorher
    assert all(a["modell"] == REFERENZ_MODELL for a in aufrufe)


def test_wiederaufnahme_ueberspringt_gelabelte(tmp_path):
    q = quelle(tmp_path)
    ziel = tmp_path / "opus.csv"
    n = []

    def k(titel, typ, text, **kw):
        n.append(titel)
        return Ergebnis(False, "keines", True, None, 1.0, 1, 1, 0.0)
    erzeuge(q, ziel, klassifiziere=k)
    erzeuge(q, ziel, klassifiziere=k)
    assert len(n) == 3
