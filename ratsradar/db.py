"""SQLite-Schema und Schreibfunktionen. Keine Personenfelder."""
import sqlite3
from pathlib import Path

SCHEMA = """
create table if not exists vorlage(
  oparl_id text primary key, datum text, vorlagentyp text, titel text, hauptdatei_url text, im_umfang integer);
create table if not exists beratung(
  vorlage_id text, top_id text, sitzung_id text, gremium_id text, rolle text);
create index if not exists beratung_vorlage on beratung(vorlage_id);
create table if not exists top(oparl_id text primary key, sitzung_id text, ergebnis text);
create table if not exists sitzung(oparl_id text primary key, beginn text, gremium_id text);
create table if not exists abrufstand(liste text primary key, naechste_url text, stand text);
"""


def verbinde(pfad) -> sqlite3.Connection:
    if str(pfad) != ":memory:":
        Path(pfad).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(pfad), timeout=120)
    con.executescript(SCHEMA)
    return con


def im_umfang(vorlagentyp: str | None) -> int:
    return int(bool(vorlagentyp) and vorlagentyp.startswith(("Vorlage", "Antrag")))


def schreibe_vorlagen(con, seite: dict) -> int:
    n = 0
    for p in seite.get("data", []):
        if p.get("deleted"):
            continue
        haupt = (p.get("mainFile") or {}).get("accessUrl")
        con.execute("insert or replace into vorlage values (?,?,?,?,?,?)",
                    (p["id"], p.get("date"), p.get("paperType"), p.get("name"), haupt, im_umfang(p.get("paperType"))))
        con.execute("delete from beratung where vorlage_id = ?", (p["id"],))
        for c in p.get("consultation") or []:
            gremien = c.get("organization") or [None]
            con.execute("insert into beratung values (?,?,?,?,?)",
                        (p["id"], c.get("agendaItem"), c.get("meeting"), gremien[0], c.get("role")))
        n += 1
    con.commit()
    return n


def schreibe_tops(con, seite: dict) -> int:
    n = 0
    for a in seite.get("data", []):
        con.execute("insert or replace into top values (?,?,?)", (a["id"], a.get("meeting"), a.get("result")))
        n += 1
    con.commit()
    return n


def schreibe_sitzungen(con, seite: dict) -> int:
    n = 0
    for m in seite.get("data", []):
        gremien = m.get("organization") or [None]
        con.execute("insert or replace into sitzung values (?,?,?)", (m["id"], m.get("start"), gremien[0]))
        n += 1
    con.commit()
    return n


def merke_stand(con, liste: str, naechste_url: str | None, stand: str) -> None:
    con.execute("insert or replace into abrufstand values (?,?,?)", (liste, naechste_url, stand))
    con.commit()


def lies_stand(con, liste: str) -> tuple[str | None, str | None] | None:
    return con.execute("select naechste_url, stand from abrufstand where liste = ?", (liste,)).fetchone()
