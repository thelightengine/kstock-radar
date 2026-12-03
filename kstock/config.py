"""Where kstock keeps your data, and how it finds your API key.

Everything lives in one folder: ~/.kstock (or $KSTOCK_HOME). The plugin folder itself is never written to.
"""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))          # Korea has no daylight saving time

KEY_HELP = (
    "OpenDART API 키가 필요합니다 (무료).\n"
    "  1. https://opendart.fss.or.kr 에서 회원가입 후 [인증키 신청/관리] → 인증키 신청\n"
    "  2. 터미널에서 직접 실행하세요 (키를 채팅에 붙여 넣지 마세요):\n"
    "       python3 -m kstock setup\n"
    "     또는 셸 설정 파일에 export OPENDART_API_KEY=발급받은키"
)


class ConfigError(Exception):
    pass


def home():
    path = Path(os.environ.get("KSTOCK_HOME") or Path.home() / ".kstock")
    path.mkdir(parents=True, exist_ok=True)
    return path


def env_file():
    return home() / ".env"


def env(name):
    """Value from the environment, else from ~/.kstock/.env."""
    if os.environ.get(name):
        return os.environ[name].strip()
    path = env_file()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.partition("=")
            if sep and k.strip() == name:
                return v.strip().strip("'\"")
    return None


def dart_key():
    key = env("OPENDART_API_KEY")
    if not key:
        raise ConfigError(KEY_HELP)
    return key


def save_env(name, value):
    """Write name=value into ~/.kstock/.env, readable only by you."""
    path = env_file()
    lines = []
    if path.exists():
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.partition("=")[0].strip() != name]
    lines.append(f"{name}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.chmod(0o600)


def now_kst():
    return datetime.now(KST)


def today_kst():
    return now_kst().date()
