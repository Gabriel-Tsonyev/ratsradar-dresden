"""HTTP-Zugriff auf die OParl-Schnittstelle Dresden: hoeflich, mit Wiederholung, nur ein Host."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Iterator

from . import config

UA = {"User-Agent": "ratsradar/0.1 (Portfolio-Auswertung, langsamer Abruf)"}
VERSUCHE = 3
GESPERRTE_PFADE = ("person", "membership")


class OparlGesperrt(RuntimeError):
    """Dreimal in Folge 429 oder 5xx: Stopp-Regel 1."""


def _pruefe_url(url: str) -> str:
    teile = urllib.parse.urlsplit(url)
    if teile.scheme == "http":
        teile = teile._replace(scheme="https")
    if teile.scheme != "https":
        raise ValueError(f"nur https erlaubt, nicht {teile.scheme or 'ohne Schema'}")
    if teile.hostname != config.OPARL_HOST:
        raise ValueError(f"nur {config.OPARL_HOST} erlaubt, nicht {teile.hostname}")
    if teile.username is not None or teile.password is not None:
        raise ValueError("Adresse mit Benutzerangabe wird nie abgerufen")
    if teile.port not in (None, 443):
        raise ValueError(f"nur Standard-Port, nicht {teile.port}")
    for roh in teile.path.split("/"):
        segment = urllib.parse.unquote(roh).lower()
        stamm = segment.split(".", 1)[0]
        if stamm.rstrip("s") in GESPERRTE_PFADE or stamm == "people":
            raise ValueError(f"Endpunkt {segment} wird nie abgerufen")
    return urllib.parse.urlunsplit(teile)


class NurOparlUmleitung(urllib.request.HTTPRedirectHandler):
    """Folgt einer Weiterleitung nur, wenn das Ziel dieselbe Pruefung besteht wie jede erste Adresse."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            newurl = _pruefe_url(newurl)
        except ValueError as e:
            raise ValueError(f"Umleitung abgelehnt: {e}") from None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


oeffne = urllib.request.build_opener(NurOparlUmleitung).open


def hole_json(url: str, *, oeffne=oeffne, pause_s: float = 1.0) -> dict:
    url = _pruefe_url(url)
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
