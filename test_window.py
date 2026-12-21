"""Self-check of the window's server, without Edge and without the model: who may talk to it, and that answers
and stop reach the loop.

    python test_window.py
"""

import http.client
import json
import threading
import time

import window as w

got = []


def fake_loop(args, folder, stop):
    w.sp.tell({"kind": "plan", "steps": ["a"]})
    got.append(w.sp.ask(""))
    stop.wait(5)
    got.append("stopped" if stop.is_set() else "not stopped")


w.sp.loop = fake_loop
server = w.http.server.ThreadingHTTPServer(("127.0.0.1", 0), w.Handler)
w.state["host"] = f"127.0.0.1:{server.server_port}"
threading.Thread(target=server.serve_forever, daemon=True).start()
T = f"/{w.TOKEN}/"


def req(method, path, body=None, host=None, kind="application/json"):
    c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    headers = {"Host": host or w.state["host"]}
    if body is not None:
        headers["Content-Type"] = kind
    c.request(method, path, json.dumps(body) if body is not None else None, headers)
    r = c.getresponse()
    return r.status, r.read().decode()


assert req("GET", T)[0] == 200, "the page with the secret"
assert req("GET", "/")[0] == 404, "no secret"
assert req("GET", "/abc/")[0] == 404, "wrong secret"
assert req("GET", T, host=f"evil.example:{server.server_port}")[0] == 404, "another host name (DNS rebinding)"
assert req("POST", "/run", {"request": "x"})[0] == 404, "run without the secret"
assert req("POST", T + "run", {"request": "x"}, kind="text/plain")[0] == 404, "a plain form post from another page"
assert req("POST", T + "run", {"request": "  "})[0] == 409, "empty request"
assert req("POST", T + "run", {"request": "do it"})[0] == 200
assert req("POST", T + "run", {"request": "again"})[0] == 409, "a second run while busy"
time.sleep(0.5)
assert req("GET", T + "events?since=abc")[0] == 200, "a bad number must not break the server"
assert req("POST", T + "answer", "[1]")[0] == 400, "an answer that is not an object"
req("POST", T + "answer", {"answer": "", "id": 0})  # an old question's button, e.g. after reloading the page
time.sleep(0.5)
assert got == [], "an answer to an old question was taken"
req("POST", T + "answer", {"answer": "", "id": 1})
time.sleep(0.3)
req("POST", T + "stop", {})
time.sleep(1)
assert got == ["", "stopped"], got
assert not w.state["busy"]
events = json.loads(req("GET", T + "events?since=0")[1])["events"]
assert [e["kind"] for e in events] == ["thinking", "plan", "ask", "idle"], events
server.shutdown()
print("OK: only the window may talk to it; answers and stop reach the loop")
