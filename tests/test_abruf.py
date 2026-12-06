import pytest

from ratsradar import abruf, config, db

SEITEN = {
    "u1": {"data": [{"id": "a1"}], "links": {"next": "u2"}},
    "u2": {"data": [{"id": "a2"}], "links": {"next": "u3"}},
    "u3": {"data": [{"id": "a3"}], "links": {}},
}


def falsche_seiten(start, ab_url=None, hole=None):
    url = ab_url or start
    while url:
        seite = SEITEN[url]
        yield url, seite
        url = seite["links"].get("next")


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ROH", tmp_path / "roh")
    monkeypatch.setattr(config, "DB_PFAD", tmp_path / "t.sqlite")
    monkeypatch.setattr(abruf, "start_url", lambda liste, pause_s: "u1")
    monkeypatch.setattr(abruf, "seiten", falsche_seiten)
    return tmp_path


def test_abbruch_zwischen_rohseite_und_stand_legt_keine_rohseite_doppelt_ab(umgebung, monkeypatch):
    echt = db.merke_stand
    aufrufe = {"n": 0}

    def bricht_beim_zweiten(*a, **kw):
        aufrufe["n"] += 1
        if aufrufe["n"] == 2:
            raise RuntimeError
        return echt(*a, **kw)

    monkeypatch.setattr(db, "merke_stand", bricht_beim_zweiten)
    with pytest.raises(RuntimeError):
        abruf.lauf("agendaitems", None, 0, False)
    monkeypatch.setattr(db, "merke_stand", echt)
    abruf.lauf("agendaitems", None, 0, False)
    ablage = umgebung / "roh" / "agendaitems"
    dateien = sorted(p.name for p in ablage.glob("*.json"))
    assert dateien == ["000001.json", "000002.json", "000003.json"]
    assert '"a2"' in (ablage / "000002.json").read_text(encoding="utf-8")
    assert db.lies_stand(db.verbinde(config.DB_PFAD), "agendaitems") == (None, "fertig", 3)


def test_abbruch_im_neuen_lauf_wird_wieder_aufgenommen_statt_als_fertig_zu_gelten(umgebung, monkeypatch):
    abruf.lauf("agendaitems", None, 0, False)
    echt = db.merke_stand

    def bricht_nach_erster_seite(con, liste, naechste, stand, seiten=None):
        if naechste == "u2":
            raise RuntimeError
        return echt(con, liste, naechste, stand, seiten)

    monkeypatch.setattr(db, "merke_stand", bricht_nach_erster_seite)
    with pytest.raises(RuntimeError):
        abruf.lauf("agendaitems", None, 0, True)
    monkeypatch.setattr(db, "merke_stand", echt)
    abruf.lauf("agendaitems", None, 0, False)
    ablage = umgebung / "roh" / "agendaitems"
    assert len(list(ablage.glob("*.json"))) == 6
    assert db.lies_stand(db.verbinde(config.DB_PFAD), "agendaitems") == (None, "fertig", 6)


def test_vollstaendiger_lauf_merkt_seitenzahl(umgebung):
    abruf.lauf("agendaitems", None, 0, False)
    con = db.verbinde(config.DB_PFAD)
    assert db.lies_stand(con, "agendaitems") == (None, "fertig", 3)


def test_alter_stand_ohne_seitenzahl_zaehlt_dateien(umgebung):
    con = db.verbinde(config.DB_PFAD)
    con.execute("insert or replace into abrufstand (liste, naechste_url, stand) values ('agendaitems', 'u2', 'laeuft')")
    con.commit()
    ablage = umgebung / "roh" / "agendaitems"
    ablage.mkdir(parents=True)
    (ablage / "000001.json").write_text("{}", encoding="utf-8")
    abruf.lauf("agendaitems", None, 0, False)
    assert sorted(p.name for p in ablage.glob("*.json")) == ["000001.json", "000002.json", "000003.json"]
