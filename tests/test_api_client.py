import pytest

import api_client
import watch


class _Resp:
    ok = False
    text = ""

    def __init__(self, status, detail):
        self.status_code, self._detail = status, detail

    def json(self):
        return {"detail": self._detail}


def _error(status, detail):
    with pytest.raises(RuntimeError) as e:
        api_client._raise_for_detail(_Resp(status, detail))
    return e.value


def test_auth_error_is_decided_by_status_code():
    expired = _error(401, "Signature has expired")
    assert str(expired) == "401: Signature has expired"
    assert watch._looks_like_auth_error(expired)
    assert not watch._looks_like_auth_error(_error(422, "Feature_000401 has no m/z"))
    assert not watch._looks_like_auth_error(ValueError("aligned_features.xlsx has 401 sample(s)"))


def test_every_request_has_a_timeout(monkeypatch):
    import auth

    seen = {}

    class Ok:
        ok, status_code = True, 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"access_token": "a"}

    def fake(url, **kw):
        seen[url.rsplit("/", 1)[-1].split("?")[0]] = kw.get("timeout")
        return Ok()

    monkeypatch.setattr(api_client.requests, "get", fake)
    monkeypatch.setattr(api_client.requests, "post", fake)
    monkeypatch.setattr(auth, "_save_token", lambda d: None)

    api_client.get_job("job1", "t")
    api_client.get_workbench("wb1", "t")
    api_client.list_workbenches("t")
    api_client.list_jobs_for_workbench("wb1", "t")
    auth._refresh("r")
    api_client.commit_job("job1", "p", {"features": []}, "t")

    assert set(seen) == {"job1", "wb1", "workbenches", "jobs", "token", "commit"}
    assert all(seen.values())
    assert seen["commit"] >= 300
