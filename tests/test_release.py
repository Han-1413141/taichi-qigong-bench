import json
from pathlib import Path
import unittest

def read(file):
    return json.loads(file.read_text("utf8"))


ROOT = Path(__file__).resolve().parents[1]


class Provenance(unittest.TestCase):
    def test_shan_source_inventories(self):
        for domain, rows, sources, cited, methods in [
                ("practice", 2727, 593, 578, 6), ("knowledge", 275, 59, 59, 2)]:
            def load(kind):
                return read(ROOT / "data" / "shan" / (domain + "-" + kind + ".json"))
            inv, src, report = load("inventory"), load("sources"), load("results")
            self.assertEqual(sum(inv["split"].values()), rows)
            self.assertEqual(sum(r["n"] for r in inv["groups"]), rows)
            self.assertEqual(len({s["sha256"] for s in src}), sources)
            self.assertEqual(sum(bool(s["cited_by_items"]) for s in src), cited)
            self.assertTrue(all(not (s.keys() & {"local", "person", "id", "answer", "observations"}) for s in src))
            self.assertEqual(inv["source_manifest_sha256"], report["manifest_sha256"])
            for fold in ("dev", "test", "holdout"):
                self.assertEqual(len(report["by_split"][fold]), methods)
            if domain == "practice":
                last = report["by_split"]["test"]["last"]["scores"]["contest"]
                self.assertEqual((last["n"], last["mae_answered"]), (702, 0.175078))

    def test_local_document_links(self):
        import re
        for doc in [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]:
            for m in re.finditer(r"\]\(([^)\n]+)\)", doc.read_text("utf8")):
                target = m.group(1).split("#")[0]
                if target and not target.startswith(("http://", "https://")):
                    path = (doc.parent / target).resolve()
                    self.assertTrue(path.is_relative_to(ROOT) and path.exists(), (doc.name, target))


if __name__ == "__main__":
    unittest.main()
