"""Примеры JSON в справочниках: разбираются, переходы ведут в существующие блоки и шаги, ссылки и якоря целы."""

import json
import re
import unittest
from pathlib import Path

REFERENCES = Path(__file__).resolve().parents[1] / "carrotquest-mcp" / "references"
# файл → ключ, по которому узнаём полный пример, и сколько таких примеров должно быть
SPECS = {"bot-spec.md": ("blocks", 3), "message-spec.md": ("content", 3), "chain-spec.md": ("steps", 2)}
LINK_KEYS = {"target", "then", "otherwise", "next", "on_failure"}


def read(name):
    return (REFERENCES / name).read_text(encoding="utf-8")


def full_examples(name):
    """Полные спеки из блоков ```json, без фрагментов."""
    key = SPECS[name][0]
    blocks = [json.loads(raw) for raw in re.findall(r"```json\n(.*?)```", read(name), re.S)]
    return [item for item in blocks if key in item and item.get("version") == 1]


def links(node):
    """Все ключи блоков и шагов, на которые ссылается пример."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key in LINK_KEYS and isinstance(value, str):
                yield value
            else:
                yield from links(value)
    elif isinstance(node, list):
        for item in node:
            yield from links(item)


def anchors(text):
    titles = re.findall(r"^#+ (.+)$", text, re.M)
    return {re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-") for title in titles}


class SpecExamples(unittest.TestCase):
    def test_full_examples_exist(self):
        for name, (_, count) in SPECS.items():
            self.assertGreaterEqual(len(full_examples(name)), count, name)

    def test_links_lead_to_existing_keys(self):
        for name in ("bot-spec.md", "chain-spec.md"):
            for spec in full_examples(name):
                with self.subTest(file=name, spec=spec["name"]):
                    nodes = spec[SPECS[name][0]]
                    used = set(links(nodes)) | {spec["entry"]}
                    if "interrupt" in spec:
                        used.add(spec["interrupt"])
                    self.assertEqual(used, set(nodes))

    def test_no_active_field(self):
        for name in SPECS:
            for spec in full_examples(name):
                self.assertNotIn("active", spec, name)

    def test_markdown_links(self):
        for path in REFERENCES.glob("*.md"):
            text = path.read_text(encoding="utf-8")
            for file, anchor in re.findall(r"\]\((?!https?:)([^)#]*)#?([^)]*)\)", text):
                with self.subTest(file=path.name, link=f"{file}#{anchor}"):
                    target = path.parent / file if file else path
                    self.assertTrue(target.is_file())
                    if anchor:
                        self.assertIn(anchor, anchors(target.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
