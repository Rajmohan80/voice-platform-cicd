"""Voice platform ops agent, v2.

Receives Webex messages (webhook), answers with Groq, and can READ the
Webex Contact Center sandbox. It cannot change anything. Standard library only.
"""
import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WEBEX_API = "https://webexapis.com/v1"
WXCC_API = os.environ.get("WXCC_API_BASE", "https://api.wxcc-us1.cisco.com")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
UA = "voice-platform-agent/2.0"

SYSTEM_PROMPT = (
    "You are the voice platform ops assistant for a Webex Contact Center sandbox. "
    "You can read configuration. You cannot change anything: changes will be "
    "proposed as pull requests that a human approves. Be short and clear. "
    "If data is provided, answer only from that data."
)

_token_cache = {"value": None, "expires": 0.0}


def env(name):
    return os.environ.get(name, "").strip()


def http_json(method, url, headers=None, body=None, form=None, timeout=20):
    """Tiny HTTP helper. body = dict sent as JSON, form = dict sent as form data."""
    data = None
    hdrs = {"User-Agent": UA}
    hdrs.update(headers or {})
    if body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        detail = err.read()[:300].decode("utf-8", "replace")
        raise RuntimeError(f"{method} {urllib.parse.urlparse(url).netloc} -> HTTP {err.code}: {detail}")


def valid_signature(raw_body, header_value, secret):
    """Webex signs the raw body with HMAC-SHA1 using our webhook secret."""
    if not header_value or not secret:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha1).hexdigest()
    return hmac.compare_digest(expected, header_value.strip().lower())


def webex_access_token():
    """Exchange the stored refresh token for a short-lived access token (cached)."""
    if _token_cache["value"] and time.time() < _token_cache["expires"] - 60:
        return _token_cache["value"]
    out = http_json("POST", f"{WEBEX_API}/access_token", form={
        "grant_type": "refresh_token",
        "client_id": env("WEBEX_CLIENT_ID"),
        "client_secret": env("WEBEX_CLIENT_SECRET"),
        "refresh_token": env("WEBEX_REFRESH_TOKEN"),
    })
    _token_cache["value"] = out["access_token"]
    _token_cache["expires"] = time.time() + int(out.get("expires_in", 3600))
    return _token_cache["value"]


def list_queues():
    """READ-ONLY: names of the contact service queues in the sandbox."""
    org = env("WXCC_ORG_ID").strip()
    url = f"{WXCC_API}/organization/{org}/contact-service-queue?page=0&pageSize=50"
    out = http_json("GET", url, headers={"Authorization": f"Bearer {webex_access_token()}"})
    items = out.get("data", []) if isinstance(out, dict) else out
    return sorted(str(q.get("name", "?")) for q in items)


def ask_groq(question, data_text=None):
    user = question if not data_text else f"Data:\n{data_text}\n\nQuestion: {question}"
    out = http_json("POST", GROQ_URL,
                    headers={"Authorization": f"Bearer {env('GROQ_API_KEY')}"},
                    body={"model": GROQ_MODEL, "temperature": 0.2,
                          "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                                       {"role": "user", "content": user}]})
    return out["choices"][0]["message"]["content"].strip()


def classify(text):
    t = text.lower()
    if "queue" in t and any(w in t for w in ("list", "show", "what", "which", "how many", "all")):
        return "read_queues"
    return "chat"


def audit(user, intent, outcome):
    """Best effort audit record in Firestore. Never blocks the reply."""
    try:
        meta = {"Metadata-Flavor": "Google"}
        base = "http://metadata.google.internal/computeMetadata/v1/"
        project = urllib.request.urlopen(
            urllib.request.Request(base + "project/project-id", headers=meta), timeout=3).read().decode()
        token = http_json("GET", base + "instance/service-accounts/default/token", headers=meta, timeout=3)["access_token"]
        doc = {"fields": {
            "time": {"timestampValue": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")},
            "user": {"stringValue": user},
            "intent": {"stringValue": intent},
            "outcome": {"stringValue": outcome},
            "permission_level": {"stringValue": "read"},
        }}
        http_json("POST", f"https://firestore.googleapis.com/v1/projects/{project}/databases/(default)/documents/audit",
                  headers={"Authorization": f"Bearer {token}"}, body=doc, timeout=5)
    except Exception as exc:  # audit must never break the reply
        print("audit failed:", type(exc).__name__, exc)


def reply(room_id, markdown):
    http_json("POST", f"{WEBEX_API}/messages",
              headers={"Authorization": f"Bearer {env('WEBEX_BOT_TOKEN')}"},
              body={"roomId": room_id, "markdown": markdown[:3500]})


def handle_message(data):
    """Process one Webex 'message created' event."""
    sender = data.get("personEmail", "")
    if sender.endswith("@webex.bot"):
        return  # never answer ourselves
    room_id = data["roomId"]
    msg = http_json("GET", f"{WEBEX_API}/messages/{data['id']}",
                    headers={"Authorization": f"Bearer {env('WEBEX_BOT_TOKEN')}"})
    text = (msg.get("text") or "").strip()
    intent = classify(text)
    try:
        if intent == "read_queues":
            names = list_queues()
            listing = "\n".join(f"- {n}" for n in names) or "(no queues found)"
            try:
                answer = ask_groq(text, f"Queues ({len(names)}):\n{listing}")
            except Exception as exc:
                print("groq failed:", exc)
                answer = f"Queues ({len(names)}):\n{listing}"
        else:
            answer = ask_groq(text)
        outcome = "ok"
    except Exception as exc:
        print("request failed:", exc)
        answer = f"Sorry, that failed ({type(exc).__name__}). The details are in the service log."
        outcome = "error"
    reply(room_id, answer)
    audit(sender, intent, outcome)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok", "service": "voice-platform-agent", "version": "2"})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/webex":
            return self._send(404, {"error": "not found"})
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if not valid_signature(raw, self.headers.get("X-Spark-Signature"), env("WEBHOOK_SECRET")):
            return self._send(401, {"error": "bad signature"})
        try:
            event = json.loads(raw)
            if event.get("resource") == "messages" and event.get("event") == "created":
                handle_message(event["data"])
        except Exception as exc:
            print("handler error:", type(exc).__name__, exc)
        self._send(200, {"ok": True})  # always 200 so Webex does not retry


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
