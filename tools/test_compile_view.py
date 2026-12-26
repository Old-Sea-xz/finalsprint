import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'finalsprint/scripts'))
import review_brief as brief
from ppt_text import records


class CompileView(unittest.TestCase):
    def test_view(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            row=dict(source="x",parts=["a.json"])
            (root/"a.json").write_text(json.dumps(dict(source="x",parts=[
                dict(page=1,text=""),dict(page=2,text="b",visual="partial")])),"utf8")
            self.assertEqual(brief.packet(root,[row],["a.json"])["a.json"][1],
                             [["1",""],["2","b",{"visual":"partial"}]])
            with self.assertRaises(ValueError):
                brief.packet(root,[row],["../x"])

    def test_flags(self):
        quizzes=[dict(stem="上题",track="memory",answer="3×2",id=i) for i in ["a","b"]]
        self.assertEqual(len(brief.risks({"quiz_items":quizzes})),3)

    def test_truncated(self):
        with self.assertRaises(ValueError):
            list(records(bytes.fromhex("0000000022000000")))

    def test_blind(self):
        from unittest.mock import patch
        import contextlib,io
        with patch.object(sys,'argv',["test",".","--blind","--ids","q","--packet","a"]),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                brief.main()

    def test_topic_gaps(self):
        q = [dict(id=i,node_id=i,stem=i,track="memory",answer="a",q_type="mcq_single") for i in ["a","exam"]]
        course=dict(quiz_items=q,concept_cards=[dict(id="b",node_id="b")],
                    mock_papers=[dict(id="mock",questions=[dict(quiz_id="exam")])])
        flags=brief.risks(course)
        self.assertEqual(flags["专题无普通练习"],["b"])
        self.assertEqual(flags["卷目独立需核对考点映射"],["mock"])
        course["concept_cards"][0].update(node_id="exam",lesson={"quiz_ids":["exam"]})
        flags=brief.risks(course)
        self.assertEqual(flags["无独立练习关联"],["b"])
        self.assertEqual(flags["专题无普通练习"],["exam"])
        self.assertEqual(flags["按题目专题编号未覆盖"],{"mock":["a"]})

    def test_computation(self):
        for text in ("每件7元买8件，计算总价。","每件单价7元，购入8件应付多少元？","计算 7×8 的值。",
                     "计算 7×8。","7×8等于几？","每件7元，8件共多少？","计算 7-2。","2+3是多少？","17×22"):
            q=dict(stem=text,track="memory",answer="A",id="q",options=["A. 56元","B. 31元"],explanation="单价乘数量。")
            self.assertEqual(brief.risks({"quiz_items":[q]})["须绑定计算模板"],["q"])
        for stem,solution in [("计算总价。","7×8=56元。"),("每件7元买8件，计算总价。","56元。"),("写出排序伪代码。","使用栈。")]:
            self.assertTrue(brief.needs_template(stem,solution))
        for stem in ("第2-5项","2024-2025 年度如何理解共享？","简述伪代码的作用。"):
            self.assertFalse(brief.needs_template(stem,"可参考 3-4 个方面。"))
