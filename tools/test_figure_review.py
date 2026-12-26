import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"finalsprint/scripts"))
import figure_review as fig
import full_review


class FigureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.chunks = self.root/"chunks"
        self.chunks.mkdir()
        self.path = self.chunks/"figures.json"
        self.card = dict(id="c", check_ids={"说出":"s"}, lesson={"goals":[{"action":"说出"}]})
        self.q = dict(id="q", stem="说明调度原则")
        self.course = dict(outline_nodes=[], concept_cards=[self.card], contrast_matrices=[],
                           derivation_chains=[], quiz_items=[self.q])
        self.hashes = {"assets/a.png":"a"*64,"assets/b.png":"b"*64}
        self.pic = dict(path="assets/a.png", caption="进程数据")
        self.setup_rows()

    def setup_rows(self):
        self.rows = fig.inventory(self.course,self.hashes)
        for row in self.rows.values():
            row.update(等级="无需",依据="文字完整给出所有条件")
            row.update(zip(fig.QUESTIONS,[False,False,False,True,True]))

    def picture(self,key,role,required=True):
        row = self.rows[key]
        if required:
            row.update(等级="必须",缺图影响理解或作答=True)
        for meta in row["图片"].values():
            meta.update(用途=role,来源="据数据重绘",定位="第一章例题进程表")

    def check(self):
        self.path.write_text(json.dumps(self.rows),"utf8")
        return fig.verify(self.course,self.hashes,self.path)

    def test_coverage(self):
        self.assertEqual(len(self.check()),4)
        self.rows.pop("自测/s")
        self.assertRaises(ValueError,self.check)
        self.setup_rows()
        self.rows["讲解/c"]["答案隔离"] = False
        self.assertRaises(ValueError,self.check)
        self.setup_rows()
        self.rows["解析/q"]["图文核对"] = None
        self.assertRaises(ValueError,self.check)

    def test_alternative(self):
        row = self.rows["自测/s"]
        row["需要脑补结构或过程"] = True
        self.assertRaises(ValueError,self.check)
        row["等级"] = "建议"
        self.assertRaises(ValueError,self.check)
        row["替代说明"] = "已按时间逐步列出进程顺序"
        self.check()
        row["缺图影响理解或作答"] = True
        self.assertRaises(ValueError,self.check)

    def test_reference(self):
        self.card["images"] = [self.pic]
        self.q.update(stem="根据下图计算", images=[dict(self.pic,caption="试卷原图")])
        self.setup_rows()
        self.picture("讲解/c","课件溯源")
        self.picture("题面/q","原卷")
        self.assertRaisesRegex(ValueError,"讲解/c",self.check)
        self.picture("讲解/c","讲解图")
        self.assertRaisesRegex(ValueError,"题面/q",self.check)
        self.picture("题面/q","题图")
        self.assertRaisesRegex(ValueError,"用途不符",self.check)

    def test_implicit_reference(self):
        self.q["stem"] = "下图中哪些进程发生死锁？"
        self.setup_rows()
        self.assertRaisesRegex(ValueError,"题面/q",self.check)
        self.q["stem"] = "如何识别图像？"
        for field in ("check","answer","criterion"):
            goal = self.card["lesson"]["goals"][0]
            goal[field] = "如图所示，求面积。"
            self.setup_rows()
            self.assertRaisesRegex(ValueError,"自测/s",self.check)
            del goal[field]
        self.q["images"] = [self.pic]
        self.setup_rows()
        self.picture("题面/q","题图",False)
        self.rows["题面/q"]["等级"] = "建议"
        self.assertRaisesRegex(ValueError,"前三问全否",self.check)

    def test_drawing(self):
        self.q.update(drawing=True,images=[self.pic],solution_images=[dict(self.pic,path="assets/b.png")])
        self.setup_rows()
        self.picture("题面/q","题图",False)
        self.picture("解析/q","答案图")
        self.assertRaisesRegex(ValueError,"多余配图",self.check)
        self.picture("题面/q","题图")
        self.check()
        self.hashes["assets/b.png"] = "c"*64
        self.assertRaisesRegex(ValueError,"重判",self.check)
        self.hashes["assets/b.png"] = "a"*64
        self.assertRaisesRegex(ValueError,"内容相同",self.check)

    def test_rounds(self):
        review = self.root/"review.tsv"
        review.write_text("test")
        (self.chunks/"index.json").write_text('[{"source":"lesson","parts":["a.txt"]}]')
        (self.chunks/"a.txt").write_text("test")
        (self.chunks/"sources.json").write_text(json.dumps({"lesson":"a"*64}))
        def snapshot():
            return full_review.snapshot(self.course,None,["id"],self.hashes,review,None,self.chunks)
        self.assertRaises(ValueError,snapshot)
        self.check()
        state = snapshot()
        path = self.root/"rounds.json"
        history = dict(author="test",rounds=[dict(reviewer=r,fingerprint=state[0],issues=[],
            checks={k:f"fixture {r} {k}" for k in state[1]}) for r in ("one","two")])
        path.write_text(json.dumps(history))
        full_review.audit(path,state)
        fast = full_review.snapshot(self.course,None,["id"],self.hashes,review,None,self.chunks,fast=True)
        self.assertNotEqual(fast[0],state[0])
        self.assertEqual(len(fast[1]),10)
        with self.assertRaisesRegex(ValueError,"连续两轮"):
            full_review.audit(path,fast)
        broken = copy.deepcopy(history)
        del broken["rounds"][0]["checks"]["配图判定/题面/q"]
        path.write_text(json.dumps(broken))
        with self.assertRaisesRegex(ValueError,"覆盖"):
            full_review.audit(path,state)
        path.write_text(json.dumps(history))
        self.rows["解析/q"]["依据"] = "定义和适用边界已写完整"
        self.check()
        with self.assertRaisesRegex(ValueError,"连续两轮"):
            full_review.audit(path,snapshot())


    def test_review_budget(self):
        path = self.root/"budget.json"
        state = ("current", {"topic"})
        def save(*versions):
            rows = [dict(reviewer=str(i), fingerprint=v, checks={"topic":f"evidence {i}"},
                         issues=[] if v=="current" else ["missing diagram"])
                    for i,v in enumerate(versions)]
            path.write_text(json.dumps(dict(author="writer", rounds=rows)))
        save("current","current")
        with self.assertRaisesRegex(ValueError,"已连续"):
            full_review.audit(path,state,True)
        save("old","current")
        full_review.audit(path,state,True)
        self.assertEqual(len(json.loads(path.read_text())["rounds"]),3)
        save("old","current","current")
        full_review.audit(path,state)
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError,"上限"):
            full_review.audit(path,state,True)
        self.assertEqual(before,path.read_bytes())
        save("old","other")
        full_review.audit(path,state,True)
        save("old","other","current")
        self.assertEqual(full_review.audit(path,state)["连续通过轮数"],1)
        save("old","other","current","current")
        with self.assertRaisesRegex(ValueError,"上限"):
            full_review.audit(path,state)
