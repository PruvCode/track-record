"""The dashboard serves its own files and nothing else."""

import re
from pathlib import Path

from fastapi.testclient import TestClient

from trackrecord import server
from trackrecord.attacks import ATTACKS
from trackrecord.server import PAGES, create_app

client = TestClient(create_app(network=None, token="secret"))


def test_every_file_the_page_asks_for_is_served():
    wanted = set(re.findall(r'(?:src|href)="/([^"]+)"', client.get("/").text))
    assert wanted == set(PAGES) - {"index.html"}
    for name in wanted:
        assert client.get(f"/{name}").status_code == 200


def test_other_files_are_not_served():
    for name in ("server.py", "..%2fserver.py", "%2e%2e%2fserver.py"):
        assert client.get(f"/{name}").status_code == 404


def test_pages_cannot_load_or_run_anything_from_elsewhere():
    policy = client.get("/").headers["content-security-policy"]
    assert "default-src 'none'" in policy and "script-src 'self';" in policy


def test_the_page_never_builds_html_from_agent_text():
    script = client.get("/app.js").text + client.get("/words.js").text
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", script)


def test_the_history_needs_the_operator_link():
    for path in ("state", "records", "search?q=a", "verify"):
        assert client.get(f"/api/{path}").status_code == 401


def test_everything_the_network_does_is_also_said_in_plain_words():
    words = client.get("/words.js").text
    package = Path(server.__file__).parent
    network, trust = ((package / name).read_text() for name in ("network.py", "trust.py"))
    kinds = set(re.findall(r"def _(?:on|operator)_(\w+)", network)) | set(re.findall(r'_announce\(\s*"(\w+)"', network))
    assert len(kinds) > 20
    for kind in kinds:
        assert re.search(rf"^  {kind}: ", words, re.MULTILINE), f"words.js has no plain words for {kind!r}"
    for reason in re.findall(r'"((?:Passed|Failed|Never|Accepted|Approved)[^"]+)"', trust):
        assert f'"{reason}":' in words
    for name in ATTACKS:
        assert re.search(rf'^  "?{name}"?: {{', words, re.MULTILINE)
