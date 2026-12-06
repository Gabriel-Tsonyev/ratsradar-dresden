"""Listen der OParl-Schnittstelle abrufen, wiederaufnehmbar.

Aufruf: python -m ratsradar.abruf <papers|meetings|agendaitems> [--max-seiten N] [--pause S] [--neu]
Rohseiten unveraendert nach roh/<liste>/<nr>.json, strukturierte Zeilen nach daten/ratsradar.sqlite.
"""
import argparse
import json
import time

from . import config, db
from .oparl import hole_json, seiten

BODY_SCHLUESSEL = {"papers": "paper", "meetings": "meeting", "agendaitems": "agendaItem"}
SCHREIBER = {"papers": db.schreibe_vorlagen, "meetings": db.schreibe_sitzungen, "agendaitems": db.schreibe_tops}


def start_url(liste: str, pause_s: float) -> str:
    bodies = hole_json(config.OPARL_START, pause_s=pause_s)
    return bodies["data"][0][BODY_SCHLUESSEL[liste]]


def lauf(liste: str, max_seiten: int | None, pause_s: float, neu: bool, max_minuten: float | None = None) -> None:
    con = db.verbinde(config.DB_PFAD)
    ablage = config.ROH / liste
    ablage.mkdir(parents=True, exist_ok=True)
    stand = db.lies_stand(con, liste)
    if stand and stand[1] == "fertig" and not neu:
        print(f"{liste}: bereits vollstaendig abgerufen, --neu fuer erneuten Lauf")
        return
    ab_url = None if neu or not stand else stand[0]
    # Nummer aus dem gemerkten Stand: bricht ein Lauf zwischen Rohseite und Stand ab, wird die Seite
    # beim naechsten Lauf ueberschrieben statt ein zweites Mal abgelegt. Alter Stand ohne Zahl: Dateien zaehlen.
    if stand and not neu and stand[2] is not None:
        nr = stand[2]
    else:
        nr = len(list(ablage.glob("*.json")))
    if neu:
        # Alter Stand "fertig" darf einen abgebrochenen Neulauf nicht als vollstaendig ausgeben.
        db.merke_stand(con, liste, None, "laeuft", nr)
    zeilen = 0
    t0 = time.time()
    for i, (url, seite) in enumerate(seiten(start_url(liste, pause_s), ab_url=ab_url,
                                            hole=lambda u: hole_json(u, pause_s=pause_s)), 1):
        nr += 1
        (ablage / f"{nr:06d}.json").write_text(json.dumps(seite, ensure_ascii=False), encoding="utf-8")
        zeilen += SCHREIBER[liste](con, seite)
        naechste = (seite.get("links") or {}).get("next")
        db.merke_stand(con, liste, naechste, "laeuft" if naechste else "fertig", nr)
        if i % 50 == 0:
            print(f"{liste}: {i} Seiten, {zeilen} Zeilen, {time.time() - t0:.0f} s", flush=True)
        if max_seiten and i >= max_seiten:
            break
        if max_minuten and time.time() - t0 >= max_minuten * 60:
            break
    print(f"{liste}: fertig mit diesem Lauf, {zeilen} Zeilen, {time.time() - t0:.0f} s", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("liste", choices=sorted(BODY_SCHLUESSEL))
    ap.add_argument("--max-seiten", type=int)
    ap.add_argument("--pause", type=float, default=1.0)
    ap.add_argument("--neu", action="store_true")
    ap.add_argument("--max-minuten", type=float)
    a = ap.parse_args()
    lauf(a.liste, a.max_seiten, a.pause, a.neu, a.max_minuten)


if __name__ == "__main__":
    main()
