"""Themenklasse Mobilitaet je Vorlage ueber `claude -p` mit festem JSON-Schema.

Ein Aufruf je Vorlage. Titel und Volltext gehen ueber stdin, nie als Argument.
"""
import hashlib
import json
import subprocess
import sys
import time
from dataclasses import dataclass

from . import config

SCHEMA = {
    "type": "object",
    "properties": {
        "mobilitaet": {"type": "boolean"},
        "unterthema": {"type": "string", "enum": [*config.UNTERTHEMEN, "keines"]},
    },
    "required": ["mobilitaet", "unterthema"],
    "additionalProperties": False,
}

def systemtext_aus_codebuch(pfad=config.WURZEL / "codebuch.md") -> str:
    """Ganzes Codebuch als eine Zeile. Die Referenz-Labels entstanden mit diesem Text ohne HINWEISE (Fassung 1)."""
    zeilen = []
    for z in pfad.read_text(encoding="utf-8").splitlines():
        z = z.strip().lstrip("#").strip()
        if z:
            zeilen.append(z if z.endswith((".", ":", "?")) else z + ".")
    codebuch = " ".join(zeilen).replace('"', "'").replace("%", " Prozent")
    return ("Du klassifizierst Vorlagen des Dresdner Stadtrats nach dem folgenden Codebuch. "
            "Antworte ausschliesslich im vorgegebenen Schema. Bei mobilitaet false ist unterthema keines. "
            + codebuch + HINWEISE)


# Entwicklungsrunde (daten/entwicklung.md): Hinweise zur Anwendung des Codebuchs, keine neue Regel.
# Fassung 2: Verfahrensform zaehlt nicht, nur der Gegenstand (4 Fehlfaelle in Fassung 1 waren Vergabe,
# Foerderung, Widerspruch und Konzept mit Verkehrsgegenstand).
HINWEISE = (" Hinweis zur Anwendung: Massgeblich ist der Gegenstand, nicht die Verfahrensart. Auch eine Vergabe, "
            "eine Foerderung, ein Widerspruch, ein Konzept oder eine Finanzierung ist Mobilitaet, wenn ihr Gegenstand "
            "eine Verkehrsanlage, ein Verkehrsangebot, Verkehrsmaterial oder Verkehrssicherheit ist.")

SYSTEM = systemtext_aus_codebuch()

PROMPT_FASSUNG = hashlib.sha256((SYSTEM + json.dumps(SCHEMA, sort_keys=True)).encode("utf-8")).hexdigest()[:12]

VERSUCHE = 2


@dataclass
class Ergebnis:
    mobilitaet: bool | None
    unterthema: str | None
    ohne_volltext: bool
    fehler: str | None
    sekunden: float
    tokens_ein: int
    tokens_aus: int
    kosten_usd: float


def _pruefe_argument(text: str) -> str:
    # claude ist unter Windows ein .CMD-Shim: Argumente laufen durch cmd.exe.
    if any(z in text for z in ('"', "%", "\n", "\r")):
        raise ValueError("Systemtext muss einzeilig sein und darf weder \" noch % enthalten")
    return text


def befehl(system: str = SYSTEM, modell: str = config.MODELL, effort: str | None = None) -> list[str]:
    zusatz = ["--effort", effort] if effort else []
    return [
        "claude", "-p",
        "--model", modell, *zusatz,
        "--setting-sources", "",
        "--strict-mcp-config",
        "--tools", "",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--system-prompt", _pruefe_argument(system),
        "--output-format", "json",
        "--json-schema", json.dumps(SCHEMA),
    ]


def eingabe(titel: str, vorlagentyp: str, volltext: str | None) -> str:
    teile = [f"Vorlagentyp: {vorlagentyp}", f"Titel: {titel}"]
    if volltext:
        teile.append("Volltext (gekuerzt):\n" + volltext[: config.MAX_ZEICHEN])
    else:
        teile.append("Volltext: keiner vorhanden, entscheide nur aus Titel und Vorlagentyp.")
    return "\n".join(teile)


def _tokens(usage: dict) -> tuple[int, int]:
    ein = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    return ein, int(usage.get("output_tokens") or 0)


def _beende_baum(pid: int) -> None:
    # Unter Windows laeuft claude ueber cmd.exe (shell=True); kill() traefe nur cmd.exe, nicht node.
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, timeout=15)
    else:
        import os
        import signal
        os.killpg(pid, signal.SIGKILL)  # start_new_session: Gruppen-ID = pid


def _abbrechen(p, beende_baum) -> None:
    """Baum beenden; scheitert das, wenigstens den direkten Prozess. Nie die Ursache ueberdecken."""
    if p.returncode is not None:  # schon beendet: keine pid treffen, die inzwischen ein anderer Prozess hat
        return
    try:
        beende_baum(p.pid)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"Baumabbruch gescheitert, pid {p.pid}: {e}", file=sys.stderr, flush=True)
    try:
        p.kill()
    except OSError:
        pass
    try:
        p.communicate(timeout=10)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        print(f"Prozess {p.pid} nach Abbruch nicht beendet, Ausgabe verworfen", file=sys.stderr, flush=True)


def starte(cmd, *, input: str, cwd: str, timeout: float, popen=subprocess.Popen,
           beende_baum=_beende_baum) -> subprocess.CompletedProcess:
    """Wie subprocess.run, beendet bei Zeitueberschreitung und Abbruch aber den ganzen Prozessbaum."""
    win = sys.platform == "win32"
    p = popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
              encoding="utf-8", cwd=cwd, shell=win, start_new_session=not win)
    try:
        out, err = p.communicate(input=input, timeout=timeout)
    except BaseException:  # Timeout, aber auch Strg+C: das Kind laeuft sonst in eigener Sitzung weiter
        _abbrechen(p, beende_baum)
        raise
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


def _lauf_standard(cmd, *, input, cwd, timeout):
    return starte(cmd, input=input, cwd=cwd, timeout=timeout)


def klassifiziere(titel: str, vorlagentyp: str, volltext: str | None, *, lauf=_lauf_standard,
                  system: str = SYSTEM, modell: str = config.MODELL, effort: str | None = None) -> Ergebnis:
    ohne = not volltext
    cmd = befehl(system, modell, effort)
    text = eingabe(titel, vorlagentyp, volltext)
    config.DATEN.joinpath("leer").mkdir(parents=True, exist_ok=True)
    fehler = None
    sekunden = 0.0
    ein = aus = 0
    kosten = 0.0
    for _ in range(VERSUCHE):
        t0 = time.time()
        try:
            r = lauf(cmd, input=text, cwd=str(config.DATEN / "leer"), timeout=300)
        except subprocess.TimeoutExpired:
            sekunden += time.time() - t0
            fehler = "timeout"
            continue
        sekunden += time.time() - t0
        if r.returncode != 0:
            fehler = f"exit {r.returncode}"
            continue
        try:
            out = json.loads(r.stdout)
        except json.JSONDecodeError:
            fehler = "kein JSON"
            continue
        if not isinstance(out, dict):
            fehler = "kein JSON-Objekt"
            continue
        e, a = _tokens(out.get("usage") or {})
        ein, aus, kosten = ein + e, aus + a, kosten + float(out.get("total_cost_usd") or 0)
        so = out.get("structured_output")
        if out.get("is_error") or not isinstance(so, dict) or not isinstance(so.get("mobilitaet"), bool):
            fehler = "kein structured_output"
            continue
        unterthema = so.get("unterthema")
        if unterthema not in (*config.UNTERTHEMEN, "keines"):
            fehler = "unterthema ausserhalb der Liste"
            continue
        return Ergebnis(so["mobilitaet"], unterthema, ohne, None, round(sekunden, 2), ein, aus, kosten)
    return Ergebnis(None, None, ohne, fehler, round(sekunden, 2), ein, aus, kosten)
