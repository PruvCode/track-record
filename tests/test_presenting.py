"""Presenting mode: it only changes what is shown, and says when answers are recorded."""

import argparse
import re

import pytest

from trackrecord import cli
from trackrecord.server import WEB


def script(name):
    return (WEB / f"{name}.js").read_text()


def test_the_page_says_when_answers_are_recorded():
    page = (WEB / "index.html").read_text()
    presenter = page[page.index('<div id="presenter"'):]
    assert 'id="scene-model"' in presenter[:presenter.index("</div>")]
    assert "Replaying recorded AI answers" in script("app")


def test_presenting_never_says_how_an_attack_ended():
    for outcome in ("Blocked", "Caught", "Not hired", "It worked", "50 to 20"):
        assert outcome not in script("present")


def test_presenting_controls_cannot_stop_or_remove_an_agent():
    commands = set(re.findall(r'command\("(\w+)"', script("present")))
    assert commands == {"goal"}


def test_the_dashboard_has_no_copy_of_the_score_rules():
    code = "".join(script(name) for name in ("app", "explain", "messages", "safety", "present"))
    for rule in (r"\bgood\s*\+\s*1\b", r"1\s*\+\s*\w*\.?good", r"0\.9\s*\*", r"score\s*[<>]=?\s*(40|75)\b"):
        assert not re.search(rule, code)


def options(**changes):
    return {"wanted": [], "brain": "live", **changes}


def test_other_models_need_the_live_model_an_agent_and_an_installed_model(monkeypatch):
    monkeypatch.setattr(cli, "installed_models", lambda: {"small:1b"})
    assert cli.choose_models(["author=small:1b"], "live") == {"author": "small:1b"}
    for wrong in (options(wanted=["author=small:1b"], brain="recorded"), options(wanted=["nobody=small:1b"]),
                  options(wanted=["author=missing:1b"])):
        with pytest.raises(SystemExit):
            cli.choose_models(**wrong)


def test_demo_mode_never_opens_an_old_history(monkeypatch):
    opened = []
    monkeypatch.setattr(cli, "Arena", lambda data, *a, **k: opened.append((data.name, k["demo"])) or (_ for _ in ()).throw(SystemExit))
    for demo in (True, False):
        with pytest.raises(SystemExit):
            cli.serve(argparse.Namespace(data=None, demo_mode=demo, brain="recorded", port=0, pace=0, experiment=[], model=[]))
    assert opened[0][0].startswith("show-") and opened[1] == ("live", False)
