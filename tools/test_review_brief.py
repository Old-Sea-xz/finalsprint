import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"finalsprint/scripts"))
import inspect_inputs as inputs
import review_brief as brief


class ReviewBriefTests(unittest.TestCase):
    def test_question_evidence_may_disclose_solution(self):
        item=dict(id="x",node_id="n",track="memory",q_type="cloze",stem="按文件名查找目录项的函数为___。",
                  answer="FindFile；NextFile",teacher_focus=dict(quote="重点看 findFile 和目录。"))
        self.assertEqual(brief.risks(dict(quiz_items=[item]))["题前重点引文疑似提示答案"],["x"])
        item.update(q_type="mcq_multi",options=["A. FindFile","B. ReadFile","C. Seek"],answer=["A","B"])
        self.assertTrue(brief.focus_hint(item))
        item.update(stem="FindFile 是什么？")
        self.assertFalse(brief.focus_hint(item))
        item["teacher_focus"]["quote"]="请掌握目录检索。"
        self.assertFalse(brief.focus_hint(item))

    def test_early_risks(self):
        qs=[dict(id=str(i),node_id="n",track="memory",stem=str(i),q_type="mcq_multi",
                 answer=["A","B"], explanation="选项C错误") for i in range(6)]
        course=dict(quiz_items=qs[:4])
        self.assertFalse(brief.risks(course))
        course.update(quiz_items=qs,mock_papers=[dict(id="p",questions=[dict(quiz_id="5")])])
        qs[-1]["answer"]=["C","D"]
        qs[0].update(stem="同上",explanation="按此答案为准")
        course["concept_cards"]=[dict(id="c",node_id="n",lesson=dict(goals=[dict(check="同上",answer="原答案有误")]))]
        before=json.dumps(course)
        flags=brief.risks(course)
        self.assertEqual(flags["练习多选固定项"],{"选项":["A","B"],"题号":list("01234")})
        self.assertEqual(flags["解析疑似改判"],["0"])
        self.assertEqual(flags["上下文依赖"],["0"])
        self.assertEqual(flags["自测依赖上下文"],["c.lesson.goals[0]"])
        self.assertEqual(flags["自测疑似改判"],["c.lesson.goals[0]"])
        self.assertEqual(before,json.dumps(course))
        qs[1]["answer"]=["C","D"]
        self.assertNotIn("练习多选固定项",brief.risks(course))

    def test_figure_evidence_groups(self):
        rows={k:{"依据":"无须看图（对应条目 "+k+"）"} for k in "abcd"}
        rows.update({k:{"等级":"无需","依据":""} for k in "efg"})
        self.assertEqual(brief.repeated_evidence(rows),[list("abcd")])

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.src=self.root/"source.txt"
        self.src.write_text("first\nsecond\nfirst again","utf8")
        self.out=self.root/"chunks"
        self.run_inspect()
        self.index=brief.read(self.out/"index.json")
        self.part=self.out/self.index[0]["parts"][0]

    def run_inspect(self,refresh=False):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            inputs.inspect(self.src,self.out,refresh)
        return "复用" in output.getvalue()

    def test_reuse_and_force(self):
        (self.out/"figures.json").write_text("{}")
        with patch.object(inputs,"source_parts",side_effect=AssertionError):
            self.assertTrue(self.run_inspect())
        self.assertFalse(self.run_inspect(True))
        with patch.object(inputs,"SLICE_SIZE",1):
            self.assertFalse(self.run_inspect())
            self.assertEqual(len(brief.read(self.out/"index.json")[0]["parts"]),3)

    def test_changed_source(self):
        self.src.write_text("FIRST\nsecond\nfirst again","utf8")
        self.assertFalse(self.run_inspect())
        self.assertEqual(brief.read(self.part)["parts"][0]["text"],"FIRST")

    def test_corrupt_product(self):
        self.part.write_text("{}")
        self.assertFalse(self.run_inspect())
        self.part.unlink()
        self.assertFalse(self.run_inspect())
        (self.out/"sources.json").write_text("{}")
        self.assertFalse(self.run_inspect())
        (self.root/".chunks.inspect-v1.json").write_text("{")
        self.assertFalse(self.run_inspect())

    def test_find(self):
        result=brief.find(self.out,self.index,["FIRST","second","absent"],["1:3"],1)
        self.assertEqual(result["命中页数"],{"FIRST":2,"second":1,"absent":0})
        self.assertEqual(len(result["首批定位"]["FIRST"]),1)
        self.assertEqual(result["原页"]["1:3"]["text"],"first again")
        with self.assertRaises(ValueError):
            brief.find(self.out,self.index,[],["1:4"],1)
        self.index[0]["parts"]=["../source.txt"]
        with self.assertRaises(ValueError):
            brief.find(self.out,self.index,[],[],1)

    def test_blind(self):
        q=dict(id="q1",node_id="n",track="compute",q_type="calculation",stem="1+1",
               answer="secret",explanation="secret",legacy={"correct":"secret"},
               images=[dict(path="assets/paper-detail.png",caption="secret"),
                       dict(path="assets/scan.png",caption="试卷原图 secret")],
               solution_images=[dict(path="assets/secret.png")])
        course={"concept_cards":[],"derivation_chains":[],"contrast_matrices":[],"quiz_items":[q],"outline_nodes":[dict(id="n",title="Sum")]}
        self.assertEqual(brief.navigation(course)["n"]["compute/calculation/含图"],["q1"])
        item=brief.select(course,["q1"],True)
        self.assertNotIn("secret",json.dumps(item))
        self.assertEqual(item["q1"]["题图路径"],["assets/paper-detail.png"])
        with self.assertRaises(ValueError):
            brief.select(course,["q2"],False)
        with self.assertRaises(ValueError):
            brief.select(course,["n"],True)
        with patch.object(sys,"argv",["review_brief.py",str(self.root),"--ids","q1","--blind","--find","secret"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                brief.main()
