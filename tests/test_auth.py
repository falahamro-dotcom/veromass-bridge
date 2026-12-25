import threading
import time

import requests

import auth


def test_wrong_state_is_rejected_without_ending_the_sign_in():
    server = auth._CallbackServer()
    t = threading.Thread(target=auth._serve_until_done, args=(server, time.time() + 20), daemon=True)
    t.start()
    tokens = {"access_token": "a", "refresh_token": "r"}
    try:
        for bad in ({**tokens, "state": "wrong"}, {}, []):
            assert requests.post(server.redirect_uri, json=bad, timeout=5).status_code == 400
        assert server.result is None and server.error is None
        ok = requests.post(server.redirect_uri, json={**tokens, "state": server.state}, timeout=5)
        assert ok.status_code == 200
        t.join(5)
        assert server.result["access_token"] == "a"
    finally:
        server.server_close()
