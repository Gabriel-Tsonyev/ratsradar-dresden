import pytest

from ratsradar.db import schreibe_vorlagen, verbinde
from ratsradar.klassifikation import Ergebnis
from ratsradar.lauf import ModellGestoppt, klassifiziere_vorlagen

O = "https://oparl.dresden.de"


@pytest.fixture
def con():
    c = verbinde(":memory:")
    schreibe_vorlagen(c, {"data": [{"id": f"{O}/papers/{i}", "name": f"T{i}", "date": "2025-01-01",
                                    "paperType": "Vorlage"} for i in range(4)]})
    return c


def ok(*a, **k):
    ok.n += 1
    return Ergebnis(True, "oepnv", True, None, 1.0, 10, 5, 0.001)


def kaputt(*a, **k):
    kaputt.n += 1
    return Ergebnis(None, None, True, "exit 1", 1.0, 0, 0, 0.0)


def ids(con):
    return [r[0] for r in con.execute("select oparl_id from vorlage order by oparl_id")]


def test_bereits_klassifizierte_werden_uebersprungen(con):
    ok.n = 0
    klassifiziere_vorlagen(con, ids(con)[:2], "F1", klassifiziere=ok)
    klassifiziere_vorlagen(con, ids(con), "F1", klassifiziere=ok)
    assert ok.n == 4 and con.execute("select count(*) from klasse").fetchone()[0] == 4


def test_neue_fassung_klassifiziert_neu(con):
    ok.n = 0
    klassifiziere_vorlagen(con, ids(con), "F1", klassifiziere=ok)
    klassifiziere_vorlagen(con, ids(con), "F2", klassifiziere=ok)
    assert ok.n == 8


def test_pdf_abruffehler_wird_beim_naechsten_lauf_wiederholt(con, monkeypatch):
    import urllib.error

    from ratsradar import lauf

    def kaputter_abruf(*a, **k):
        raise urllib.error.URLError("weg")
    monkeypatch.setattr(lauf.pdftext, "lade", kaputter_abruf)
    con.execute("update vorlage set volltext_url = 'https://oparl.dresden.de/files/1'")
    ok.n = 0
    klassifiziere_vorlagen(con, ids(con), "F1", klassifiziere=ok)
    klassifiziere_vorlagen(con, ids(con), "F1", klassifiziere=ok)
    assert ok.n == 8
    assert {r[0] for r in con.execute("select kennzeichen from klasse")} == {"abruf_URLError"}


def test_abgelehnte_adresse_hat_eigenes_kennzeichen_und_wird_nicht_wiederholt(con):
    # echte Sperre, kein Netz: die Adresse scheitert schon an pruefe_url
    con.execute("update vorlage set volltext_url = 'https://oparl.dresden.de/files/people;1'")
    ok.n = 0
    klassifiziere_vorlagen(con, ids(con), "F1", klassifiziere=ok)
    klassifiziere_vorlagen(con, ids(con), "F1", klassifiziere=ok)
    assert ok.n == 4
    assert {r[0] for r in con.execute("select kennzeichen from klasse")} == {"adresse_abgelehnt"}


def test_fehler_stoppt_den_lauf_und_wird_gespeichert(con):
    kaputt.n = 0
    with pytest.raises(ModellGestoppt):
        klassifiziere_vorlagen(con, ids(con), "F1", klassifiziere=kaputt)
    assert kaputt.n == 1
    assert con.execute("select fehler from klasse").fetchall() == [("exit 1",)]


def test_fehlerzeile_wird_beim_naechsten_lauf_wiederholt(con):
    kaputt.n = ok.n = 0
    with pytest.raises(ModellGestoppt):
        klassifiziere_vorlagen(con, ids(con), "F1", klassifiziere=kaputt)
    klassifiziere_vorlagen(con, ids(con), "F1", klassifiziere=ok)
    assert ok.n == 4 and con.execute("select count(*) from klasse where fehler is null").fetchone()[0] == 4
