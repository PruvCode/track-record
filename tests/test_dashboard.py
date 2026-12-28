"""The dashboard serves its own three files and nothing else."""

import re

from fastapi.testclient import TestClient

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
    script = client.get("/app.js").text
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", script)


def test_the_history_needs_the_operator_link():
    for path in ("state", "records", "search?q=a", "verify"):
        assert client.get(f"/api/{path}").status_code == 401
