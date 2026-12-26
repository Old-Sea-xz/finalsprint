"""以三套独立审读过的原创材料检查整课 lint。无外部服务或模型调用。"""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "finalsprint/scripts"))
from author_rows import Draft
import course_lint


def variant(base, case):
    texts = dict(base)
    for filename, changes in case["edits"].items():
        source = texts[filename]
        for start, end, before, after in reversed(changes):
            if source[start:end] != before:
                raise ValueError(f"{filename} 的基准文本已改变")
            source = source[:start] + after + source[end:]
        texts[filename] = source
    fingerprint = sha256("\0".join(texts.values()).encode("utf8")).hexdigest()
    if fingerprint != case["sha256"]:
        raise ValueError(f"{case['id']} 的输入与封存稿不一致")
    return texts


class CourseRegressionTests(unittest.TestCase):
    """首次盲测已完成。这里用于固定回归，不重新评定测试集。"""


def regression(base, data, case):
    def check(self):
        rows = variant(base, case)
        index = [{"source": x["name"]} for x in data["sources"]]
        pages = {i: [{"section": 1, "text": x["text"]}] for i, x in enumerate(data["sources"], 1)}
        draft = Draft(index, pages, intake=data["intake"])
        issues = []
        hard = any(severity == "error" for _, severity, _ in case["expected"])
        with TemporaryDirectory() as root:
            files = []
            for key, text in rows.items():
                f = Path(root) / key
                f.write_text(text, encoding="utf8")
                files.append(f)
            def lint():
                course_lint.parse(draft, files, partial=True, complete=True, records=issues, mode="lint")
            if hard:
                self.assertRaises(ValueError, lint)
            else:
                lint()
        actual = [[x["rule"], x["severity"], x["at"]] for x in issues]
        self.assertCountEqual(actual, case["expected"], case["reason"])
    check.__doc__ = case["reason"]
    return check


for topic in ("receipt", "filter", "textile"):
    folder = ROOT / "fixtures/course-lint" / topic
    metadata = json.loads((folder / "cases.json").read_text("utf8"))
    original = {file.name: file.read_text("utf8") for file in sorted(folder.glob("*.txt"))}
    for scenario in metadata["cases"]:
        method = f"test_{topic}_{scenario['id']}"
        if hasattr(CourseRegressionTests, method):
            raise ValueError(f"{method} 重复")
        setattr(CourseRegressionTests, method, regression(original, metadata, scenario))


if __name__ == "__main__":
    unittest.main()
