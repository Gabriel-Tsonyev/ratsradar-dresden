"""Zaehlbericht ueber den Datenstand, Grundlage fuer die Wahl des Zeitraums (Freigabepunkt 1).

Aufruf: python -m ratsradar.zaehlung  -> daten/zaehlbericht.md und daten/zaehlbericht.json
"""
import json
import time

from . import config, db


def bericht(con) -> dict:
    je_monat = dict(con.execute(
        "select substr(datum, 1, 7), count(*) from vorlage where datum is not null group by 1 order by 1"))
    je_typ = [(t, n, u) for t, n, u in con.execute(
        "select vorlagentyp, count(*), max(im_umfang) from vorlage group by vorlagentyp order by 2 desc")]
    gesamt, mit = con.execute("select count(*), count(hauptdatei_url) from vorlage").fetchone()
    werte = {("leer" if e is None else e): n for e, n in con.execute(
        "select ergebnis, count(*) from top group by ergebnis order by 2 desc")}
    werte_mit_vorlage = {("leer" if e is None else e): n for e, n in con.execute(
        "select t.ergebnis, count(*) from top t where t.oparl_id in (select top_id from beratung) "
        "group by t.ergebnis order by 2 desc")}
    je_jahr = {j: round(g / n, 4) for j, g, n in con.execute(
        "select coalesce(substr(s.beginn, 1, 4), 'unbekannt'), count(t.ergebnis), count(*) "
        "from top t left join sitzung s on s.oparl_id = t.sitzung_id group by 1 order by 1")}
    return {
        "je_monat": je_monat,
        "je_vorlagentyp": je_typ,
        "anteil_mit_hauptdatei": (mit / gesamt) if gesamt else None,
        "ergebniswerte": werte,
        "ergebniswerte_tops_mit_vorlage": werte_mit_vorlage,
        "anteil_ergebnis_gefuellt_je_jahr": je_jahr,
    }


def main() -> None:
    con = db.verbinde(config.DB_PFAD)
    b = bericht(con)
    b["stand"] = time.strftime("%Y-%m-%d %H:%M")
    b["abrufstand"] = {l: s for l, _, s in con.execute("select * from abrufstand")}
    b["anzahl"] = {t: con.execute(f"select count(*) from {t}").fetchone()[0] for t in ("vorlage", "beratung", "top", "sitzung")}
    b["im_umfang"] = con.execute("select count(*) from vorlage where im_umfang = 1").fetchone()[0]
    config.DATEN.joinpath("zaehlbericht.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: b[k] for k in ("stand", "abrufstand", "anzahl", "im_umfang", "anteil_mit_hauptdatei")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
