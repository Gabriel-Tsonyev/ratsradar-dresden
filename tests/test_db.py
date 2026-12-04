import json
from pathlib import Path

import pytest

from ratsradar.db import schreibe_sitzungen, schreibe_tops, schreibe_vorlagen, verbinde

DATEN = Path(__file__).parent / "daten"
SEITE1 = json.loads((DATEN / "papers_seite1.json").read_text(encoding="utf-8"))


@pytest.fixture
def con():
    return verbinde(":memory:")


def vorlage(typ, i=[0]):
    i[0] += 1
    return {"id": f"https://oparl.dresden.de/papers/{i[0]}", "name": "T", "date": "2026-11-01", "paperType": typ}


def test_zweimal_schreiben_ergibt_keine_doppelzeilen(con):
    schreibe_vorlagen(con, SEITE1)
    schreibe_vorlagen(con, SEITE1)
    assert con.execute("select count(*) from vorlage").fetchone()[0] == 10


def test_beratungen_ohne_doppelzeilen(con):
    schreibe_vorlagen(con, SEITE1)
    n = con.execute("select count(*) from beratung").fetchone()[0]
    schreibe_vorlagen(con, SEITE1)
    assert n > 0 and con.execute("select count(*) from beratung").fetchone()[0] == n


def test_umfang_nach_vorlagentyp(con):
    schreibe_vorlagen(con, {"data": [vorlage("Vorlage OB"), vorlage("Antrag Ortschaft X"), vorlage("Anfrage")]})
    assert [r[0] for r in con.execute("select im_umfang from vorlage order by rowid")] == [1, 1, 0]


def test_hauptdatei_wird_uebernommen(con):
    schreibe_vorlagen(con, SEITE1)
    n = con.execute("select count(*) from vorlage where hauptdatei_url is not null").fetchone()[0]
    assert n == sum(1 for p in SEITE1["data"] if p.get("mainFile"))


def test_tops_und_sitzungen(con):
    schreibe_tops(con, {"data": [
        {"id": "https://oparl.dresden.de/agendaitems/1", "meeting": "https://oparl.dresden.de/meetings/9", "result": "Zustimmung"},
        {"id": "https://oparl.dresden.de/agendaitems/2", "meeting": "https://oparl.dresden.de/meetings/9"},
    ]})
    schreibe_sitzungen(con, {"data": [
        {"id": "https://oparl.dresden.de/meetings/9", "start": "2026-11-12T16:00:00+01:00", "organization": ["https://oparl.dresden.de/organizations/5"]},
    ]})
    assert con.execute("select ergebnis from top order by oparl_id").fetchall() == [("Zustimmung",), (None,)]
    assert con.execute("select beginn, gremium_id from sitzung").fetchone() == ("2026-11-12T16:00:00+01:00", "https://oparl.dresden.de/organizations/5")


def test_keine_personenfelder_im_schema(con):
    spalten = {r[1] for t in ("vorlage", "beratung", "top", "sitzung") for r in con.execute(f"pragma table_info({t})")}
    assert not spalten & {"person", "originatorperson", "name_person", "author"}
