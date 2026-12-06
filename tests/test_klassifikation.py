import json
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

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


@pytest.mark.parametrize("antwort", [[1, 2], "text", 5, None])
def test_json_liste_statt_objekt_ist_fehler_und_zweiter_versuch(antwort):
    lauf = attrappe(antwort)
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
            if timeout is not None and not getattr(self, "getoetet", False):
                raise subprocess.TimeoutExpired("claude", timeout)
            return ("", "")

        def kill(self):
            self.getoetet = True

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


class HaengenderProzess:
    pid = 4242
    returncode = None

    def __init__(self):
        self.getoetet = False
        self.aufrufe = 0

    def communicate(self, input=None, timeout=None):
        self.aufrufe += 1
        self.timeouts = [*getattr(self, "timeouts", []), timeout]
        raise subprocess.TimeoutExpired("claude", timeout or 0)

    def kill(self):
        self.getoetet = True


def test_fehlschlag_beim_baumabbruch_ergibt_trotzdem_timeout_und_kill():
    from ratsradar.klassifikation import starte
    p = HaengenderProzess()

    def kaputt(pid):
        raise FileNotFoundError("taskkill")

    with pytest.raises(subprocess.TimeoutExpired):
        starte(["claude"], input="x", cwd=".", timeout=1, popen=lambda *a, **kw: p, beende_baum=kaputt)
    assert p.getoetet


def test_haengende_pipes_nach_abbruch_blockieren_nicht():
    from ratsradar.klassifikation import starte
    p = HaengenderProzess()
    with pytest.raises(subprocess.TimeoutExpired):
        starte(["claude"], input="x", cwd=".", timeout=1, popen=lambda *a, **kw: p, beende_baum=lambda pid: None)
    assert p.aufrufe == 2 and all(t is not None for t in p.timeouts)


def test_starte_ruft_popen_mit_pipes_utf8_und_cwd():
    from ratsradar.klassifikation import starte
    gesehen = {}

    class Prozess:
        pid = 1
        returncode = 0

        def communicate(self, input=None, timeout=None):
            gesehen["input"] = input
            return ("ok", "")

    def spion(cmd, **kw):
        gesehen.update(kw)
        return Prozess()

    starte(["claude"], input="äß€", cwd="ordner", timeout=5, popen=spion, beende_baum=lambda pid: None)
    assert gesehen["stdin"] == gesehen["stdout"] == gesehen["stderr"] == subprocess.PIPE
    assert gesehen["encoding"] == "utf-8" and gesehen["cwd"] == "ordner" and gesehen["input"] == "äß€"
    assert gesehen["shell"] is (sys.platform == "win32")
    assert gesehen["start_new_session"] is (sys.platform != "win32")


def test_strg_c_beendet_baum_und_fliegt_weiter():
    from ratsradar.klassifikation import starte
    beendet = []

    class Prozess:
        pid = 7
        returncode = None

        def communicate(self, input=None, timeout=None):
            if not beendet:
                raise KeyboardInterrupt
            return ("", "")

        def kill(self):
            pass

    with pytest.raises(KeyboardInterrupt):
        starte(["claude"], input="x", cwd=".", timeout=5, popen=lambda *a, **kw: Prozess(),
               beende_baum=beendet.append)
    assert beendet == [7]


def test_beendeter_prozess_wird_nicht_nochmals_abgebrochen():
    from ratsradar.klassifikation import starte
    beendet = []

    class Prozess:
        pid = 8
        returncode = 0

        def communicate(self, input=None, timeout=None):
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "x")

    with pytest.raises(UnicodeDecodeError):
        starte(["claude"], input="x", cwd=".", timeout=5, popen=lambda *a, **kw: Prozess(),
               beende_baum=beendet.append)
    assert beendet == []


def test_gescheiterter_baumabbruch_wird_gemeldet(capsys):
    from ratsradar.klassifikation import starte

    def kaputt(pid):
        raise OSError("verweigert")

    with pytest.raises(subprocess.TimeoutExpired):
        starte(["claude"], input="x", cwd=".", timeout=1, popen=lambda *a, **kw: HaengenderProzess(),
               beende_baum=kaputt)
    assert "4242" in capsys.readouterr().err


def test_klassifiziere_nutzt_ohne_lauf_den_baumabbruch(monkeypatch):
    from ratsradar import klassifikation
    aufrufe = []

    def falsch(cmd, *, input, cwd, timeout):
        aufrufe.append(timeout)
        return SimpleNamespace(returncode=0, stdout=json.dumps(ERFOLG), stderr="")

    monkeypatch.setattr(klassifikation, "starte", falsch)
    e = klassifikation.klassifiziere("X", "Vorlage OB", "Text")
    assert e.fehler is None and aufrufe == [300]


@pytest.mark.skipif(sys.platform != "win32", reason="Baumabbruch ueber taskkill")
def test_echter_enkelprozess_wird_beendet():
    from ratsradar.klassifikation import _beende_baum, starte
    enkel = "import time; time.sleep(40)"
    kind = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {enkel!r}])"
    t0 = time.time()
    with pytest.raises(subprocess.TimeoutExpired):
        starte([sys.executable, "-c", kind], input="", cwd=".", timeout=2, beende_baum=_beende_baum)
    # Ohne Baumabbruch griffe der Rueckfall (kill + communicate mit 10 s) erst nach rund 12 s.
    assert time.time() - t0 < 8


def test_aufruf_ohne_bare_mit_schema():
    spion = attrappe(ERFOLG)
    klassifiziere("X", "Vorlage OB", "Text", lauf=spion)
    befehl = " ".join(spion.cmd) if isinstance(spion.cmd, list) else spion.cmd
    assert "--bare" not in befehl
    assert "--json-schema" in befehl and config.MODELL in befehl
