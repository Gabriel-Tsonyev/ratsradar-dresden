"""Zeigt nur Schluessel und Typen einer OParl-Seite, keine Werte (keine Titel, keine Namen).

Aufruf: python -I -X utf8 werkzeug/struktur.py <seite.json>
"""
import json
import sys


def form(v, tiefe=0):
    if isinstance(v, dict):
        return {k: form(x, tiefe + 1) for k, x in v.items()} if tiefe < 4 else "dict"
    if isinstance(v, list):
        return [form(v[0], tiefe + 1)] if v else []
    return type(v).__name__


seite = json.load(open(sys.argv[1], encoding="utf-8"))
print("top:", sorted(seite))
print("pagination:", seite.get("pagination"))
print("links:", sorted((seite.get("links") or {})))
print(json.dumps(form(seite["data"][0]), indent=1, ensure_ascii=False))
