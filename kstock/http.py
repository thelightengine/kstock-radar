"""HTTP GET with an honest User-Agent, polite spacing, retries and an on-disk cache.

The cache keeps request counts low (OpenDART allows 20,000 calls a day per key). API keys are never part of a
cache file name: callers pass cache_key without the key.
"""

import hashlib
import time
import urllib.error
import urllib.request

from . import __version__, config

UA = f"kstock/{__version__} (+https://github.com/thelightengine/kstock-radar)"
GAP = 0.3                       # seconds between requests to the same host
_last = {}


class FetchError(Exception):
    pass


def _cache_path(cache_key):
    digest = hashlib.sha1(cache_key.encode()).hexdigest()
    return config.home() / "cache" / digest[:2] / digest


def get_bytes(url, cache_key, max_age=None, timeout=30):
    """Bytes of url. Cached forever when max_age is None, else refreshed after max_age seconds."""
    path = _cache_path(cache_key)
    if path.exists() and (max_age is None or time.time() - path.stat().st_mtime < max_age):
        return path.read_bytes()
    host = url.split("/")[2]
    wait = GAP - (time.time() - _last.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko,en;q=0.8"})
    data = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            raise FetchError(f"{host}: HTTP {e.code}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt < 2:
                time.sleep(3)
                continue
            raise FetchError(f"{host}: {e}") from None
        finally:
            _last[host] = time.time()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def get_text(url, cache_key, max_age=None, timeout=30):
    return get_bytes(url, cache_key, max_age, timeout).decode("utf-8", "replace")
