"""Your The Light Engine account: GitHub sign-in, the session token, and calls to the data API.

Sign-in uses GitHub's device flow: `login` shows a short code, you enter it at github.com/login/device, and
`login --wait` collects the result. The API never sees your GitHub password, and it keeps no GitHub token. What
it gives back is its own session token, saved in ~/.kstock/account.json (readable only by you) and never printed.
"""

import json
import os
import time
import urllib.error
import urllib.request

from . import __version__, config, http

API = "https://kstock-api.thelightengine.workers.dev"
UA = f"kstock/{__version__} (+https://github.com/thelightengine/kstock-radar)"


class LoginRequired(Exception):
    pass


class ApiError(Exception):
    pass


class LimitReached(Exception):
    def __init__(self, message, upgrade_url=None):
        super().__init__(message)
        self.upgrade_url = upgrade_url


def base():
    return (os.environ.get("KSTOCK_API") or API).rstrip("/")


def _file():
    return config.home() / "account.json"


def _pending_file():
    return config.home() / "login-pending.json"


def _write_private(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    path.chmod(0o600)


def saved():
    """{'token', 'login', 'account_id'} or None."""
    path = _file()
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None
    return data if str(data.get("token", "")).startswith("tle_") else None


def token():
    acct = saved()
    if not acct:
        raise LoginRequired("로그인이 필요합니다. GitHub 계정으로 로그인해 주세요 (명령: login).")
    return acct["token"]


def call(method, path, body=None, auth=False, timeout=30):
    """(status, json) from the API. HTTP errors come back as a status, not an exception."""
    headers = {"User-Agent": UA, "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if auth:
        headers["Authorization"] = f"Bearer {token()}"
    req = urllib.request.Request(base() + path, data=data, headers=headers, method=method)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            if e.code in (500, 502, 503, 504) and attempt < 2 and method == "GET":
                time.sleep(3 * (attempt + 1))
                continue
            try:
                payload = json.loads(e.read() or b"{}")
            except ValueError:
                payload = {}
            return e.code, payload
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt < 2:
                time.sleep(2)
                continue
            raise http.FetchError(f"{base().split('/')[2]}: {e}") from None
    raise http.FetchError("응답이 없습니다")


def get(path):
    """GET a signed-in endpoint and turn the API's refusals into exceptions with its own Korean message."""
    status, data = call("GET", path, auth=True)
    if status == 200:
        return data
    msg = data.get("message") or data.get("error") or f"HTTP {status}"
    if status == 401:
        _file().unlink(missing_ok=True)                 # the server no longer knows this token
        raise LoginRequired(msg)
    if status == 402:
        raise LimitReached(msg, data.get("upgrade_url"))
    raise ApiError(msg)


# --------------------------------------------------------------------------- sign-in

def login_start():
    """Ask for a device code; returns the lines to show the user."""
    status, d = call("POST", "/v1/auth/device")
    if status != 200 or not d.get("device_code"):
        raise ApiError(d.get("message") or "GitHub 로그인을 시작하지 못했습니다. 잠시 후 다시 시도해 주세요.")
    _write_private(_pending_file(), {"device_code": d["device_code"], "interval": d.get("interval") or 5,
                                     "expires_at": time.time() + (d.get("expires_in") or 900)})
    return d["verification_uri"], d["user_code"], d.get("expires_in") or 900


def login_wait(max_seconds=570, sleep=time.sleep):
    """Poll until the user approves on GitHub. Returns the login, or None if still waiting at max_seconds."""
    path = _pending_file()
    if not path.exists():
        raise ApiError("진행 중인 로그인이 없습니다. 먼저 login 을 실행해 주세요.")
    p = json.loads(path.read_text(encoding="utf-8"))
    interval = int(p.get("interval") or 5)
    stop = min(p["expires_at"], time.time() + max_seconds)
    while time.time() < stop:
        status, d = call("POST", "/v1/auth/token", {"device_code": p["device_code"]})
        if status == 200 and d.get("token"):
            _write_private(_file(), {"token": d["token"], "login": d["account"]["login"],
                                     "account_id": d["account"]["id"]})
            path.unlink(missing_ok=True)
            return d["account"]["login"]
        s = d.get("status")
        if s == "slow_down":
            interval = int(d.get("interval") or interval + 5)
        elif status != 202 or s != "authorization_pending":
            path.unlink(missing_ok=True)
            reason = {"expired_token": "코드 유효 시간이 지났습니다.",
                      "access_denied": "GitHub에서 승인을 취소했습니다."}.get(s, "로그인에 실패했습니다.")
            raise ApiError(f"{reason} login 을 다시 실행해 주세요.")
        sleep(interval)
    if time.time() >= p["expires_at"]:
        path.unlink(missing_ok=True)
        raise ApiError("코드 유효 시간이 지났습니다. login 을 다시 실행해 주세요.")
    return None


def logout():
    acct = saved()
    if acct:
        try:
            call("POST", "/v1/auth/logout", auth=True)  # ends the session on the server too
        except http.FetchError:
            pass
    _file().unlink(missing_ok=True)
    _pending_file().unlink(missing_ok=True)
    return acct["login"] if acct else None


def me():
    return get("/v1/me")
