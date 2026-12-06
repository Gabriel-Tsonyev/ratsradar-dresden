"""Stapellauf der Klassifikation, wiederaufnehmbar.

Aufruf: python -m ratsradar.lauf <entwicklung|test|alle>
entwicklung/test: die Vorlagen dieses Satzes aus labels/stichprobe_opus.csv; alle: Umfang und Zeitraum.
"""
import argparse
import csv
import time

from . import config, db, pdftext
from .klassifikation import PROMPT_FASSUNG, klassifiziere as _klassifiziere
from .oparl import AdresseAbgelehnt
from .stichprobe import grundgesamtheit, pdf_pfad


class ModellGestoppt(RuntimeError):
    """Stopp-Regel 2: Modellaufruf zweimal in Folge gescheitert oder ohne structured_output."""


def _volltext(oparl_id: str, url: str | None) -> tuple[str | None, str | None]:
    if not url:
        return None, "keine_datei"
    pfad = pdf_pfad(oparl_id)
    try:
        pdftext.lade(url, pfad, pause_s=1.0)
    except AdresseAbgelehnt:  # Sperre, kein Netzfehler: eigenes Kennzeichen, kein neuer Versuch
        return None, "adresse_abgelehnt"
    except Exception as e:  # Abruf gescheitert: ohne Volltext, Grund als Kennzeichen
        return None, f"abruf_{type(e).__name__}"
    return pdftext.text(pfad)


def klassifiziere_vorlagen(con, ids: list[str], prompt_fassung: str = PROMPT_FASSUNG, *,
                           klassifiziere=_klassifiziere) -> dict:
    # adresse_abgelehnt gilt als fertig; wird die Sperre in oparl.py gelockert, diese Zeilen aus klasse loeschen
    fertig = {r[0] for r in con.execute(
        "select vorlage_id from klasse where prompt_fassung = ? and fehler is null "
        "and coalesce(kennzeichen, '') not like 'abruf_%'", (prompt_fassung,))}
    offen = [i for i in ids if i not in fertig]
    t0 = time.time()
    for n, vid in enumerate(offen, 1):
        titel, typ, url = con.execute("select titel, vorlagentyp, volltext_url from vorlage where oparl_id = ?",
                                      (vid,)).fetchone()
        text, kennzeichen = _volltext(vid, url)
        e = klassifiziere(titel or "", typ or "", text)
        db.schreibe_klasse(con, vid, e, kennzeichen, prompt_fassung)
        if e.fehler:
            raise ModellGestoppt(f"{vid}: {e.fehler} nach zwei Versuchen, Lauf angehalten ({n - 1} neu klassifiziert)")
        if n % 50 == 0:
            print(f"{n}/{len(offen)} klassifiziert, {time.time() - t0:.0f} s", flush=True)
    return {"uebersprungen": len(ids) - len(offen), "neu": len(offen), "sekunden": round(time.time() - t0, 1)}


def ids_aus_labels(satz: str) -> list[str]:
    with open(config.LABEL_DATEI, encoding="utf-8-sig", newline="") as f:
        return [z["oparl_id"] for z in csv.DictReader(f) if z["satz"] == satz]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("menge", choices=["entwicklung", "test", "alle"])
    a = ap.parse_args()
    con = db.verbinde(config.DB_PFAD)
    ids = [v["oparl_id"] for v in grundgesamtheit(con)] if a.menge == "alle" else ids_aus_labels(a.menge)
    print(f"{a.menge}: {len(ids)} Vorlagen, Prompt-Fassung {PROMPT_FASSUNG}", flush=True)
    print(klassifiziere_vorlagen(con, ids), flush=True)


if __name__ == "__main__":
    main()
