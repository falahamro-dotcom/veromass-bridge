import importlib
import sys

import pytest

import updater


@pytest.fixture
def reload_updater(monkeypatch):
    yield lambda: importlib.reload(updater)
    monkeypatch.undo()
    importlib.reload(updater)


def _no_download(*a, **k):
    raise AssertionError("must not download")


def test_installed_app_reports_an_update_but_does_not_apply_it(monkeypatch, capsys):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(updater, "get_latest_release", lambda: ("v99.0.0", "https://x.invalid/z"))
    monkeypatch.setattr(updater.requests, "get", _no_download)
    monkeypatch.setattr(updater.os, "execv", _no_download)
    updater.apply_update_if_available()
    out = capsys.readouterr().out
    assert "v99.0.0" in out and "available" in out and "failed" not in out


def test_installed_app_says_nothing_when_current(monkeypatch, capsys):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(updater, "get_latest_release", lambda: ("v0.0.1", "https://x.invalid/z"))
    updater.apply_update_if_available()
    assert capsys.readouterr().out == ""


def test_source_checkout_still_applies_updates(monkeypatch, tmp_path):
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("root/", "")
        z.writestr("root/new.py", "x = 1")

    class R:
        content = buf.getvalue()

        def raise_for_status(self):
            pass

    restarts = []
    monkeypatch.setattr(updater, "BRIDGE_DIR", str(tmp_path))
    monkeypatch.setattr(updater, "get_latest_release", lambda: ("v99.0.0", "https://x.invalid/z"))
    monkeypatch.setattr(updater.requests, "get", lambda *a, **k: R())
    monkeypatch.setattr(updater.os, "execv", lambda *a: restarts.append(a))
    updater.apply_update_if_available()
    assert (tmp_path / "new.py").read_text() == "x = 1" and len(restarts) == 1


def test_repo_override_only_applies_to_a_source_checkout(monkeypatch, reload_updater):
    monkeypatch.setenv("VEROMASS_BRIDGE_REPO", "someone/else")
    assert reload_updater().REPO == "someone/else"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert reload_updater().REPO == "falahamro-dotcom/veromass-bridge"
