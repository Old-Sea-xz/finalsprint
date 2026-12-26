"""有限控制流穷举只用临时合成样例。绝不向课程写入签审结论。"""
import itertools
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"finalsprint/scripts"))
import full_review
import intake
from author_rows import Draft
from goal_checks import audit, obligations, missing_candidates


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.d = Draft([{"source":"接口.pdf"}], {1:[{"text":"双向接口"}]})
        self.d.at = "ch:2"
        self.d.line("N",["n", "控制","判断各模块职责"])
        self.d.line("U",["u","概念","双向接口","1:1","-","由接口功能引入","接口各有何作用？",
                         "输入负责接收指令~输出反馈状态~校验保证数据符合约定格式"])
        self.goal = dict(action="判断模块责任", criterion="识别输入、输出、校验",
                         check="按三个模块分别说明各自的分工。",answer="输入接收控制命令，输出反馈状态，校验发现错误。")

    def test_coverage_all_subsets(self):
        terms = ["输入","输出","校验"]
        for bits in itertools.product([False,True], repeat=3):
            goal = self.goal | {"answer":"，".join(t for t,b in zip(terms,bits) if b)}
            if all(bits):
                self.assertEqual(obligations("~".join(terms),goal,self.d.card), terms)
            else:
                with self.assertRaisesRegex(ValueError,"解答缺"):
                    obligations("~".join(terms), goal, self.d.card)

    def test_overlap_not_evidence(self):
        row = self.goal | {"criterion":"非抢占和抢占", "answer":"非抢占"}
        with self.assertRaisesRegex(ValueError,"解答缺抢占"):
            obligations("非抢占~抢占",row,self.d.card)
        for terms in ("输入~","输入~输入","输入~，","输入~额外","输入~模块"):
            with self.assertRaises(ValueError):
                obligations(terms,self.goal,self.d.card)

    def test_terms_do_not_change_ids_or_show_in_player(self):
        self.d.line("G",[*self.goal.values(),"N接口职责可文字说明","输入~输出~校验"])
        self.d.terms={key:obligations(value,self.goal,self.d.card) for key,value in self.d.declared.items()}
        self.d.intake={"scope":{"上篇":[1],"下篇":[2]}}
        uid=self.d.card["check_ids"][self.goal["action"]]
        report=audit(self.d)
        self.assertEqual(report["scope"],{"上篇":{"u":["1:1"]},"下篇":{}})
        self.assertEqual(report["terms"][uid],["输入","输出","校验"])
        self.assertEqual(self.d.card["lesson"]["goals"],[self.goal])
        self.assertEqual(missing_candidates(self.d.card,self.goal|{"answer":"输出与校验"}),["输入"])

    def test_annotated_goal_cannot_be_covered_only_by_question_text(self):
        self.d.line("G",["辨析","辨析输入与输出","输入和输出如何分工？","输入用于接收命令。","N输入输出可用文字辨别","输入~输出"])
        with self.assertRaisesRegex(ValueError, "解答缺输出"):
            self.d.read_all([],partial=True)

    def test_file_focus_truth_table(self):
        source=[{"source":"本期作业.pdf"},{"source":"测验.pdf"}]
        focus={"source":"答疑","quote":"作业为重点"}
        decision={"scope":{"上":[1],"下":[2]},"focus":focus|{"files":[1]},"types":[],
                  "past":"exclude","distribution":"practice"}
        for i,marked,exam,chapter in itertools.product([1,2,None],[False,True],[False,True],[False,True]):
            q=dict(id="q",source_ref="简答题　原题 001 · "+("本期作业" if i==1 else "测验")+" 第1页")
            if i:q["origin_file"]=i
            if marked:q["teacher_focus"]=focus
            c=dict(outline_nodes=[dict(priority="high" if chapter else "mid")],quiz_items=[q])
            if exam:c["mock_papers"]=[dict(questions=[{"quiz_id":"q"}])]
            wanted=not chapter and not (i and exam) and (marked==(i==1))
            try:
                intake.check(decision,None,c,source,partial=True)
                actual=True
            except ValueError:
                actual=False
            self.assertEqual(actual,wanted,(i,marked,exam,chapter))

    def test_three_round_model(self):
        # 每轮 2 个快照类别 × 2 种结果，长度 0 至 3。只与当前快照比较。
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/"synthetic.json"
            def outcome(history):
                rows=[dict(fingerprint=s,reviewer=f"reviewer-{i}",
                           checks={"核对项":f"人工构造输入编号 {i} 的校验记录"},
                           issues=[] if passed else ["合成的未通过情况"]) for i,(s,passed) in enumerate(history)]
                path.write_text(json.dumps({"author":"builder","rounds":rows}),"utf8")
                try:
                    status=full_review.audit(path,("current",{"核对项"}))
                except ValueError:
                    return "拒绝"
                return "通过" if status is None else status["状态"]
            states=list(itertools.product(("current","other"),(True,False)))
            for n in range(4):
                for history in itertools.product(states,repeat=n):
                    if ("current",False) in history[:2]:
                        allowed="拒绝"  # 原问题未修订即拿同一快照继续送审
                    elif history[-2:]==(("current",True),)*2:
                        allowed="通过"
                    elif n==3 and history[-1][0]=="current":
                        allowed="待复核"
                    else:
                        allowed="拒绝"
                    self.assertEqual(outcome(history),allowed,history)


if __name__ == "__main__":
    unittest.main()
