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
