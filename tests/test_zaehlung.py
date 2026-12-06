import pytest

from ratsradar.db import schreibe_sitzungen, schreibe_tops, schreibe_vorlagen, verbinde
from ratsradar.zaehlung import bericht

O = "https://oparl.dresden.de"


def vorlage(i, typ, datum="2026-11-01", haupt=False, beratung=None):
    p = {"id": f"{O}/papers/{i}", "name": "T", "date": datum, "paperType": typ}
    if haupt:
        p["mainFile"] = {"accessUrl": f"{O}/files/{i}"}
    if beratung:
        p["consultation"] = [{"agendaItem": beratung, "meeting": f"{O}/meetings/1", "organization": [f"{O}/organizations/1"], "role": "x"}]
    return p


@pytest.fixture
def con_mit_drei_typen():
    con = verbinde(":memory:")
    schreibe_vorlagen(con, {"data": [vorlage(1, "Vorlage OB", haupt=True), vorlage(2, "Antrag Ortschaft X", "2026-10-05"),
                                     vorlage(3, "Anfrage")]})
    return con


@pytest.fixture
def con_mit_tops():
    con = verbinde(":memory:")
    ergebnisse = ["Zustimmung"] * 6 + ["Vertagung", None]
    schreibe_tops(con, {"data": [{"id": f"{O}/agendaitems/{i}", "meeting": f"{O}/meetings/{1 if i < 4 else 2}",
                                  **({"result": e} if e else {})} for i, e in enumerate(ergebnisse)]})
    schreibe_sitzungen(con, {"data": [{"id": f"{O}/meetings/1", "start": "2025-03-01T10:00:00+01:00"},
                                      {"id": f"{O}/meetings/2", "start": "2026-03-01T10:00:00+01:00"}]})
    return con


def test_unbekannter_typ_bleibt_sichtbar(con_mit_drei_typen):
    typen = {t: umfang for t, _, umfang in bericht(con_mit_drei_typen)["je_vorlagentyp"]}
    assert typen == {"Vorlage OB": 1, "Antrag Ortschaft X": 1, "Anfrage": 0}


def test_je_monat_und_hauptdatei(con_mit_drei_typen):
    b = bericht(con_mit_drei_typen)
    assert b["je_monat"] == {"2026-10": 1, "2026-11": 2}
    assert b["anteil_mit_hauptdatei"] == pytest.approx(1 / 3)


def test_leeres_ergebnis_wird_gezaehlt(con_mit_tops):
    assert bericht(con_mit_tops)["ergebniswerte"] == {"Zustimmung": 6, "Vertagung": 1, "leer": 1}


def test_anteil_gefuellt_je_jahr(con_mit_tops):
    # Sitzung 1 (2025): TOPs 0..3 alle gefuellt; Sitzung 2 (2026): TOPs 4..7, einer leer
    assert bericht(con_mit_tops)["anteil_ergebnis_gefuellt_je_jahr"] == {"2025": 1.0, "2026": 0.75}


def test_main_mit_gefuelltem_abrufstand(tmp_path, monkeypatch):
    import json

    from ratsradar import config, db, zaehlung
    monkeypatch.setattr(config, "DB_PFAD", tmp_path / "t.sqlite")
    monkeypatch.setattr(config, "DATEN", tmp_path)
    con = verbinde(config.DB_PFAD)
    db.merke_stand(con, "papers", None, "fertig", 7)
    zaehlung.main()
    b = json.loads((tmp_path / "zaehlbericht.json").read_text(encoding="utf-8"))
    assert b["abrufstand"] == {"papers": "fertig"}


def test_leere_datenbank_stuerzt_nicht_ab():
    b = bericht(verbinde(":memory:"))
    assert b["anteil_mit_hauptdatei"] is None and b["ergebniswerte"] == {}
