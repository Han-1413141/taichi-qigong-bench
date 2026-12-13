"""Export only the source catalogue and pre-existing aggregate results of the frozen study."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlsplit


STUDIES = (
    ("practice", "", "0.8.0", "reports/v080.json", 2727, 593),
    ("knowledge", "knowledge", "0.4.0", "reports/k040.json", 275, 59),
)
COLUMNS = ("source_id", "title", "url", "landing", "accessed", "bytes", "sha256")
QUESTION_COLUMNS = {
    "practice": ("split", "track", "family"),
    "knowledge": ("split", "skill", "family"),
}


def require(ok: bool, detail: str):
    if not ok:
        raise ValueError(detail)


def digest(file: Path):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def rows(path: Path):
    with path.open(encoding="utf-8-sig") as src:
        for line in src:
            yield json.loads(line)


def index_by_id(path: Path):
    records = {}
    for row in rows(path):
        row_id = row["id"]
        require(row_id not in records, f"duplicate id in {path.name}")
        records[row_id] = row
    return records


def public_string(value):
    if not value:
        return
    require(not re.search(r"(?i)(?:[a-z]:[\\/]|\\{2}|/users/|/home/|@|sk-proj-|bearer\s)", str(value)),
            "a non-public field was encountered")


def source_card(row: dict, references: Counter):
    out = {k: row[k] for k in COLUMNS}
    for key, value in out.items():
        if key not in ("url", "landing"):
            public_string(value)
            continue
        if value is None or not value:
            continue
        url = urlsplit(value)
        require(url.scheme in ("https", "http") and url.hostname and not url.username
                and not url.password, "unexpected source URL")
        for name, _ in parse_qsl(url.query):
            require(not re.search(r"token|authorization|signature|secret|key|session|cookie|password", name, re.I),
                    "non-public query")
    require(re.fullmatch("[0-9a-f]{64}", out["sha256"]) is not None, "bad fingerprint")
    out["cited_by_items"] = references[out["source_id"]]
    return out


def write(file, value):
    file.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")


def public_result(obj):
    if isinstance(obj, dict):
        for key, value in obj.items():
            require(key not in {"id", "name", "prompt", "input", "answer", "observations",
                                "person", "solution", "local", "trace", "response"}, "row data found")
            public_result(value)
    elif isinstance(obj, list):
        for v in obj:
            public_result(v)
    elif isinstance(obj, str):
        public_string(obj)


def export(source: Path, destination: Path):
    exports = {}
    for task, subdir, version, report, expected, n_sources in STUDIES:
        base = source / subdir
        host = base / "private"
        manifest_bytes = (base / "manifest.json").read_bytes()
        manifest_hash = hashlib.sha256(manifest_bytes).hexdigest()
        manifest = json.loads(manifest_bytes.decode("utf-8-sig"))
        report_bytes = (base / report).read_bytes()
        results = json.loads(report_bytes.decode("utf-8-sig"))
        require(str(manifest["version"]) == version and results["version"] == version, "wrong version")
        require(results["manifest_sha256"] == manifest_hash, "unbound report")
        public_result(results)
        keys = index_by_id(host / "answers.jsonl")
        evidence = index_by_id(host / "evidence.jsonl")
        require(len(keys) == expected == manifest["rows"] and evidence.keys() == keys.keys(),
                "row and evidence counts differ")
        group_cols = QUESTION_COLUMNS[task]
        freq = Counter(tuple(rec[k] for k in group_cols) for rec in keys.values())
        ref = Counter()
        for row in evidence.values():
            cites = row.get("source_ids")
            require(isinstance(cites, list) and cites and all(isinstance(src, str) and src for src in cites),
                    "source_ids must be a non-empty list of non-empty strings")
            ref.update(set(cites))
        cards = [source_card(r, ref) for r in rows(host / "sources.jsonl")]
        ids = {c["source_id"] for c in cards}
        require(len(ids) == len(cards) == n_sources and set(ref) <= ids, "unresolved source")
        counts = {k: sum(r["split"] == k for r in keys.values()) for k in ("dev", "test", "holdout")}
        require(sum(counts.values()) == expected, "unclassified rows")
        inventory = dict(
            version=version, n_items=expected, split=counts, sources=len(ids), cited_sources=len(ref),
            source_manifest_sha256=manifest_hash, baseline_report_sha256=hashlib.sha256(report_bytes).hexdigest(),
            groups=[dict(zip(group_cols, k), n=n) for k, n in sorted(freq.items())],
        )
        exports[task] = inventory, results, sorted(cards, key=lambda r: r["source_id"])
    destination.mkdir(parents=True, exist_ok=False)
    for task, (inventory, results, cards) in exports.items():
        public_report = destination / f"{task}-results.json"
        write(public_report, results)
        inventory["public_report_sha256"] = digest(public_report)
        write(destination / f"{task}-inventory.json", inventory)
        write(destination / f"{task}-sources.json", cards)
    print("Wrote", 3 * len(exports), "aggregate files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    export(args.study, args.destination)
