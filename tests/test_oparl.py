import io
import json
import urllib.error

import pytest

from ratsradar.oparl import OparlGesperrt, hole_json, seiten


class Antwort(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def mache_spion(daten=None):
    def oeffne(req, timeout=None):
        oeffne.aufrufe += 1
        oeffne.url = req.full_url if hasattr(req, "full_url") else req
        return Antwort(json.dumps(daten or {"ok": True}).encode("utf-8"))
    oeffne.aufrufe = 0
    return oeffne


def mache_fehler(code):
    def oeffne(req, timeout=None):
        oeffne.aufrufe += 1
        raise urllib.error.HTTPError(req.full_url, code, "x", {}, None)
    oeffne.aufrufe = 0
    return oeffne


def test_http_wird_https():
    spion = mache_spion()
    hole_json("http://oparl.dresden.de/bodies", oeffne=spion, pause_s=0)
    assert spion.url.startswith("https://")


def test_drei_mal_503_wirft_gesperrt():
    immer_503 = mache_fehler(503)
    with pytest.raises(OparlGesperrt):
        hole_json("https://oparl.dresden.de/x", oeffne=immer_503, pause_s=0)
    assert immer_503.aufrufe == 3


def test_429_wird_wiederholt_dann_erfolg():
    folge = [mache_fehler(429), mache_spion({"ok": 1})]

    def oeffne(req, timeout=None):
        f = folge[0] if oeffne.n == 0 else folge[1]
        oeffne.n += 1
        return f(req, timeout)
    oeffne.n = 0
    assert hole_json("https://oparl.dresden.de/x", oeffne=oeffne, pause_s=0) == {"ok": 1}


def test_404_wird_nicht_wiederholt():
    nf = mache_fehler(404)
    with pytest.raises(urllib.error.HTTPError):
        hole_json("https://oparl.dresden.de/x", oeffne=nf, pause_s=0)
    assert nf.aufrufe == 1


def test_fremder_host_wird_abgelehnt():
    with pytest.raises(ValueError):
        hole_json("https://ratsinfo.dresden.de/x", oeffne=mache_spion(), pause_s=0)


def test_personen_endpunkte_in_dresdner_url_form_werden_abgelehnt():
    for pfad in ("bodies/0001/persons/1", "bodies/0001/people", "bodies/0001/memberships/2", "bodies/0001/person"):
        with pytest.raises(ValueError):
            hole_json(f"https://oparl.dresden.de/{pfad}", oeffne=mache_spion(), pause_s=0)


def test_normale_listen_bleiben_erlaubt():
    for pfad in ("bodies/0001/papers?page=2", "bodies/0001/agendaitems", "bodies/0001/meetings"):
        hole_json(f"https://oparl.dresden.de/{pfad}", oeffne=mache_spion(), pause_s=0)


@pytest.mark.parametrize("url", [
    "ftp://oparl.dresden.de/bodies/0001/papers",
    "file://oparl.dresden.de/etc",
    "https://oparl.dresden.de:8443/bodies/0001/papers",
    "https://nutzer:geheim@oparl.dresden.de/bodies/0001/papers",
    "https://nutzer@oparl.dresden.de/bodies/0001/papers",
    "https://oparl.dresden.de/bodies/0001/%70eople/1",
    "https://oparl.dresden.de/bodies/0001/PERSONS/1",
    "https://oparl.dresden.de/bodies/0001/people.json",
    "https://oparl.dresden.de/bodies/0001/memberships.json?x=1",
])
def test_gehaertete_sperre_lehnt_ab(url):
    spion = mache_spion()
    with pytest.raises(ValueError):
        hole_json(url, oeffne=spion, pause_s=0)
    assert spion.aufrufe == 0


@pytest.mark.parametrize("url", [
    "https://oparl.dresden.de/bodies/0001/people;x=1/1",
    "https://oparl.dresden.de/bodies/0001/persons;jsessionid=a",
    "https://oparl.dresden.de/bodies/0001/people%2F1",
    "https://oparl.dresden.de/bodies/0001%2Fpeople%2F1",
    "https://oparl.dresden.de/bodies/0001/%2Fpeople",
    "https://oparl.dresden.de/bodies/0001\\people\\1",
    "https://oparl.dresden.de/bodies/0001%5Cpeople%5C1",
    "https://oparl.dresden.de/bodies/0001/%2570eople/1",
    "https://oparl.dresden.de/bodies/0001/people%00",
    "https://oparl.dresden.de/bodies/0001/people%20",
    "https://oparl.dresden.de/bodies/0001/person%3Fx",
    "https://oparl.dresden.de/bodies/0001/person%23x",
    "https://oparl.dresden.de/bodies/0001/person:1",
    "https://oparl.dresden.de/bodies/0001/person-1",
    "https://oparl.dresden.de/bodies/0001/person_list",
    "https://oparl.dresden.de/bodies/0001/.people",
    "https://oparl.dresden.de/bodies/0001/peoples",
    "https://oparl.dresden.de/bodies/0001/per%C5%BFon",
    "https://oparl.dresden.de/bodies/0001/%EF%BD%90eople",
    "https://oparl.dresden.de/bodies/0001/papers?type=person",
    "https://oparl.dresden.de/oparl.php?path=/bodies/0001/people",
    "https://oparl.dresden.de?people",
    "https://opa\trl.dresden.de/bodies",
    " https://oparl.dresden.de/bodies",
    "https://oparl.dresden.de:abc/x",
])
def test_umgehungen_der_personensperre_werden_abgelehnt(url):
    from ratsradar.oparl import AdresseAbgelehnt
    spion = mache_spion()
    with pytest.raises(AdresseAbgelehnt):
        hole_json(url, oeffne=spion, pause_s=0)
    assert spion.aufrufe == 0


@pytest.mark.parametrize("url", [
    "https://oparl.dresden.de/bodies/0001/person1",
    "https://oparl.dresden.de/bodies/0001/persons2/1",
    "https://oparl.dresden.de/bodies/0001/papers?type=person1",
    "http://oparl.dresden.de:443/bodies/0001/papers",
    None,
    5,
])
def test_weitere_faelle_werden_abgelehnt(url):
    from ratsradar.oparl import AdresseAbgelehnt, pruefe_url
    with pytest.raises(AdresseAbgelehnt):
        pruefe_url(url)


def test_fragment_wird_entfernt_und_zeitzone_bleibt():
    from ratsradar.oparl import pruefe_url
    assert pruefe_url("https://oparl.dresden.de/bodies/0001/papers#people") == \
        "https://oparl.dresden.de/bodies/0001/papers"
    u = "https://oparl.dresden.de/bodies/0001/papers?modified_since=2024-01-01T00:00:00+01:00"
    assert pruefe_url(u) == u


@pytest.mark.parametrize("ziel", ["https://oparl.dresden.de/bodies/0001/people;x=1",
                                  "https://oparl.dresden.de/bodies/0001%2Fpeople"])
def test_umleitung_auf_umgehung_wird_abgelehnt(ziel):
    from ratsradar.oparl import AdresseAbgelehnt
    with pytest.raises(ValueError, match="Umleitung") as e:
        _umleitung(ziel)
    # bewusst kein AdresseAbgelehnt: das Umleitungsziel bestimmt der Server, ein spaeterer Lauf darf neu versuchen
    assert not isinstance(e.value, AdresseAbgelehnt)


@pytest.mark.parametrize("url, erwartet", [
    ("HTTP://oparl.dresden.de/bodies/0001/papers", "https://oparl.dresden.de/bodies/0001/papers"),
    ("http://oparl.dresden.de:80/bodies/0001/papers", "https://oparl.dresden.de/bodies/0001/papers"),
    ("https://OPARL.Dresden.de/bodies/0001/papers", "https://oparl.dresden.de/bodies/0001/papers"),
    ("https://oparl.dresden.de:443/bodies/0001/papers", "https://oparl.dresden.de/bodies/0001/papers"),
    ("https://oparl.dresden.de/bodies/0001/papers?page=2&modified_since=2024-01-01T00%3A00%3A00",
     "https://oparl.dresden.de/bodies/0001/papers?page=2&modified_since=2024-01-01T00%3A00%3A00"),
    ("https://oparl.dresden.de/bodies/0001/files/7/Personalentwicklung.pdf",
     "https://oparl.dresden.de/bodies/0001/files/7/Personalentwicklung.pdf"),
])
def test_gleichwertige_schreibweisen_bleiben_erlaubt_und_werden_https(url, erwartet):
    spion = mache_spion()
    hole_json(url, oeffne=spion, pause_s=0)
    assert spion.url == erwartet


def test_pdf_erstadresse_durchlaeuft_dieselbe_sperre(tmp_path):
    from ratsradar.pdftext import lade
    for url in ("https://oparl.dresden.de/bodies/0001/people/1.pdf", "ftp://oparl.dresden.de/x.pdf",
                "https://a@oparl.dresden.de/x.pdf"):
        with pytest.raises(ValueError):
            lade(url, tmp_path / "x.pdf", oeffne=mache_spion())


def test_personen_endpunkte_werden_abgelehnt():
    for pfad in ("person", "membership"):
        with pytest.raises(ValueError):
            hole_json(f"https://oparl.dresden.de/{pfad}?body=1", oeffne=mache_spion(), pause_s=0)


DREI = {
    "https://a/1": {"data": [1], "links": {"next": "https://a/2"}},
    "https://a/2": {"data": [2], "links": {"next": "https://a/3"}},
    "https://a/3": {"data": [3], "links": {}},
}


def drei_seiten(url):
    return DREI[url]


def test_seiten_folgen_next():
    assert [u for u, _ in seiten("https://a/1", hole=drei_seiten)] == ["https://a/1", "https://a/2", "https://a/3"]


def test_wiederaufnahme_startet_bei_gemerkter_url():
    urls = [u for u, _ in seiten("https://a/1", ab_url="https://a/3", hole=drei_seiten)]
    assert urls == ["https://a/3"]


def _umleitung(ziel):
    import urllib.request
    from ratsradar.oparl import NurOparlUmleitung
    req = urllib.request.Request("https://oparl.dresden.de/papers")
    return NurOparlUmleitung().redirect_request(req, None, 302, "Found", {}, ziel)


def test_umleitung_auf_fremden_host_wird_abgelehnt():
    import pytest
    with pytest.raises(ValueError, match="Umleitung"):
        _umleitung("https://example.org/papers")


def test_umleitung_auf_personen_endpunkt_wird_abgelehnt():
    import pytest
    with pytest.raises(ValueError):
        _umleitung("https://oparl.dresden.de/bodies/0001/people/1")


def test_umleitung_innerhalb_oparl_ist_erlaubt():
    assert _umleitung("https://oparl.dresden.de/papers?page=2").full_url == "https://oparl.dresden.de/papers?page=2"


def test_standard_oeffner_pruefen_umleitungen():
    from ratsradar import oparl, pdftext
    assert oparl.hole_json.__kwdefaults__["oeffne"] is oparl.oeffne
    assert pdftext.lade.__kwdefaults__["oeffne"] is oparl.oeffne
