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
create table if not exists klasse(
  vorlage_id text primary key, mobilitaet integer, unterthema text, ohne_volltext integer, kennzeichen text,
  fehler text, prompt_fassung text, sekunden real, tokens_ein integer, tokens_aus integer, kosten_usd real);
create table if not exists messsperre(satz text primary key, stand text);
"""


NEUE_SPALTEN = {"vorlage": [("volltext_url", "text"), ("volltext_quelle", "text")],
                "abrufstand": [("seiten", "integer")]}


def verbinde(pfad) -> sqlite3.Connection:
    if str(pfad) != ":memory:":
        Path(pfad).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(pfad), timeout=120)
    con.executescript(SCHEMA)
    for tabelle, spalten in NEUE_SPALTEN.items():
        vorhanden = {r[1] for r in con.execute(f"pragma table_info({tabelle})")}
        for name, typ in spalten:
            if name not in vorhanden:
                con.execute(f"alter table {tabelle} add column {name} {typ}")
    con.commit()
    return con


# Gabriel, Freigabepunkt 1 (05.12.2026): EILT-Vorlage gehoert dazu, Infovorlage nicht.
def im_umfang(vorlagentyp: str | None) -> int:
    return int(bool(vorlagentyp) and vorlagentyp.startswith(("Vorlage", "Antrag", "EILT-Vorlage")))


def volltext(p: dict) -> tuple[str | None, str]:
    """Hauptdatei, sonst erste PDF-Anlage (Gabriel, Freigabepunkt 1, 05.12.2026)."""
    haupt = (p.get("mainFile") or {}).get("accessUrl")
    if haupt:
        return haupt, "haupt"
    for a in p.get("auxiliaryFile") or []:
        if a.get("accessUrl") and a.get("mimeType") == "application/pdf":
            return a["accessUrl"], "anlage"
    return None, "keine"


def schreibe_vorlagen(con, seite: dict) -> int:
    n = 0
    for p in seite.get("data", []):
        if p.get("deleted"):
            continue
        haupt = (p.get("mainFile") or {}).get("accessUrl")
        url, quelle = volltext(p)
        con.execute("insert or replace into vorlage (oparl_id, datum, vorlagentyp, titel, hauptdatei_url, im_umfang, "
                    "volltext_url, volltext_quelle) values (?,?,?,?,?,?,?,?)",
                    (p["id"], p.get("date"), p.get("paperType"), p.get("name"), haupt, im_umfang(p.get("paperType")),
                     url, quelle))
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


def schreibe_klasse(con, vorlage_id: str, ergebnis, kennzeichen: str | None, prompt_fassung: str) -> None:
    e = ergebnis
    mob = None if e.mobilitaet is None else int(e.mobilitaet)
    con.execute("insert or replace into klasse values (?,?,?,?,?,?,?,?,?,?,?)",
                (vorlage_id, mob, e.unterthema, int(e.ohne_volltext), kennzeichen, e.fehler, prompt_fassung,
                 e.sekunden, e.tokens_ein, e.tokens_aus, e.kosten_usd))
    con.commit()


def merke_stand(con, liste: str, naechste_url: str | None, stand: str, seiten: int | None = None) -> None:
    """seiten = Zahl der Rohseiten, die zu diesem Stand gehoeren (Wiederaufnahme ueberschreibt danach)."""
    con.execute("insert or replace into abrufstand (liste, naechste_url, stand, seiten) values (?,?,?,?)",
                (liste, naechste_url, stand, seiten))
    con.commit()


def lies_stand(con, liste: str) -> tuple[str | None, str | None, int | None] | None:
    return con.execute("select naechste_url, stand, seiten from abrufstand where liste = ?", (liste,)).fetchone()
