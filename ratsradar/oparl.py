"""HTTP-Zugriff auf die OParl-Schnittstelle Dresden: hoeflich, mit Wiederholung, nur ein Host."""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Iterator

from . import config

UA = {"User-Agent": "ratsradar/0.1 (Portfolio-Auswertung, langsamer Abruf)"}
VERSUCHE = 3


class OparlGesperrt(RuntimeError):
    """Dreimal in Folge 429 oder 5xx: Stopp-Regel 1."""


class AdresseAbgelehnt(ValueError):
    """Die Sperre hat die Adresse abgelehnt; kein Netzfehler, ein neuer Versuch aendert nichts."""


# Wortgrenze nur gegen Buchstaben: person1 und persons2 sind gesperrt, Personal und Personen nicht.
GESPERRT = re.compile(r"(?<![a-z])(persons?|memberships?|peoples?)(?![a-z])")
# Positivlisten nach dem vollstaendigen Dekodieren. Gegenprobe 06.12.2026: alle 18.132 gespeicherten
# PDF-Adressen und alle 8.475 next-Links (nur ?page=) bestehen sie. Jedes andere Zeichen ist Ablehnung,
# bewusst auch / , und Leerzeichen in der Abfrage sowie Leerzeichen, Klammern und Umlaute im Pfad:
# die Sperre schliesst lieber eine kuenftige Adresse aus, als eine Umgehung durchzulassen.
PFAD_ZEICHEN = re.compile(r"[A-Za-z0-9/_.\-~]*")
QUERY_ZEICHEN = re.compile(r"[A-Za-z0-9=&_.\-:+~]*")


def _voll_dekodiert(s: str) -> str:
    for _ in range(3):
        neu = urllib.parse.unquote(s)
        if neu == s:
            return s
        s = neu
    raise ValueError("Adresse mehrfach kodiert")


def pruefe_url(url) -> str:
    """Einzige Sperre fuer jede Netzadresse: erste Adresse, jede Weiterleitung, jede PDF-Adresse."""
    if not isinstance(url, str):
        raise AdresseAbgelehnt(f"Adresse ist keine Zeichenkette: {type(url).__name__}")
    try:
        return _pruefe(url)
    except AdresseAbgelehnt:
        raise
    except ValueError as e:  # auch ValueError aus urlsplit oder .port bei kaputtem Port
        raise AdresseAbgelehnt(str(e)) from None


def _pruefe(url: str) -> str:
    if any(ord(z) <= 0x20 or ord(z) == 0x7F for z in url):
        raise ValueError("Adresse mit Leerraum oder Steuerzeichen")
    teile = urllib.parse.urlsplit(url)
    erlaubte_ports = (None, 443)
    if teile.scheme == "http":
        teile = teile._replace(scheme="https")
        erlaubte_ports = (None, 80)
    if teile.scheme != "https":
        raise ValueError(f"nur https erlaubt, nicht {teile.scheme or 'ohne Schema'}")
    if teile.hostname != config.OPARL_HOST:
        raise ValueError(f"nur {config.OPARL_HOST} erlaubt, nicht {teile.hostname}")
    if teile.username is not None or teile.password is not None:
        raise ValueError("Adresse mit Benutzerangabe wird nie abgerufen")
    if teile.port not in erlaubte_ports:  # .port wirft selbst ValueError bei kaputtem Port
        raise ValueError(f"nur Standard-Port, nicht {teile.port}")
    pfad, query = _voll_dekodiert(teile.path), _voll_dekodiert(teile.query)
    if not PFAD_ZEICHEN.fullmatch(pfad) or not QUERY_ZEICHEN.fullmatch(query):
        raise ValueError("Adresse mit unzulaessigem Zeichen im Pfad oder in der Abfrage")
    for teil in (pfad, query):
        treffer = GESPERRT.search(teil.lower())
        if treffer:
            raise ValueError(f"Endpunkt {treffer.group(1)} wird nie abgerufen")
    # Fragment faellt weg: die zurueckgegebene Adresse ist genau die gesendete
    return urllib.parse.urlunsplit(teile._replace(netloc=config.OPARL_HOST, fragment=""))


class NurOparlUmleitung(urllib.request.HTTPRedirectHandler):
    """Folgt einer Weiterleitung nur, wenn das Ziel dieselbe Pruefung besteht wie jede erste Adresse."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            newurl = pruefe_url(newurl)
        except ValueError as e:
            # bewusst einfaches ValueError (Kennzeichen abruf_ValueError, neuer Versuch im naechsten Lauf):
            # das Umleitungsziel bestimmt der Server und kann sich aendern, die erste Adresse war zulaessig
            raise ValueError(f"Umleitung abgelehnt: {e}") from None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


oeffne = urllib.request.build_opener(NurOparlUmleitung).open


def hole_json(url: str, *, oeffne=oeffne, pause_s: float = 1.0) -> dict:
    url = pruefe_url(url)
    letzter = None
    for versuch in range(VERSUCHE):
        time.sleep(pause_s)
        req = urllib.request.Request(url, headers=UA)
        try:
            with oeffne(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500:
                raise
            letzter = e.code
        except (urllib.error.URLError, TimeoutError) as e:
            letzter = type(e).__name__
        time.sleep(pause_s * 10 * (versuch + 1))
    raise OparlGesperrt(f"{url}: {VERSUCHE} Fehlversuche in Folge, zuletzt {letzter}")


def seiten(start_url: str, *, ab_url: str | None = None, hole=hole_json) -> Iterator[tuple[str, dict]]:
    url = ab_url or start_url
    while url:
        seite = hole(url)
        yield url, seite
        url = (seite.get("links") or {}).get("next")
