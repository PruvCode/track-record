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
    code = "".join(script(name) for name in ("app", "stage", "story", "explain", "safety", "present"))
    for rule in (r"\bgood\s*\+\s*1\b", r"1\s*\+\s*\w*\.?good", r"0\.9\s*\*", r"score\s*[<>]=?\s*(40|75)\b"):
        assert not re.search(rule, code)


def test_the_stage_only_acts_out_real_kinds_of_event_and_never_writes_html():
    from trackrecord.network import Network
    code = script("stage")
    acts = re.findall(r"^  (\w+): async", code[code.index("const ACTS"):code.index("const TAKES")], re.MULTILINE)
    handled = {name.removeprefix("_on_").removeprefix("on_") for name in dir(Network)} | set(re.findall(r'"(\w+)"', (WEB.parent / "network.py").read_text()))
    assert len(acts) > 8 and set(acts) <= handled
    assert "innerHTML" not in code + script("story")


def test_every_trick_has_a_caption():
    words = script("words")
    tries, steps = (re.findall(rf"^    {name}: \[(.*?)\],?$", words, re.MULTILINE | re.DOTALL) for name in ("tries", "steps"))
    count = [len(re.findall(r'"(?:[^"\\]|\\.)*"', one)) for one in tries]
    assert count == [3, 6, 6, 6] == [len(re.findall(r'"(?:[^"\\]|\\.)*"', one)) for one in steps]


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
    monkeypatch.setattr(cli, "Arena", lambda data, *a, **k: opened.append((data.name, k["pace"])) or (_ for _ in ()).throw(SystemExit))
    for demo in (True, False):
        with pytest.raises(SystemExit):
            cli.serve(argparse.Namespace(data=None, demo_mode=demo, brain="recorded", port=0, pace=0, experiment=[], model=[]))
    assert opened[0][0].startswith("show-") and opened[0][1] > 0 and opened[1] == ("live", 0)
