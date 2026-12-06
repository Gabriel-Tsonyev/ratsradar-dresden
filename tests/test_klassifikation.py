import json
from types import SimpleNamespace

from ratsradar import config
from ratsradar.klassifikation import Ergebnis, klassifiziere

ERFOLG = {
    "is_error": False,
    "structured_output": {"mobilitaet": True, "unterthema": "radverkehr"},
    "usage": {"input_tokens": 2, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 0, "output_tokens": 84},
    "total_cost_usd": 0.04,
}


def attrappe(antwort):
    def lauf(cmd, **kw):
        lauf.aufrufe += 1
        lauf.cmd = cmd
        lauf.eingabe = kw.get("input")
        return SimpleNamespace(returncode=0, stdout=json.dumps(antwort), stderr="")
    lauf.aufrufe = 0
    return lauf


def attrappe_fehler_mit(returncode=1, stdout=""):
    def lauf(cmd, **kw):
        lauf.aufrufe += 1
        return SimpleNamespace(returncode=returncode, stdout=stdout, stderr="boom")
    lauf.aufrufe = 0
    return lauf


def test_erfolg_liest_structured_output():
    e = klassifiziere("Radweg X", "Vorlage OB", "Text", lauf=attrappe(ERFOLG))
    assert isinstance(e, Ergebnis)
    assert (e.mobilitaet, e.unterthema, e.ohne_volltext, e.fehler) == (True, "radverkehr", False, None)
    assert (e.tokens_ein, e.tokens_aus) == (102, 84)
    assert e.kosten_usd == 0.04


def test_ohne_volltext_wird_gekennzeichnet():
    assert klassifiziere("Radweg X", "Vorlage OB", None, lauf=attrappe(ERFOLG)).ohne_volltext is True


def test_zwei_fehlversuche_ergeben_fehler_nicht_nein():
    attrappe_fehler = attrappe_fehler_mit(returncode=1)
    e = klassifiziere("X", "Vorlage OB", "Text", lauf=attrappe_fehler)
    assert e.mobilitaet is None and e.fehler is not None
    assert attrappe_fehler.aufrufe == 2


def test_fehlendes_structured_output_ist_fehler():
    lauf = attrappe({"is_error": False, "result": "nur Text", "usage": {}})
    e = klassifiziere("X", "Vorlage OB", "Text", lauf=lauf)
    assert e.mobilitaet is None and e.fehler is not None
    assert lauf.aufrufe == 2


def test_volltext_wird_auf_max_zeichen_gekuerzt():
    spion = attrappe(ERFOLG)
    klassifiziere("X", "Vorlage OB", "a" * 50000, lauf=spion)
    assert len(spion.eingabe) < config.MAX_ZEICHEN + 500


def test_json_liste_statt_objekt_ist_fehler_und_zweiter_versuch():
    lauf = attrappe([1, 2])
    e = klassifiziere("X", "Vorlage OB", "Text", lauf=lauf)
    assert e.mobilitaet is None and e.fehler == "kein JSON-Objekt"
    assert lauf.aufrufe == 2


def test_timeout_beendet_prozessbaum_und_meldet_timeout():
    import subprocess
    from ratsradar.klassifikation import starte

    class Prozess:
        pid = 4242
        returncode = None

        def communicate(self, input=None, timeout=None):
            if timeout is not None:
                raise subprocess.TimeoutExpired("claude", timeout)
            return ("", "")

    beendet = []
    try:
        starte(["claude"], input="x", cwd=".", timeout=1,
               popen=lambda *a, **kw: Prozess(), beende_baum=beendet.append)
    except subprocess.TimeoutExpired:
        pass
    else:
        raise AssertionError("TimeoutExpired erwartet")
    assert beendet == [4242]


def test_starte_gibt_ergebnis_wie_run_zurueck():
    from ratsradar.klassifikation import starte

    class Prozess:
        pid = 1
        returncode = 0

        def communicate(self, input=None, timeout=None):
            return ('{"a": 1}', "")

    r = starte(["claude"], input="x", cwd=".", timeout=1, popen=lambda *a, **kw: Prozess(),
               beende_baum=lambda pid: None)
    assert (r.returncode, r.stdout) == (0, '{"a": 1}')


def test_aufruf_ohne_bare_mit_schema():
    spion = attrappe(ERFOLG)
    klassifiziere("X", "Vorlage OB", "Text", lauf=spion)
    befehl = " ".join(spion.cmd) if isinstance(spion.cmd, list) else spion.cmd
    assert "--bare" not in befehl
    assert "--json-schema" in befehl and config.MODELL in befehl
