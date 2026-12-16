"""Glue between the web page and the console: the page sends text, and gets JSON back."""
import json
from console import Console

con = Console("en")


def state():
    return json.dumps({"ui": con.ui, "user": con.user, "lang": con.lang,
                       "langs": {code: ui["language"] for code, ui in con.langs.items()},
                       "files": con.example_files()})


def startup():
    return json.dumps(con.restart())


def enter(text):
    return json.dumps(con.enter(text))
