"""Summarise previously recorded baseline results, with no calls to any model."""
from pathlib import Path
import hashlib
import json

DATA = Path(__file__).resolve().parent / "data" / "shan"


def read(task, name, inventory=None):
    data = (DATA / f"{task}-{name}.json").read_bytes()
    if name == "results":
        if inventory is None:
            inventory = read(task, "inventory")
        expected = inventory.get("public_report_sha256", inventory.get("baseline_report_sha256"))
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"{task} 公开成绩报告的 SHA-256 校验失败")
    return json.loads(data.decode("utf-8"))


def main():
    for task, label in (("practice", "实测"), ("knowledge", "知识")):
        inv = read(task, "inventory")
        records = read(task, "sources")
        result = read(task, "results", inv)
        if inv["source_manifest_sha256"] != result["manifest_sha256"]:
            raise ValueError("试卷与对照程序报告不是同一版本")
        print(label, inv["version"], inv["n_items"], "题")
        print("资料", len(records), "条，直接引用", sum(r["cited_by_items"] > 0 for r in records), "条")
        for split, name in (("dev", "开发"), ("test", "测试"), ("holdout", "来源留出")):
            print(name, inv["split"][split], "题，对照程序", len(result["by_split"][split]), "组")
        for method, run in result["by_split"]["test"].items():
            scores = run["scores"]
            if task == "practice":
                contest = scores["contest"]
                print(method, "测试答题覆盖率", contest["coverage"], "有效回答平均绝对误差", contest["mae_answered"])
            else:
                print(method, "知识测试答题覆盖率", scores["coverage"], "答对数",
                      f"{scores['counts'].get('correct', 0)}/{scores['n']}", "全卷正确率", scores["exact_all"])


if __name__ == "__main__":
    main()
