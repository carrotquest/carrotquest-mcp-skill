"""Запуск: python3 -m unittest discover tests

Команды claude и codex подменены заглушками, HOME временный, в сеть тесты не ходят.
"""

import getpass
import json
import os
import pty
import re
import select
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "carrotquest-mcp" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import carrotquest_mcp  # noqa: E402

URL = "https://mcp.carrotquest.io/carrotquest/mcp"
KEY = "app.12345.example-key-one"
OTHER_KEY = "app.67890.example-key-two"

# Заглушка меняет те же файлы, что настоящие клиенты, и пишет аргументы в журнал. Формат файлов снят
# с Claude Code 2.1.341 и Codex 0.177.3.
STUB = '''#!{python}
import json, os, re, signal, sys, time
from pathlib import Path
home, client, args = Path(os.environ["HOME"]), Path(sys.argv[0]).name, sys.argv[1:]
with open(home / "calls.jsonl", "a") as log:
    log.write(json.dumps([client, *args]) + "\\n")
if args == ["--version"]:
    print(os.environ.get("STUB_VERSION", "2.1.341"), "(Claude Code)")
    sys.exit()
# fail — отказ, late — отказ после записи, silent — успех без записи, ctrl-c — прерывание до записи и после неё
mode = os.environ.get("STUB_" + client)
def interrupt():
    os.kill(os.getppid(), signal.SIGINT)
    time.sleep(5)
if mode == "fail":
    sys.exit("refused")
if mode == "silent":
    sys.exit()
if mode == "ctrl-c before":
    interrupt()
action = args[1]
if client == "claude":
    path = home / ".claude.json"
    config = json.loads(path.read_text()) if path.exists() else {{}}
    servers = config.setdefault("mcpServers", {{}})
    if action == "add-json":
        name, body = args[-2:]
        if name in servers:
            sys.exit("MCP server " + name + " already exists in user config")
        servers[name] = json.loads(body)
    elif action == "remove":
        del servers[args[-1]]
    path.write_text(json.dumps(config, indent=2))
    if mode == "late" and action == "add-json":
        sys.exit("refused")
    if mode == "ctrl-c after":
        interrupt()
else:
    path = home / ".codex" / "config.toml"
    text, name = path.read_text(), args[2]
    table = re.search(r"\\[mcp_servers\\." + name + r"\\]\\n((?:[^\\[\\n].*\\n?)*)", text)
    if not table:
        sys.exit("Error: No MCP server named '" + name + "' found.")
    path.write_text(text.replace(table[0], ""))
'''


def setUpModule():
    # заглушки одни на все тесты: первый запуск нового файла на macOS занимает секунды
    global BIN
    folder = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(folder.cleanup)
    BIN = Path(folder.name).resolve()
    for client in ("claude", "codex"):
        stub = BIN / client
        stub.write_text(STUB.format(python=sys.executable))
        stub.chmod(0o755)


class Base(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        # пробел и кавычка в пути к скрипту: команда для клиента должна их выдержать
        self.home = Path(temporary.name).resolve() / "home o'neil"
        self.skill = self.home / "skill"
        shutil.copytree(SCRIPTS, self.skill, ignore=shutil.ignore_patterns("__pycache__"))
        self.env = {"HOME": str(self.home), "PATH": f"{BIN}:/usr/bin:/bin", "LANG": "en_US.UTF-8",
                    "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
        self.keys = self.home / ".carrotquest-mcp"
        self.key_file = self.keys / "carrotquest.key"
        self.claude_config = self.home / ".claude.json"
        self.codex_config = self.home / ".codex" / "config.toml"

    def run_script(self, *args, script="carrotquest_mcp.py", answer="", **env):
        return subprocess.run([sys.executable, str(self.skill / script), *args], env={**self.env, **env},
                              capture_output=True, text=True, encoding="utf-8", input=answer, timeout=60)

    def connect(self, *args, key=KEY, while_asking=None, **env):
        """connect в псевдотерминале. Возвращает код и всё, что увидел бы человек."""
        answers = [("не отображается: ", key)]
        pid, terminal = pty.fork()
        if pid == 0:
            script = str(self.skill / "carrotquest_mcp.py")
            os.execve(sys.executable, [sys.executable, script, "connect", *args], {**self.env, **env})
        output = b""
        while True:
            if not select.select([terminal], [], [], 30)[0]:
                os.kill(pid, signal.SIGKILL)  # ждёт ответа, которого тест не предусмотрел
                break
            try:
                chunk = os.read(terminal, 4096)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
            for question in [item for item in answers if item[0].encode() in output]:
                if while_asking:
                    while_asking()
                os.write(terminal, question[1].encode() + b"\n")
                answers.remove(question)
        _, status = os.waitpid(pid, 0)
        os.close(terminal)
        return os.WEXITSTATUS(status), output.decode("utf-8").replace("\r\n", "\n")

    def connect_codex(self, *args, **kwargs):
        """connect codex, затем человек вставляет напечатанный блок в конец config.toml."""
        code, output = self.connect("codex", *args, **kwargs)
        self.assertEqual(code, 0, output)
        self.codex_config.parent.mkdir(exist_ok=True)
        with self.codex_config.open("a") as file:
            file.write("\n" + self.block(output) + "\n")

    def block(self, output):
        return re.search(r"\n\n(\[mcp_servers\..*?)\n\n", output, re.S)[1]

    def check(self):
        result = self.run_script("check")
        self.assertNotIn("example-key", result.stdout + result.stderr)
        return result.returncode, json.loads(result.stdout)

    def calls(self):
        path = self.home / "calls.jsonl"
        return path.read_text() if path.exists() else ""

    def claude_records(self):
        return json.loads(self.claude_config.read_text())["mcpServers"] if self.claude_config.exists() else {}

    def set_claude(self, **fields):
        records = self.claude_records()
        records.setdefault("carrotquest", {"type": "http"}).update(fields)
        self.claude_config.write_text(json.dumps({"mcpServers": records}))

    def write_codex(self, text):
        self.codex_config.parent.mkdir(exist_ok=True)
        self.codex_config.write_text(text)

    def forged(self, name):
        """Подменённый key_headers.py: если его запустить, появится файл started."""
        script = self.home / name / "key_headers.py"
        script.parent.mkdir(exist_ok=True)
        script.write_text(f"open({str(self.home / 'started')!r}, 'w')")
        return script

    def replace_codex(self, old, new):
        self.codex_config.write_text(self.codex_config.read_text().replace(old, new))

    def assert_headers(self, command, key):
        """Команда из настроек клиента выполняется оболочкой и отдаёт токен."""
        result = subprocess.run(["sh", "-c", command], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"X-CQ-App-Tokens": key})


class ConnectTest(Base):
    def test_claude_gets_record_without_key(self):
        code, output = self.connect("claude")
        self.assertEqual(code, 0, output)
        self.assertIn("Токен проекта 12345 сохранён", output)
        self.assertIn("Готово", output)
        record = self.claude_records()["carrotquest"]
        self.assertEqual(set(record), {"type", "url", "headersHelper"})
        self.assertEqual((record["type"], record["url"]), ("http", URL))
        self.assert_headers(record["headersHelper"], KEY)

    def test_codex_block_is_printed_and_config_is_not_changed(self):
        for before in (None, 'model = "x"'):
            if before:
                self.write_codex(before)
            code, output = self.connect("codex")
            self.assertEqual(code, 0, output)
            self.assertIn(str(self.codex_config), output)
            self.assertNotIn("Готово", output)
            self.assertEqual(self.codex_config.read_text() if self.codex_config.exists() else None, before)
            self.assertEqual(self.key_file.read_text().strip(), KEY)
        self.assertEqual(self.calls(), "")  # ни одна команда клиента не запускалась
        block = self.block(output)
        self.assertNotIn("example-key", block)
        lines = block.split("\n")
        self.assertEqual(lines[:2], ["[mcp_servers.carrotquest]", f'url = "{URL}"'])
        self.assertEqual(len(lines), 3)
        self.assert_headers(json.loads(lines[2].split(" = ", 1)[1]), KEY)
        if carrotquest_mcp.tomllib:
            entry = carrotquest_mcp.tomllib.loads(block)["mcp_servers"]["carrotquest"]
            self.assertEqual(entry["url"], URL)
            self.assert_headers(entry["http_headers_helper"], KEY)

    def test_codex_without_pasted_block_is_not_connected(self):
        self.connect("codex")
        code, report = self.check()
        self.assertEqual((code, report[0]["codex"]), (1, False))
        self.assertIn("записи нет ни в Claude Code, ни в Codex", report[0]["problems"][0])
        self.connect_codex(key="")
        self.assertEqual(self.check(), (0, [{"server": "carrotquest", "app_id": "12345", "claude": False, "codex": True}]))
        code, output = self.connect("codex", key=OTHER_KEY)
        self.assertIn("настройки не менялись", output)
        self.assertNotIn("[mcp_servers", output)

    def test_key_is_not_in_output_arguments_or_settings(self):
        self.connect_codex()
        for client in ("claude", "codex"):
            _, output = self.connect(client)
            self.assertNotIn("example-key", output)
        for text in (self.calls(), self.codex_config.read_text(), self.claude_config.read_text()):
            self.assertNotIn("example-key", text)
        for command in ("check", "remove"):
            result = self.run_script(command)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("example-key", result.stdout + result.stderr)

    def test_wrong_input_is_not_shown_and_not_saved(self):
        for wrong in ("example-key", f"{KEY},{OTHER_KEY}", "app.12345.", "app.12345.example key"):
            code, output = self.connect("claude", key=wrong)
            self.assertEqual(code, 1)
            self.assertIn("это не токен", output)
            self.assertNotIn("example", output)
        self.assertFalse(self.keys.exists())
        self.assertEqual(self.claude_records(), {})

    def test_permissions_are_fixed_on_second_connect(self):
        self.connect("claude")
        self.keys.chmod(0o755)
        self.key_file.chmod(0o644)
        self.connect("claude", key=OTHER_KEY)
        self.assertEqual(self.keys.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.key_file.stat().st_mode & 0o777, 0o600)
        self.assertEqual([path.name for path in self.keys.iterdir()], ["carrotquest.key"])

    def test_without_terminal_it_refuses(self):
        result = self.run_script("connect", "claude")
        self.assertEqual(result.returncode, 1)
        self.assertIn("в обычном терминале", result.stderr)
        self.assertIn("Git Bash", result.stderr)

    def test_terminal_that_cannot_hide_input(self):
        # fallback_getpass — путь стандартной библиотеки для терминала, где ввод был бы виден
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}), \
                mock.patch("getpass.getpass", getpass.fallback_getpass), \
                self.assertRaisesRegex(carrotquest_mcp.SetupError, "не умеет скрывать"):
            carrotquest_mcp.ask_key("carrotquest")

    def test_key_as_argument_is_rejected(self):
        for args in (("connect", "claude", "--key", KEY), ("connect", "claude", f"--key={KEY}"), ("connect", KEY), (KEY,),
                     ("connect", "claude", "--name", KEY)):
            result = self.run_script(*args)
            self.assertIn(result.returncode, (1, 2))
            self.assertNotIn("example-key", result.stdout + result.stderr)
            self.assertIn("отзовите", result.stderr)
        self.assertEqual(self.calls(), "")

    def test_foreign_record_is_not_touched(self):
        self.set_claude(url=URL, headers={"X-CQ-App-Tokens": KEY})
        before = self.claude_config.read_text()
        code, output = self.connect("claude")
        self.assertEqual(code, 1)
        for text in ("создал не этот скрипт", "вручную по инструкции", "запустите connect ещё раз",
                     "claude mcp remove --scope user carrotquest", "--name shop"):
            self.assertIn(text, output)
        self.assertNotIn("example-key", output)
        self.assertEqual(self.claude_config.read_text(), before)
        self.assertFalse(self.keys.exists())

    def test_second_connect_replaces_only_the_key(self):
        self.connect("claude")
        before = self.claude_records()
        code, output = self.connect("claude", key=OTHER_KEY)
        self.assertEqual(code, 0, output)
        self.assertIn("настройки не менялись", output)
        self.assertEqual(self.claude_records(), before)
        self.assertEqual(self.calls().count("add-json"), 1)
        self.assert_headers(before["carrotquest"]["headersHelper"], OTHER_KEY)

    def test_broken_record_is_explained_and_kept(self):
        """Ограничения, которые человек добавил в запись, connect не стирает и называет без значений."""
        self.connect("claude")
        self.connect_codex(key="")
        self.set_claude(url="https://example.com/mcp", timeout=5000)
        self.replace_codex("/skill/", "/old/")
        with self.codex_config.open("a") as file:
            file.write('enabled_tools = ["example-tool"]\n\n[mcp_servers.carrotquest.tools.x]\napproval_mode = "prompt"\n')
        before = self.claude_config.read_text(), self.codex_config.read_text()
        for client, names, command in (("claude", "timeout", "claude mcp remove --scope user carrotquest"),
                                       ("codex", "enabled_tools, tools", "codex mcp remove carrotquest")):
            code, output = self.connect(client, key=OTHER_KEY)
            self.assertEqual(code, 1)
            if client == "claude" or carrotquest_mcp.tomllib:
                self.assertIn("неисправна", output)
                self.assertIn(f"пропадут ваши настройки: {names}.", output)
            else:
                self.assertIn("Python 3.11", output)
            self.assertNotIn("example-tool", output)
            self.assertIn(command, output)
            self.assertNotIn("не отображается", output)
        self.assertEqual((self.claude_config.read_text(), self.codex_config.read_text()), before)
        self.assertEqual(self.key_file.read_text().strip(), KEY)
        subprocess.run([BIN / "claude", "mcp", "remove", "--scope", "user", "carrotquest"], env=self.env, check=True)
        code, output = self.connect("claude", key="")
        self.assertEqual(code, 0, output)
        self.assert_headers(self.claude_records()["carrotquest"]["headersHelper"], KEY)

    def test_refusal_keeps_previous_token(self):
        for saved in (None, OTHER_KEY):
            if saved:
                self.keys.mkdir(exist_ok=True)
                self.key_file.write_text(saved + "\n")
            for mode in ("fail", "silent"):
                with self.subTest(saved=bool(saved), mode=mode):
                    code, output = self.connect("claude", STUB_claude=mode)
                    self.assertEqual(code, 1, output)
                    self.assertIn("refused" if mode == "fail" else "код 0", output)
                    self.assertIn("команда check", output)
                    self.assertNotIn("Готово", output)
                    self.assertEqual(self.claude_records(), {})
                    self.assertEqual([path.read_text().strip() for path in self.keys.iterdir()], [saved] if saved else [])

    def test_record_added_despite_refusal_is_accepted(self):
        code, output = self.connect("claude", STUB_claude="late")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.check()[0], 0)

    def test_foreign_record_added_while_asking_is_kept(self):
        for saved in (None, OTHER_KEY):
            if saved:
                self.keys.mkdir(exist_ok=True)
                self.key_file.write_text(saved + "\n")
            self.claude_config.unlink(missing_ok=True)
            add = lambda: self.set_claude(url=URL, headers={"X-CQ-App-Tokens": "example-key"}, timeout=5000)
            code, output = self.connect("claude", while_asking=add)
            self.assertEqual(code, 1, output)
            self.assertIn("создал не этот скрипт", output)
            self.assertNotIn("example-key", output)
            self.assertEqual(self.claude_records(), {"carrotquest": {
                "type": "http", "url": URL, "headers": {"X-CQ-App-Tokens": "example-key"}, "timeout": 5000}})
            self.assertNotIn('"remove"', self.calls())
            self.assertEqual([path.read_text().strip() for path in self.keys.iterdir()], [saved] if saved else [])

    def test_interruption_deletes_nothing(self):
        for mode, healthy in (("ctrl-c before", False), ("ctrl-c after", True)):
            with self.subTest(mode=mode):
                self.claude_config.write_text('{"mcpServers": {"other": {"type": "http"}}}')
                code, output = self.connect("claude", STUB_claude=mode)
                self.assertEqual(code, 1, output)
                self.assertIn("Прервано. Состояние подключений покажет команда check", output)
                self.assertNotIn("Готово", output)
                self.assertEqual("carrotquest" in self.claude_records(), healthy)
                self.assertIn("other", self.claude_records())
                self.assertNotIn('"remove"', self.calls())
                self.assertEqual(self.key_file.read_text().strip(), KEY)  # появившейся записи нужен токен
                code, report = self.check()
                self.assertEqual((code, report[0]["claude"]), (0 if healthy else 1, healthy))

    def test_interruption_while_asking_changes_nothing(self):
        for client in ("claude", "codex"):
            code, output = self.connect(client, key="\x03")
            self.assertEqual(code, 1)
            self.assertIn("Прервано", output)
        self.assertEqual(self.claude_records(), {})
        self.assertFalse(self.codex_config.exists() or self.keys.exists())

    def test_token_that_cannot_be_saved_leaves_no_record(self):
        self.keys.write_text("")  # вместо папки файл
        for client in ("claude", "codex"):
            code, output = self.connect(client)
            self.assertEqual(code, 1, output)
        self.assertEqual(self.claude_records(), {})
        self.assertFalse(self.codex_config.exists())

    def test_broken_token_file_is_replaced(self):
        self.keys.mkdir()
        self.key_file.write_text("broken")
        code, output = self.connect("claude")
        self.assertEqual(code, 0, output)
        self.assertEqual(self.key_file.read_text().strip(), KEY)

    def test_old_claude_is_refused_before_the_token(self):
        code, output = self.connect("claude", STUB_VERSION="2.1.84")
        self.assertEqual(code, 1)
        self.assertIn("2.1.85 или новее", output)
        self.assertNotIn("не отображается", output)

    def test_codex_record_in_other_toml_form_is_not_duplicated(self):
        config = f"[mcp_servers.'carrotquest']\nurl='{URL}'\n"
        self.write_codex(config)
        code, output = self.connect("codex")
        self.assertEqual(code, 1)
        self.assertIn("создал не этот скрипт" if carrotquest_mcp.tomllib else "Python 3.11", output)
        self.assertIn("codex mcp remove carrotquest", output)
        self.assertEqual(self.codex_config.read_text(), config)

    def test_second_app_has_own_record_and_key(self):
        self.connect("claude")
        self.connect("claude", "--name", "shop", key=OTHER_KEY)
        records = self.claude_records()
        self.assertEqual(sorted(records), ["carrotquest", "carrotquest-shop"])
        self.assert_headers(records["carrotquest"]["headersHelper"], KEY)
        self.assert_headers(records["carrotquest-shop"]["headersHelper"], OTHER_KEY)

    def test_bad_name(self):
        for name in ("../x", "Shop", "a b", "$(id)"):
            result = self.run_script("connect", "claude", "--name", name)
            self.assertEqual(result.returncode, 1)
            self.assertIn("имя:", result.stderr)



class WindowsCommandTest(unittest.TestCase):
    def command(self, python, helper=r"C:\Users\Anna Smith\key_headers.py"):
        with mock.patch.multiple(carrotquest_mcp, WINDOWS=True, HELPER=helper), mock.patch("sys.executable", python):
            return carrotquest_mcp.helper_command("carrotquest")

    def test_paths_are_quoted(self):
        command = self.command(r"C:\Program Files\Python\python.exe")
        self.assertEqual(command, '"C:/Program Files/Python/python.exe" "C:/Users/Anna Smith/key_headers.py" "carrotquest"')
        self.assertEqual(shlex.split(command)[2], "carrotquest")

    def test_unsafe_path_is_refused(self):
        for char in "%$`":
            with self.assertRaises(carrotquest_mcp.SetupError):
                self.command(rf"C:\a{char}b\python.exe")


    def test_claude_must_read_json_from_stdin(self):
        for version, accepted in (("2.1.326", False), ("2.1.327", True), ("2.2.0", True), ("", False)):
            answer = subprocess.CompletedProcess([], 0, stdout=f"{version} (Claude Code)")
            with mock.patch.multiple(carrotquest_mcp, WINDOWS=True, run_client=lambda *args: answer):
                if accepted:
                    carrotquest_mcp.check_claude_version()
                else:
                    with self.assertRaisesRegex(carrotquest_mcp.SetupError, "2.1.327 или новее"):
                        carrotquest_mcp.check_claude_version()


class KeyHeadersTest(Base):
    def headers(self, **env):
        result = self.run_script("carrotquest", script="key_headers.py", **env)
        return result.returncode, result.stdout, result.stderr

    def test_other_address_is_refused(self):
        self.connect("claude")
        for url in ("http://mcp.carrotquest.io/carrotquest/mcp", "https://mcp.carrotquest.io/mcp", URL + ".evil.example", URL + "/"):
            code, stdout, stderr = self.headers(CLAUDE_CODE_MCP_SERVER_URL=url)
            self.assertEqual((code, stdout), (1, ""))
            self.assertNotIn("example-key", stderr)

    def test_client_that_does_not_tell_the_address_gets_the_key(self):
        # так работает Codex и Claude Code старше 2.1.85. README предупреждает, что адрес здесь не проверяется
        self.connect("claude")
        self.assertNotIn("CLAUDE_CODE_MCP_SERVER_URL", self.env)
        code, stdout, _ = self.headers()
        self.assertEqual((code, json.loads(stdout)), (0, {"X-CQ-App-Tokens": KEY}))

    def test_wrong_name_is_refused(self):
        self.connect("claude")
        outside = self.home / "outside.key"
        outside.write_text(KEY)
        for args in ((), ("../outside",), ("carrotquest/../carrotquest",), ("carrotquest", "extra"), ("",)):
            result = self.run_script(*args, script="key_headers.py")
            self.assertEqual((result.returncode, result.stdout), (1, ""))
            self.assertIn("нужно имя записи", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_broken_file_is_not_quoted(self):
        self.keys.mkdir()
        self.key_file.write_text("example-key broken")
        code, stdout, stderr = self.headers()
        self.assertEqual((code, stdout), (1, ""))
        self.assertNotIn("example-key", stderr)


class CodexFormatTest(unittest.TestCase):
    """Разбор config.toml. Без tomllib (Python 3.9 и 3.10) понятен только блок, который напечатал connect."""

    BLOCK = carrotquest_mcp.codex_block("carrotquest")
    OWN = (BLOCK, f'a = 1\n\n  {BLOCK}  \n\n[b]\nc = 1\n',
           '[permissions.carrotquest.filesystem]\n"~/.carrotquest-mcp" = "deny"\n# mcp_servers.carrotquest\n' + BLOCK)
    OTHER = {BLOCK.replace("carrotquest]", '"carrotquest"]', 1): (), BLOCK.replace('"', "'"): (),
             BLOCK.replace("[mcp_servers.carrotquest]", "[ mcp_servers . 'carrotquest' ]"): (),
             '[mcp_servers]\ncarrotquest = {url = "u"}\n': (), 'mcp_servers.carrotquest.url = "u"\n': (),
             BLOCK + '\nenabled_tools = [\n  "a",\n]\n': ("enabled_tools",),
             BLOCK + "\n\n[mcp_servers.carrotquest.tools.x]\na = 1\n": ("tools",)}

    @unittest.skipUnless(carrotquest_mcp.tomllib, "нужен Python 3.11")
    def test_with_tomllib(self):
        for text in (*self.OWN, *self.OTHER):
            entry = carrotquest_mcp.codex_entries(text)["carrotquest"]
            self.assertEqual(set(entry) - {"url", "http_headers_helper"}, set(self.OTHER.get(text, ())), text)

    def test_without_tomllib(self):
        with mock.patch.object(carrotquest_mcp, "tomllib", None):
            for text in self.OWN:
                self.assertEqual(carrotquest_mcp.codex_entries(text)["carrotquest"],
                                 {"url": URL, "http_headers_helper": carrotquest_mcp.helper_command("carrotquest")}, text)
            for text in self.OTHER:
                with self.assertRaisesRegex(carrotquest_mcp.SetupError, "Python 3.11 или новее", msg=text):
                    carrotquest_mcp.codex_entries(text)
            no_record = 'default_permissions = "carrotquest"\n[permissions.carrotquest]\nextends = ":workspace"\n'
            self.assertEqual(carrotquest_mcp.codex_entries(no_record), {})



class CheckTest(Base):
    def test_shows_apps_without_keys(self):
        self.connect("claude")
        self.connect_codex("--name", "shop", key=OTHER_KEY)
        self.assertEqual(self.check(), (0, [
            {"server": "carrotquest", "app_id": "12345", "claude": True, "codex": False},
            {"server": "carrotquest-shop", "app_id": "67890", "claude": False, "codex": True},
        ]))

    def test_changed_address(self):
        self.connect("claude")
        self.connect_codex(key="")
        self.replace_codex(URL, URL + ".evil.example")
        self.set_claude(url="https://example.com/mcp")
        code, report = self.check()
        self.assertEqual(code, 1)
        problems = report[0]["problems"]
        self.assertEqual([problem.split(":")[0] for problem in problems], ["claude", "codex"])
        self.assertTrue(all("чужой сервер" in problem for problem in problems))

    def test_open_permissions(self):
        self.connect("claude")
        for path, mode in ((self.keys, 0o755), (self.key_file, 0o644)):
            before = path.stat().st_mode
            path.chmod(mode)
            code, report = self.check()
            self.assertEqual(code, 1)
            self.assertIn("доступны другим", report[0]["problems"][0])
            path.chmod(before)

    def test_replaced_command_is_reported_and_not_started(self):
        self.connect("claude")
        self.connect_codex(key="")
        good = self.claude_records()["carrotquest"]["headersHelper"]
        forged = self.forged("forged")
        cases = {shlex.join([sys.executable, str(forged), "carrotquest"]): "запускает другую копию скрипта",
                 shlex.join([sys.executable, str(self.home / "old" / "key_headers.py"), "carrotquest"]): "старый путь",
                 shlex.join(["/usr/bin/true", str(self.skill / "key_headers.py"), "carrotquest"]): "отличается",
                 good + "\n": "отличается",
                 good + "; true": "создал не этот скрипт"}
        for command, expected in cases.items():
            self.set_claude(headersHelper=command)
            code, report = self.check()
            self.assertEqual(code, 1)
            self.assertEqual(len(report[0]["problems"]), 1, report)
            self.assertIn(expected, report[0]["problems"][0])
        command = json.dumps(shlex.join([sys.executable, str(forged), "carrotquest"]))
        self.write_codex(f'[mcp_servers.carrotquest]\nurl = "{URL}"\nhttp_headers_helper = {command}\n')
        _, report = self.check()
        self.assertIn("codex: запись запускает другую копию" if carrotquest_mcp.tomllib else "Python 3.11",
                      report[0]["problems"][1])
        self.assertFalse((self.home / "started").exists())

    def test_failing_helper(self):
        self.connect("claude")
        script = self.skill / "key_headers.py"
        script.write_text(script.read_text().replace("sys.exit(main())", f"print({KEY!r}); sys.exit('сломано')"))
        code, report = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(report[0]["problems"], ["key_headers.py завершился с кодом 1: сломано"])

    @unittest.skipIf(os.geteuid() == 0, "root читает всё")
    def test_closed_folder_is_not_reported_as_empty(self):
        self.connect("claude")
        self.keys.chmod(0)
        self.addCleanup(self.keys.chmod, 0o700)
        result = self.run_script("check")
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertIn("не читается", result.stderr)
        self.assertIn("запустите check сами", result.stderr)

    def test_record_without_key_file(self):
        self.connect("claude")
        self.connect_codex("--name", "shop")
        for path in self.keys.iterdir():
            path.unlink()
        code, report = self.check()
        self.assertEqual(code, 1)
        self.assertEqual([(item["server"], item["claude"], item["codex"]) for item in report],
                         [("carrotquest", True, False), ("carrotquest-shop", False, True)])
        for item in report:
            self.assertNotIn("app_id", item)
            self.assertIn("файла токена не видно", item["problems"][0])

    def test_unreadable_settings(self):
        self.claude_config.parent.mkdir(exist_ok=True)
        self.claude_config.write_text("{")
        result = self.run_script("check")
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertIn("не удалось разобрать", result.stderr)
        self.keys.mkdir(mode=0o700)
        self.key_file.write_text(KEY)
        self.key_file.chmod(0o600)
        self.assertIsNone(self.check()[1][0]["claude"])

    def test_without_connections(self):
        self.assertEqual(self.check(), (1, []))


class RemoveTest(Base):
    def test_deletes_records_and_key(self):
        self.connect("claude")
        self.connect_codex(key="")
        self.connect("claude", "--name", "shop", key=OTHER_KEY)
        result = self.run_script("remove")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("example-key", result.stdout)
        self.assertEqual(list(self.claude_records()), ["carrotquest-shop"])
        self.assertNotIn("carrotquest", self.codex_config.read_text())
        self.assertEqual([path.name for path in self.keys.iterdir()], ["carrotquest-shop.key"])

    def test_keeps_record_added_by_hand(self):
        self.set_claude(url=URL, headers={"X-CQ-App-Tokens": KEY})
        self.codex_config.parent.mkdir()
        self.codex_config.write_text(f'[mcp_servers.carrotquest]\nurl = "{URL}"\n')
        before = self.claude_config.read_text(), self.codex_config.read_text()
        result = self.run_script("remove")
        self.assertEqual(result.returncode, 1)
        self.assertIn("claude mcp remove --scope user carrotquest", result.stderr)
        self.assertIn("codex mcp remove carrotquest", result.stderr)
        self.assertNotIn("example-key", result.stdout + result.stderr)
        self.assertEqual((self.claude_config.read_text(), self.codex_config.read_text()), before)

    def test_old_path_and_changed_address_do_not_stop_removal(self):
        for fields in ({"headersHelper": shlex.join([sys.executable, str(self.forged("old")), "carrotquest"])},
                       {"url": "https://example.com/mcp"}):
            self.connect("claude")
            self.set_claude(**fields)
            result = self.run_script("remove")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.claude_records(), {})
            self.assertFalse(self.key_file.exists())
        self.assertFalse((self.home / "started").exists())

    def test_deletes_unfinished_key_files_of_this_record_only(self):
        self.connect("claude")
        self.connect("claude", "--name", "shop", key=OTHER_KEY)
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}), mock.patch("os.replace", side_effect=KeyboardInterrupt), \
                mock.patch("os.unlink"):  # процесс убит до переименования: временный файл остался
            for server in ("carrotquest", "carrotquest-shop"):
                with self.assertRaises(KeyboardInterrupt):
                    carrotquest_mcp.save_key(server, KEY.encode())
        self.assertEqual(len(list(self.keys.iterdir())), 4)
        result = self.run_script("remove")
        self.assertEqual(result.returncode, 0, result.stderr)
        names = sorted(path.name for path in self.keys.iterdir())
        self.assertEqual(len(names), 2, names)
        self.assertTrue(all("carrotquest-shop." in name for name in names), names)

    def test_warns_about_settings_before_removal(self):
        self.connect("claude")
        self.connect_codex(key="")
        self.set_claude(timeout=5000, headers={"X-Other": "example-value"})
        before = self.claude_config.read_text(), self.codex_config.read_text()
        for answer in ("", "n\n"):  # пустой ввод — запуск без терминала
            result = self.run_script("remove", answer=answer)
            self.assertEqual(result.returncode, 1)
            self.assertIn("пропадут ваши настройки: headers, timeout.", result.stdout)
            self.assertNotIn("example-value", result.stdout + result.stderr)
            self.assertEqual((self.claude_config.read_text(), self.codex_config.read_text()), before)
            self.assertTrue(self.key_file.exists())
        result = self.run_script("remove", answer="y\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.claude_records(), {})
        self.assertFalse(self.key_file.exists())

    def test_client_is_not_in_path(self):
        self.connect("claude")
        result = self.run_script("remove", PATH="/usr/bin:/bin")
        self.assertEqual(result.returncode, 1)
        self.assertIn("запись carrotquest осталась в claude: команда claude не найдена", result.stderr)
        self.assertFalse(self.key_file.exists())

    def test_timeout_of_one_client_does_not_stop_removal(self):
        self.connect("claude")
        self.connect_codex(key="")
        # настоящие 60 секунд не ждём: время ожидания claude подменено
        code = (f"import sys; sys.path.insert(0, {str(self.skill)!r})\n"
                "import subprocess, carrotquest_mcp as script\n"
                "original = script.run_client\n"
                "def run_client(client, *args, **kwargs):\n"
                "    if client == 'claude': raise subprocess.TimeoutExpired(client, 60)\n"
                "    return original(client, *args, **kwargs)\n"
                "script.run_client = run_client\n"
                "sys.argv = ['carrotquest_mcp.py', 'remove']\n"
                "sys.exit(script.main())\n")
        result = subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True, text=True,
                                encoding="utf-8", timeout=60)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(list(self.claude_records()), ["carrotquest"])
        self.assertNotIn("carrotquest", self.codex_config.read_text())
        self.assertFalse(self.key_file.exists())
        self.assertIn("Удалено: запись carrotquest в codex, файл токена", result.stdout)
        self.assertIn("claude не ответил за 60 секунд", result.stderr)
        self.assertIn("claude mcp remove --scope user carrotquest", result.stderr)


class DocumentsTest(Base):
    ROOT = SCRIPTS.parent.parent

    def test_manual_removal_keeps_other_project(self):
        """Команды из README для одного подключения."""
        self.connect("claude")
        self.connect_codex(key="")
        self.connect("claude", "--name", "shop", key=OTHER_KEY)
        (self.keys / ".carrotquest.x.tmp").write_text(KEY)
        section = (self.ROOT / "README.md").read_text(encoding="utf-8").split("### Удалить вручную")[1]
        self.assertIn("```bash\n", section.split("\n## ")[0])
        subprocess.run(["sh", "-ec", section.split("```bash\n")[1].split("```")[0]], env=self.env, check=True)
        self.assertEqual(list(self.claude_records()), ["carrotquest-shop"])
        self.assertNotIn("carrotquest", self.codex_config.read_text())
        self.assertEqual([path.name for path in self.keys.iterdir()], ["carrotquest-shop.key"])

    def test_manual_removal_of_second_project(self):
        self.connect("claude")
        self.connect("claude", "--name", "shop", key=OTHER_KEY)
        self.connect_codex("--name", "shop", key="")
        section = (self.ROOT / "README.md").read_text(encoding="utf-8").split("### Удалить вручную")[1]
        commands = section.split("**Второй проект")[1].split("```bash\n")[1].split("```")[0]
        subprocess.run(["sh", "-ec", commands], env=self.env, check=True)
        self.assertEqual(list(self.claude_records()), ["carrotquest"])
        self.assertNotIn("carrotquest", self.codex_config.read_text())
        self.assertEqual([path.name for path in self.keys.iterdir()], ["carrotquest.key"])

    def test_missing_name_is_not_called_deleted(self):
        text = (SCRIPTS.parent / "SKILL.md").read_text(encoding="utf-8")
        line = next(line for line in text.splitlines() if "`name: null`" in line)
        self.assertNotIn("больше нет", line)
        self.assertIn("не удалось определить", line)
        self.assertIn("`warnings`", text)


if __name__ == "__main__":
    unittest.main()
