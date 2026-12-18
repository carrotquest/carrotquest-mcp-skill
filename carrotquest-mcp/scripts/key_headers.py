"""Отдаёт клиенту заголовок с токеном. Запускают Claude Code и Codex при подключении к серверу.

ПЕЧАТАЕТ ТОКЕН. Не запускайте вручную и не давайте ассистенту разрешения на этот файл.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

URL = "https://mcp.carrotquest.io/carrotquest/mcp"
# app.<номер проекта>.<секрет>, у старых токенов после номера дефис. Пробел, запятая и управляющие
# символы сломали бы заголовок, поэтому их нет
KEY = re.compile(r"app\.([0-9]+)[.-][!-+\--~]+")
SERVER = re.compile(r"carrotquest(-[a-z0-9-]{1,40})?")


class SetupError(Exception):
    """Текст ошибки показываем человеку. Токена в нём быть не должно."""


def key_path(server: str) -> Path:
    return Path.home() / ".carrotquest-mcp" / f"{server}.key"


def read_key(server: str) -> str:
    try:
        key = key_path(server).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        raise SetupError(f"для записи {server} нет сохранённого токена: запустите connect") from None
    except (OSError, UnicodeDecodeError):
        raise SetupError(f"файл токена записи {server} не читается") from None
    if not KEY.fullmatch(key):
        raise SetupError(f"в файле токена записи {server} не токен вида app.<номер проекта>.<секрет>")
    return key


def main() -> int:
    try:
        server = sys.argv[1] if len(sys.argv) == 2 else ""
        if not SERVER.fullmatch(server):
            raise SetupError("нужно имя записи: carrotquest или carrotquest-<имя>")
        # Адрес записи сообщает только Claude Code. Codex его не передаёт, там адрес сверяет команда check
        if os.environ.get("CLAUDE_CODE_MCP_SERVER_URL", URL) != URL:
            raise SetupError(f"адрес записи изменён, токен отдаётся только для {URL}")
        print(json.dumps({"X-CQ-App-Tokens": read_key(server)}))
    except SetupError as error:
        sys.stderr.reconfigure(errors="replace")
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
