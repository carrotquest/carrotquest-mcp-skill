"""Подключение MCP-сервера Carrot quest к Claude Code и Codex.

    python3 carrotquest_mcp.py connect claude [--name shop]
    python3 carrotquest_mcp.py connect codex  [--name shop]
    python3 carrotquest_mcp.py check
    python3 carrotquest_mcp.py remove [--name shop]

connect запускает человек в своём терминале: токен проекта вводится скрыто и сохраняется
в ~/.carrotquest-mcp/<запись>.key. В настройках клиента лежит только команда запуска
key_headers.py, который отдаёт токен клиенту. Этот скрипт токен не печатает.
Запись в Claude Code добавляет сам Claude Code, блок для config.toml Codex вставляет человек.
Из настроек клиентов что-либо удаляет только команда remove.

Нужен Python 3.9 или новее, без сторонних пакетов.
"""

from __future__ import annotations

import argparse
import contextlib
import getpass
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python старше 3.11
    tomllib = None

from key_headers import KEY, SERVER, URL, SetupError, key_path, read_key

HELPER = Path(__file__).resolve().with_name("key_headers.py")
CLIENTS = ("claude", "codex")
WINDOWS = os.name == "nt"


# --- токен


def save_key(server: str, key: bytes) -> None:
    path = key_path(server)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    path.parent.chmod(0o700)
    # mkstemp сразу создаёт файл с правами 600
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{server}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(key)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def ask_key(server: str) -> bytes | None:
    """Скрытый ввод. None — человек оставил прежний токен."""
    saved = key_path(server).exists()
    hint = " (Enter — оставить сохранённый)" if saved else ""
    with warnings.catch_warnings():
        # терминал не умеет скрывать ввод — лучше остановиться, чем показать токен
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            key = getpass.getpass(f"Токен проекта{hint}, ввод не отображается: ").strip()
        except getpass.GetPassWarning:
            raise SetupError("терминал не умеет скрывать ввод: откройте другой терминал") from None
    if not key and saved:
        read_key(server)
        return None
    if not KEY.fullmatch(key):
        raise SetupError("это не токен вида app.<номер проекта>.<секрет>. Ничего не сохранено")
    return f"{key}\n".encode()


# --- записи в клиентах. Запись — словарь: url и helper (команда, которая отдаёт заголовки)


def claude_config() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()) / ".claude.json"


def codex_config() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"


def codex_block(server: str) -> str:
    """Таблица для config.toml. Строка JSON — допустимая строка TOML."""
    return (f"[mcp_servers.{server}]\nurl = {json.dumps(URL)}\n"
            f"http_headers_helper = {json.dumps(helper_command(server), ensure_ascii=False)}")


def codex_entries(text: str) -> dict:
    """Таблицы mcp_servers из config.toml. Без tomllib узнаёт только неизменённый блок из connect."""
    if tomllib:
        return tomllib.loads(text).get("mcp_servers", {})
    text = re.sub(r"^[ \t]+|[ \t]+$", "", text, flags=re.M)
    mentions = re.findall(r"""^(?:\[?[ \t]*["']?mcp_servers\b.*?|["']?)(carrotquest[a-z0-9-]*)""", text, re.M)
    for server in mentions:
        if mentions.count(server) > 1 or not re.search(re.escape(codex_block(server)) + r"\s*(\[|\Z)", text):
            raise SetupError(f"запись {server} в Codex не такая, как печатает connect. Если вы её не меняли, токен "
                             "может уйти на чужой сервер. Что в ней не так, скрипт скажет на Python 3.11 или новее. "
                             f"{manual_removal('codex', server)}")
    return {server: {"url": URL, "http_headers_helper": helper_command(server)} for server in mentions}


def records(client: str) -> dict[str, dict]:
    """Записи carrotquest*. Файл настроек читаем сами: `mcp get` скрывает команду helper, а чужие заголовки печатает."""
    path, helper = ((claude_config(), "headersHelper") if client == "claude"
                    else (codex_config(), "http_headers_helper"))
    try:
        text = path.read_text(encoding="utf-8")
        entries = json.loads(text).get("mcpServers", {}) if client == "claude" else codex_entries(text)
        return {server: {"url": entry.get("url"), "helper": entry.get(helper),
                         "extra": sorted(set(entry) - {"type", "url", helper})}
                for server, entry in entries.items() if SERVER.fullmatch(server)}
    except FileNotFoundError:
        return {}
    except OSError as error:
        raise SetupError(f"{path} не читается: {error.strerror}") from None
    except (ValueError, AttributeError):
        raise SetupError(f"не удалось разобрать {path}") from None


def recorded_helper(entry: dict, server: str) -> str | None:
    """Путь к key_headers.py, если запись похожа на созданную этим скриптом. Путь чужой, пока defect не вернул None."""
    try:
        parts = shlex.split(str(entry["helper"]))
    except ValueError:
        return None
    return parts[1] if len(parts) == 3 and Path(parts[1]).name == HELPER.name and parts[2] == server else None


def defect(entry: dict, server: str) -> str | None:
    """Почему запись надо создать заново. Команду из записи не запускаем: её могли подменить."""
    if entry["url"] != URL:
        return f"адрес записи не {URL}, токен может уйти на чужой сервер"
    if entry["helper"] == helper_command(server):
        return None
    helper = recorded_helper(entry, server)
    if helper == shlex.split(helper_command(server))[1]:
        return "команда записи отличается от той, что создаёт connect: другой Python, или запись изменили"
    if Path(helper).exists():
        return f"запись запускает другую копию скрипта: {helper}"
    return f"в записи старый путь, файла нет: {helper}"


def removal_args(client: str, server: str) -> list[str]:
    return ["mcp", "remove", *(["--scope", "user"] if client == "claude" else []), server]


def manual_removal(client: str, server: str) -> str:
    return f"Команда для удаления: {client} {' '.join(removal_args(client, server))}"


def lost_settings(client: str, entry: dict) -> str:
    """Предупреждение перед удалением. Только имена: в значениях могут быть чужие токены."""
    return (f"Вместе с записью в {client} пропадут ваши настройки: {', '.join(entry['extra'])}. "
            "Сохраните их, чтобы потом вернуть.\n" if entry["extra"] else "")


def helper_command(server: str) -> str:
    """Команда, которую клиент выполняет через оболочку."""
    parts = [sys.executable, str(HELPER), server]
    if not WINDOWS:
        return " ".join(shlex.quote(part) for part in parts)
    parts = [part.replace("\\", "/") for part in parts]
    if any(char in part for part in parts for char in '"%$`'):
        raise SetupError("в пути к Python или к скиллу есть символ \", %, $ или `: перенесите скилл в другую папку")
    return " ".join(f'"{part}"' for part in parts)


def run_client(client: str, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
    program = shutil.which(client)
    if program is None:
        raise SetupError(f"команда {client} не найдена: установите её и откройте новый терминал")
    return subprocess.run([program, *args], input=stdin, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=60)


def check_claude_version() -> None:
    """Старше 2.1.85 не сообщает адрес в key_headers.py, на Windows старше 2.1.327 не читает JSON из stdin."""
    minimum = (2, 1, 327) if WINDOWS else (2, 1, 85)
    version = re.match(r"(\d+)\.(\d+)\.(\d+)", run_client("claude", "--version").stdout)
    if not version or tuple(map(int, version.groups())) < minimum:
        raise SetupError(f"нужен Claude Code {'.'.join(map(str, minimum))} или новее: выполните claude update")


def require_own(client: str, server: str, entry: dict) -> None:
    """Запись чужая или неисправна — объясняет, что делать. Сам скрипт её не меняет."""
    if not recorded_helper(entry, server):
        raise SetupError(f"в {client} уже есть запись {server}, её создал не этот скрипт: например, вы подключали "
                         "сервер вручную по инструкции. Скрипт её не меняет.\n"
                         f"Чтобы подключить этот проект через скрипт, удалите её и запустите connect ещё раз. "
                         f"{manual_removal(client, server)}\n"
                         "Чтобы оставить её и подключить другой проект, добавьте имя: --name shop")
    problem = defect(entry, server)
    if problem:
        raise SetupError(f"запись {server} в {client} неисправна: {problem}.\n{lost_settings(client, entry)}"
                         "Удалите запись и запустите connect ещё раз, сохранённый токен останется. "
                         f"{manual_removal(client, server)}")


def connect_claude(server: str, key: bytes | None) -> None:
    """Сохраняет токен и просит Claude Code добавить запись. Не добавил — возвращает прежний токен."""
    path = key_path(server)
    before = path.read_bytes() if path.exists() else None
    config = json.dumps({"type": "http", "url": URL, "headersHelper": helper_command(server)})
    if key:
        save_key(server, key)
    try:
        reason = "не ответил за 60 секунд"
        with contextlib.suppress(subprocess.TimeoutExpired):
            # claude.cmd на Windows портит кавычки в аргументах, поэтому там JSON идёт через stdin
            result = run_client("claude", "mcp", "add-json", "--scope", "user", server, "-" if WINDOWS else config,
                                stdin=config if WINDOWS else None)
            reason = result.stderr.strip()[-300:] or f"код {result.returncode}"
        # смотрим в настройки, а не на код возврата: запись могла появиться и при отказе
        entry = records("claude").get(server)
        if not entry:
            raise SetupError(f"Claude Code не добавил запись {server}: {reason}\n"
                             "Новый токен не сохранён. Состояние подключений покажет команда check")
        require_own("claude", server, entry)
    except Exception:  # не Ctrl+C: там запись уже могла появиться, и без токена она не работает
        if before is None:
            path.unlink(missing_ok=True)
        elif key:
            save_key(server, before)
        raise


# --- команды


def server_name(name: str | None) -> str:
    server = f"carrotquest-{name}" if name else "carrotquest"
    if not SERVER.fullmatch(server):
        raise SetupError("имя: до 40 символов, только строчные латинские буквы, цифры и дефис. "
                         "Если указали здесь токен, отзовите его: он остался в истории терминала")
    return server


def connect(client: str, name: str | None) -> None:
    server = server_name(name)
    if not sys.stdin.isatty():
        raise SetupError("запустите эту команду сами в обычном терминале: токен вводится скрыто, не через чат. "
                         "На Windows — в PowerShell или cmd, Git Bash не подходит")
    entry = records(client).get(server)
    if entry:
        require_own(client, server, entry)
    if client == "claude":
        check_claude_version()
    block = codex_block(server)
    key = ask_key(server)
    if client == "claude" and not entry:
        connect_claude(server, key)
    elif key:
        save_key(server, key)
    print(f"Токен проекта {KEY.fullmatch(read_key(server)).group(1)} сохранён в {key_path(server)}")
    if WINDOWS:
        print("Права на этот файл задаёт Windows: скрипт их не ограничивает.")
    print("Если ещё не ограничили ассистенту чтение этого файла, сделайте это: README, "
          "раздел «Ограничить ассистенту чтение токена».")
    if client == "codex" and not entry:
        print(f"\nОсталось добавить запись в Codex. Скопируйте три строки в конец файла {codex_config()}\n"
              f"Если файла нет, создайте его.\n\n{block}\n\n"
              "Сохраните файл и запустите check: у этой записи должно быть \"codex\": true.")
    elif entry:
        print(f"Запись {server} в клиенте уже была, её настройки не менялись.")
    else:
        print(f"Готово: Claude Code добавил запись {server}.")
    print("Потом начните новую сессию клиента, чтобы он подключился.")


def helper_problem(server: str) -> str | None:
    """Отдаёт ли наш key_headers.py токен. Его stdout не читаем и не показываем."""
    try:
        result = subprocess.run([sys.executable, str(HELPER), server], stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=10)
    except subprocess.TimeoutExpired:
        return "key_headers.py не ответил за 10 секунд"
    if result.returncode:
        return f"key_headers.py завершился с кодом {result.returncode}: {result.stderr.strip()[-300:]}"
    return None


def check() -> int:
    """Подключения без токенов. Печатает JSON, его можно показывать модели."""
    folder = key_path("carrotquest").parent
    try:
        keys = {Path(name).stem for name in os.listdir(folder) if name.endswith(".key")}
    except FileNotFoundError:
        keys = set()
    except OSError as error:
        raise SetupError(f"папка {folder} не читается: {error.strerror}. Подключения не проверены. "
                         "Если чтение закрыто настройками ассистента, запустите check сами в своём терминале") from None
    found, errors = {}, {}
    for client in CLIENTS:
        try:
            found[client] = records(client)
        except SetupError as error:
            errors[client] = str(error)
    servers = sorted({name for name in keys if SERVER.fullmatch(name)}.union(*found.values()))
    if errors and not servers:
        raise SetupError("; ".join(errors.values()))
    report, healthy = [], bool(servers)
    for server in servers:
        item: dict[str, object] = {"server": server}
        problems = []
        if server in keys:
            try:
                item["app_id"] = KEY.fullmatch(read_key(server)).group(1)
                problems.append(helper_problem(server))
            except SetupError as error:
                problems.append(str(error))
            if not WINDOWS and (folder.stat().st_mode | key_path(server).stat().st_mode) & 0o077:
                problems.append("папка или файл токена доступны другим пользователям: "
                                "запустите connect и введите токен заново")
        else:
            problems.append("файла токена не видно. Если чтение закрыто настройками ассистента, запустите check сами "
                            "в своём терминале, иначе нужен connect")
        for client in CLIENTS:
            entry = found.get(client, {}).get(server)
            item[client] = None if client in errors else bool(entry)
            if client in errors:
                problems.append(f"{client}: {errors[client]}")
            elif entry and not recorded_helper(entry, server):
                problems.append(f"{client}: запись создал не этот скрипт")
            elif entry and defect(entry, server):
                problems.append(f"{client}: {defect(entry, server)}. Как исправить, "
                                f"скажет connect {client}")
        if not errors and not (item["claude"] or item["codex"]):
            problems.append("токен сохранён, но записи нет ни в Claude Code, ни в Codex: запустите connect")
        problems = [problem for problem in problems if problem]
        if problems:
            item["problems"] = problems
            healthy = False
        report.append(item)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if healthy else 1


def remove(name: str | None) -> None:
    server = server_name(name)
    found, done, failed = {}, [], []
    for client in CLIENTS:
        try:
            entry = records(client).get(server)
            # старый путь и чужой адрес удалению не мешают: команду из записи remove не запускает
            if entry and recorded_helper(entry, server):
                found[client] = entry
            elif entry:
                raise SetupError(f"запись {server} в {client} создал не этот скрипт, она осталась. "
                                 f"{manual_removal(client, server)}")
        except SetupError as error:
            failed.append(str(error))
    lost = "".join(lost_settings(client, entry) for client, entry in found.items())
    if lost and input(f"{lost}Удалить? [y/N] ").strip().lower() != "y":
        raise SetupError("ничего не удалено")
    for client in found:
        try:
            if run_client(client, *removal_args(client, server)).returncode:
                raise SetupError("клиент отказался её удалить")
            done.append(f"запись {server} в {client}")
        except SetupError as error:
            failed.append(f"запись {server} осталась в {client}: {error}. {manual_removal(client, server)}")
        except subprocess.TimeoutExpired:
            failed.append(f"{client} не ответил за 60 секунд, запись {server} могла остаться: проверьте командой check. "
                          f"{manual_removal(client, server)}")
    folder = key_path(server).parent
    try:
        # .tmp остаётся, если прервать connect в момент записи токена
        files = [name for name in os.listdir(folder)
                 if name == f"{server}.key" or name.startswith(f".{server}.") and name.endswith(".tmp")]
        for name in files:
            (folder / name).unlink()
        if files:
            done.append("файл токена")
    except FileNotFoundError:
        pass
    except OSError as error:
        failed.append(f"файл токена остался в {folder}: {error.strerror}")
    print("Удалено: " + (", ".join(done) or "ничего"))
    if done:
        print("Токен в Carrot quest продолжает работать. Отзовите его в панели.")
    if failed:
        raise SetupError("; ".join(failed))


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # message повторяет аргументы, а среди них может быть токен
        self.exit(2, "Ошибка: неизвестная команда или аргумент. Список команд: --help\n"
                     "Токен в команде не указывают. Если он там был, отзовите его: он остался в истории терминала\n")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    parser = Parser(description="Подключение MCP-сервера Carrot quest к Claude Code и Codex.")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("connect", help="подключить проект или заменить токен (запускает человек)")
    command.add_argument("client", choices=CLIENTS)
    command.add_argument("--name", help="имя второго и следующих проектов, например shop")
    commands.add_parser("check", help="показать подключения без токенов")
    command = commands.add_parser("remove", help="удалить подключение и файл токена")
    command.add_argument("--name", help="имя, указанное при подключении")
    args = parser.parse_args()
    try:
        if args.command == "connect":
            connect(args.client, args.name)
        elif args.command == "check":
            return check()
        else:
            remove(args.name)
    except SetupError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    except subprocess.TimeoutExpired:
        print("Ошибка: клиент не ответил за 60 секунд", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Ошибка: {error.strerror}: {error.filename}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nПрервано. Состояние подключений покажет команда check", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
