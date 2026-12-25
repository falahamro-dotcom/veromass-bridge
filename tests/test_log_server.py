import socket
import sys
import threading
import time
import types

import pytest
import requests

import log_server

APP = "https://app.veromass.com"
JOB = "aaaaaaaa-0000-4000-8000-000000000001"
WB = "cccccccc-0000-4000-8000-000000000003"
BODY = {"workbench_id": WB, "job_id": JOB}


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setattr(log_server, "PORT", 0)
    (tmp_path / JOB).mkdir()
    (tmp_path / JOB / "alignment_log.txt").write_text("line one\n", encoding="utf-8")
    launched = []

    def launch_job(workbench_id, job_id):
        launched.append((workbench_id, job_id))
        return {"workbench_name": "wb", "job_name": "job"}

    monkeypatch.setitem(sys.modules, "job_launch", types.SimpleNamespace(launch_job=launch_job))
    s = log_server.start_in_background(str(tmp_path))
    s.launched = launched
    s.url = f"http://127.0.0.1:{s.server_port}"
    yield s
    s.shutdown()
    s.server_close()


@pytest.mark.parametrize("origin", [APP, "http://localhost:5173"])
def test_the_web_app_can_use_every_route(server, origin):
    h = {"Origin": origin}
    pre = requests.options(server.url + "/launch", timeout=5, headers={
        **h, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
    assert pre.status_code == 204
    assert pre.headers["Access-Control-Allow-Headers"] == "Content-Type"
    health = requests.get(server.url + "/health", headers=h, timeout=5)
    log = requests.get(f"{server.url}/log/{JOB}", headers=h, timeout=5)
    launch = requests.post(server.url + "/launch", json=BODY, headers=h, timeout=5)
    assert health.json()["status"] == "ok"
    assert log.json() == {"lines": ["line one"]}
    assert launch.json() == {"status": "ok", "workbench_name": "wb", "job_name": "job"}
    assert server.launched == [(WB, JOB)]
    for r in (pre, health, log, launch):
        assert r.headers["Access-Control-Allow-Origin"] == origin


@pytest.mark.parametrize("origin", [
    "https://evil.example", "null", "https://app.veromass.com.evil.example", "http://app.veromass.com"])
def test_other_origins_are_refused(server, origin):
    h = {"Origin": origin}
    for r in (requests.post(server.url + "/launch", json=BODY, headers=h, timeout=5),
              requests.get(server.url + "/health", headers=h, timeout=5),
              requests.get(f"{server.url}/log/{JOB}", headers=h, timeout=5),
              requests.options(server.url + "/launch", headers=h, timeout=5)):
        assert r.status_code == 403
        assert "Access-Control-Allow-Origin" not in r.headers
        assert "line one" not in r.text
    assert server.launched == []


def test_launch_needs_an_origin_but_opening_health_does_not(server):
    assert requests.post(server.url + "/launch", json=BODY, timeout=5).status_code == 403
    assert server.launched == []
    assert requests.get(server.url + "/health", timeout=5).status_code == 200


def test_other_host_names_are_refused(server):
    h = {"Origin": APP, "Host": f"evil.example:{server.server_port}"}
    assert requests.get(server.url + "/health", headers=h, timeout=5).status_code == 403
    assert requests.post(server.url + "/launch", json=BODY, headers=h, timeout=5).status_code == 403
    assert server.launched == []


def test_a_stalled_client_does_not_block_others(server):
    stalled = socket.create_connection(("127.0.0.1", server.server_port), timeout=5)
    try:
        stalled.sendall(b"POST /launch HTTP/1.1\r\n")
        time.sleep(0.3)
        assert requests.get(server.url + "/health", timeout=3).status_code == 200
    finally:
        stalled.close()


def test_launches_run_one_at_a_time_while_health_still_answers(server, monkeypatch):
    running, overlaps, gate = [], [], threading.Event()

    def slow(workbench_id, job_id):
        overlaps.append(len(running))
        running.append(1)
        gate.wait(5)
        running.pop()
        return {}

    monkeypatch.setattr(sys.modules["job_launch"], "launch_job", slow)
    threads = [threading.Thread(target=requests.post, args=(server.url + "/launch",),
                                kwargs=dict(json=BODY, headers={"Origin": APP}, timeout=10))
               for _ in range(2)]
    for t in threads:
        t.start()
    time.sleep(0.5)
    assert requests.get(server.url + "/health", timeout=3).status_code == 200
    gate.set()
    for t in threads:
        t.join(10)
    assert overlaps == [0, 0]


@pytest.mark.parametrize("length", ["-1", str(10**9)])
def test_body_size_is_limited(server, length):
    with socket.create_connection(("127.0.0.1", server.server_port), timeout=5) as c:
        c.sendall((f"POST /launch HTTP/1.1\r\nHost: 127.0.0.1:{server.server_port}\r\n"
                   f"Origin: {APP}\r\nContent-Length: {length}\r\n\r\n").encode())
        assert b" 413 " in c.recv(4096).split(b"\r\n")[0]
    assert server.launched == []
