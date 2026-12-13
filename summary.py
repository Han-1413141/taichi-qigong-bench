"""Summarise previously recorded baseline results, with no calls to any model."""
from pathlib import Path
import json

DATA = Path(__file__).resolve().parent / "data" / "shan"


def read(task, name):
    return json.loads((DATA / f"{task}-{name}.json").read_text("utf-8"))


def main():
    for task, label in (("practice", "实测"), ("knowledge", "知识")):
        inv = read(task, "inventory")
        records = read(task, "sources")
        result = read(task, "results")
        if inv["source_manifest_sha256"] != result["manifest_sha256"]:
            raise ValueError("试卷与对照程序报告不是同一版本")
        print(label, inv["version"], inv["n_items"], "题")
        print("资料", len(records), "条，直接引用", sum(r["cited_by_items"] > 0 for r in records), "条")
        for split, name in (("dev", "开发"), ("test", "测试"), ("holdout", "来源留出")):
            print(name, inv["split"][split], "题，对照程序", len(result["by_split"][split]), "组")
    for method, run in read("practice", "results")["by_split"]["test"].items():
        result = run["scores"]["contest"]
        print(method, "测试答题覆盖率", result["coverage"], "有效回答平均绝对误差", result["mae_answered"])


if __name__ == "__main__":
    main()
