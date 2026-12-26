"""合成反例及已修复正例，元数据和问题都不绑定任何课程 ID。"""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import json
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"finalsprint/scripts"))
import course_lint
from full_review import audit
from author_rows import Draft

TEXT="""N|topic|信号分工|检查接收、传送和验证
U|u|辨析|数据接口|1:1|-|先认清信号路径|接口有哪些分工？|输入负责接收。~输出发送数据。~校验检查格式。
L|收到响应能确定帧没有错误吗？|模块要分工协作。|只收到数据而没有校验时不能确认。|输入成功不等于格式正确。|N角色可由输入输出区分
G|说明三种职责|比较输入、输出、校验三项|数据在总线和主机间传递，三个环节各完成什么？|输入接收数据，输出传送结果，校验判断帧是否合法。|N三个操作都由文字描述|输入~输出~校验
D|分工|输入|接收消息|输出|传送消息|校验|验证消息
Q|简|如何判断一次发送成功是否意味着接收端的帧正确？|需另行检查。|传输和内容校验功能不同。|N文本条件供判断|N解释无需额外图形
"""


class LintTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.file=self.root/"unit.txt"

    def lint(self,text,partial=False):
        self.file.write_text(text,"utf8")
        d=Draft([{"source":"讲义.txt"}],{1:[{"text":"接口收发消息。"},{"text":"考试时间120分钟"}]},
                intake={"scope":{"当前部分":[1]},"focus":None,"past":"unknown"})
        try:
            course_lint.parse(d,[self.file],partial=partial,complete=not partial,work=self.root)
        except ValueError:
            pass
        report=json.loads((self.root/"lint.json").read_text("utf8"))
        return {r["rule"] for r in report["items"] if r["severity"]=="error"}

    def test_name_list_and_real_references(self):
        self.assertEqual(self.lint(TEXT),set())
        self.assertIn("FS201",self.lint(TEXT.replace("1:1","1:2")))
        self.assertIn("FS101",self.lint(TEXT.replace("，校验判断帧是否合法","").replace("~校验\nD","\nD")))
        self.assertIn("FS101",self.lint(TEXT.replace("，校验判断帧是否合法","")))
        late=TEXT.replace("校验检查格式。","接着验证帧。")
        self.assertEqual(self.lint(late),set())
        self.assertIn("FS101",self.lint(late.replace("|校验|验证消息","|第三步|验证消息")))

    def test_only_paper_is_rejected_in_local_and_full_checks(self):
        body=TEXT.replace("Q|简|","P|paper|A|10|3|练习安排\nB|简答\nE|u|3|改为反证|简|")
        for partial in [True,False]:
            self.assertIn("FS104", self.lint(body,partial))

    def test_boundary_interpretations(self):
        old="片末先将未完成者回队，再接纳新到进程"
        new="时间片轮转，以下方法采用同时新到先入队"
        self.assertEqual(course_lint.boundary(old),False)
        self.assertEqual(course_lint.boundary(new),True)
        self.assertIsNone(course_lint.boundary("在片末时二者的入队先后按本题约定。"))
        example=TEXT.replace("辨析","算法").replace("只收到数据","输入两个请求⇒只收到数据")
        body=example.split("D|分工")[0]+"T|"+new+"\nS|初始|入队|不可遗漏\nS|处理|运行|检查时长\nS|完成|移出|检查残余\nQ|算|"+old+"。给定甲到达0服务1，求完成时刻。|1|无人竞争。|N题面单任务无需图|N直接写明运行时间\n"
        self.assertIn("FS301",self.lint(body))
        self.assertEqual(self.lint(body.replace(new,"片末入队按题目约定")),set())

    def test_missing_rubric_and_numeric_variant(self):
        body=TEXT+"P|p|A|60|5|练习安排\nB|简答\nE|u|5|替换新数据|简|汇总后怎样应答？|确认接收，发送校验结果。|独立发送应答。|N文字可读无需图|N按题意说明即可\n"
        self.assertEqual(self.lint(body),set())
        warnings=lambda: {x["rule"] for x in json.loads((self.root/"lint.json").read_text("utf8"))["items"]}
        self.assertTrue({"FS403","FS404"} <= warnings())
        self.lint(body.replace("替换新数据","由接收改为发送应答").replace("独立发送应答。","接收（2分），应答（3分）。"))
        self.assertFalse({"FS403","FS404"} & warnings())
        self.lint(body.replace("简|汇总后怎样应答？|确认接收，发送校验结果。", "单|汇总后怎样应答？|*发送结果~等待接收~跳过"))
        self.assertNotIn("FS404",warnings())

    def test_marked_point_totals(self):
        self.assertEqual(course_lint.marked_points("定位（1分）求解(1.5分)复核（0.5分）"),3)
        self.assertIsNone(course_lint.marked_points("任选两项。甲（1分）乙（1分）丙（1分）"))
        body=TEXT+"P|p|A|60|5|练习安排\nB|简答\nE|u|5|检查合并流程|简|如何根据主机的消息设计反向控制？|先接收（2分）再输出（2分）|说明设计步骤。|N明示输入输出信息|N按协议顺序说明即可\n"
        self.assertIn("FS401",self.lint(body))
        self.assertEqual(self.lint(body.replace("再输出（2分）","再输出（3分）")),set())


    def test_solution_and_explanation_scores_checked_separately(self):
        body=TEXT+"P|p|A|60|5|练习安排\nB|简答\nE|u|5|检查合并流程|简|汇总后怎样应答？|确认接收，发送校验结果。|接收（2分），应答（2分）。|N文字可读无需图|N按题意说明即可\n"
        self.assertIn("FS401",self.lint(body))
        self.assertEqual(self.lint(body.replace("应答（2分）","应答（3分）")),set())
        self.assertEqual(course_lint.marked_points("初始化（1分）。队列 3 分。判断（变量共 1 分）。"),5)
        self.assertEqual(course_lint.marked_points("格式（1分），状态（3分），共4分。"),4)
        self.assertEqual(course_lint.marked_points("格式（1分），状态（2分），共4分。"),3)
        for s in ["任选两项，甲（1分），乙（1分）","甲（1分）或乙（1分）","每项2分，甲（1分）乙（1分）"]:
            self.assertIsNone(course_lint.marked_points(s))

    def test_rubric_is_not_a_sum_of_every_number(self):
        points=course_lint.marked_points
        self.assertEqual(points("本题共5分。接收（2分），应答（3分）。"),5)
        self.assertEqual(points("通过线为60分，限时3分钟。按序（1分）。结果（2分）。"),3)
        self.assertEqual(points("评分标准如下。接收 2 分，整理 1 分，校验 1 分。"),4)
        self.assertIsNone(points("全部正确（5分），漏选（2分），错选（0分）。"))
        self.assertIsNone(points("本次得分85分，总成绩92分。"))
        self.assertIsNone(points("各档互斥。优（5分），良（3分），差（0分）。"))
        self.assertEqual(points("检测（1分），整理（1分），以上两项共2分，校验（3分）"),5)
        self.assertEqual(points("检测（1分），整理（1分），校验（3分），（上述三项共5分）"),5)

    def test_limits_in_conditions_are_not_score_caps(self):
        points=course_lint.marked_points
        self.assertEqual(points("下限大于2毫秒（2分），上限至多为5毫秒（2分）。"),4)
        self.assertEqual(points("40÷4（列式3分）=10杯（结果和单位2分）。"),5)
        for cap in ("最多得3分","至多为3分","最多两项","至多选二条"):
            self.assertIsNone(points(f"{cap}。甲（1分），乙（2分），丙（1分）。"))

    def test_score_distribution_and_endpoints(self):
        points=course_lint.marked_points
        self.assertEqual(points("总长度是10厘米。宽度、长度各2分，检验3分。"),7)
        self.assertEqual(points("甲、乙各1分。举例2分。列出三项属性共2分。"),6)
        self.assertEqual(points("首步（2分），第二步（1分），前两项共3分，核对（2分）。"),5)
        self.assertIsNone(points("每项酌情计分。"))
        self.assertEqual(course_lint.excess_tier("全对得4分，漏选得1分，错选得0分。",3),"4")
        self.assertIsNone(course_lint.excess_tier("全对得4分，漏选得1分，错选得0分。",4))
        self.assertTrue(course_lint.endpoint_rule("包含首末点。"))
        self.assertFalse(course_lint.endpoint_rule("起止点都不计入。"))
        self.assertTrue(course_lint.parameter_gap("说明距离从零增大对分类的影响。","甲是平移，乙是反射。"))
        self.assertFalse(course_lint.parameter_gap("说明距离从零增大对分类的影响。","若距离非零，分类会改变。"))

    def test_multilingual_spaces_and_unchanged_track(self):
        self.assertEqual(course_lint.fold("云　计  算"),"云计算")
        self.assertNotEqual(course_lint.fold("A B"),course_lint.fold("AB"))
        self.assertNotEqual(course_lint.fold("1 0"),course_lint.fold("10"))
        self.assertIn("FS304",self.lint(TEXT+"Q|简@记|现有四个信号每个5秒，求总时长。|4×5=20秒。|没有间隔故直接求和。|N给出信号及时长|N按次相加即可\n"))

    def test_rejected_unit_does_not_corrupt_neighbor_or_second_paper(self):
        rows=TEXT+TEXT[TEXT.index("U|"):].replace("U|u|","U|v|").replace("1:1","1:3")
        rows+="P|p|A|60|3|练习安排\nB|简答\nE|v|3|流程|简|汇总步骤？|先确认|核查|N不需要图示|N按题意解释\n"
        self.assertEqual(self.lint(rows),{"FS201"})
        self.assertEqual(len(json.loads((self.root/"lint.json").read_text("utf8"))["items"]),1)

    def test_ambiguous_aggregate_steps(self):
        self.assertNotEqual(course_lint.magnitude("逐点求绝对误差再求和"),course_lint.magnitude("先求和，最后取绝对值"))
        self.assertEqual(course_lint.magnitude("并非对各带符号的偏差求和"),None)
        self.assertEqual(course_lint.magnitude("各残差带符号相加"),"带符号求和")
        q={"q_type":"mcq_single","answer":"B","options":["A. 反例","B. 正确观点"],"stem":"哪项正确？"}
        self.assertEqual(course_lint.assertions(q),["正确观点"])
        for stem in ("哪项不正确？","哪项是错的？","哪项不对？","哪项不合理？"):
            self.assertEqual(course_lint.assertions(dict(q,stem=stem)),[])

    def test_limit_and_variation(self):
        self.assertEqual(course_lint.thresholds("读数不超过5度不报警。"),{("5度","触发"):False})
        self.assertEqual(course_lint.thresholds("恰好为5度时，报警。"),{("5度","触发"):True})
        self.assertEqual(course_lint.thresholds("持续时间不小于8毫秒保留。"),{("8毫秒","保留"):True})
        self.assertEqual(course_lint.thresholds("恰好等于8毫秒时丢弃。"),{("8毫秒","保留"):False})
        self.assertEqual(course_lint.thresholds("切勿认为等于5度就报警"),{})
        self.assertEqual(course_lint.thresholds("大于等于12分通过"),{("12分","达标"):True})
        self.assertEqual(course_lint.thresholds("大于12分通过"),{})
        self.assertEqual(course_lint.thresholds("不等于12分通过"),{})
        shape=course_lint.numeric_shape
        prompt="测量三组样品5、7、8，请求每个样品与给定目标的距离。"
        self.assertIsNotNone(shape(prompt))
        self.assertEqual(shape(prompt),shape(prompt.replace("5、7、8","3、5、6")))
        self.assertNotEqual(shape(prompt),shape(prompt.replace("距离","距离之和")))

    def test_temporary_boundary_and_explanation_are_checked_independently(self):
        c={"id":"u","recall":["平常恰好5度时不报警。"],"lesson":{"principle":"","quiz_ids":["q"]}}
        q={"q_type":"mcq_single","answer":"B","options":["A. 恰好5度不报警","B. 恰好5度报警"],
           "stem":"临时规定达到5度时立即报警。下列哪项正确？","explanation":"恰好5度也报警。"}
        issues=[]
        def record(rule,key,msg,at):
            issues.append(rule)
        course_lint.check_statements(c,{"q":q},record,{})
        self.assertFalse(issues)
        q["explanation"]="恰好5度不报警。"
        course_lint.check_statements(c,{"q":q},record,{})
        self.assertEqual(issues,["FS301"])
        q.update(stem="本题沿用通常规则。下列哪项正确？",explanation="需看是否包含端点。")
        course_lint.check_statements(c,{"q":q},record,{})
        self.assertEqual(issues,["FS301","FS301"])

    def test_prompt_tells_cloze_answer(self):
        q="Q|填|应答码表示本次结果，接收端反馈的字段名为___。|应答码|能追踪状态。|N文字即可判断|N无需图示即可解释\n"
        self.assertEqual(self.lint(TEXT+q),set())
        findings=json.loads((self.root/"lint.json").read_text("utf8"))["items"]
        self.assertEqual([(r["rule"],r["severity"]) for r in findings],[("FS105","warning")])


class BudgetTests(unittest.TestCase):
    def test_invalid_evidence_and_final_corrections(self):
        with TemporaryDirectory() as d:
            f=Path(d)/"rounds.json"
            def run(rows,**kw):
                f.write_text(json.dumps(dict(author="base",rounds=rows,**kw)),"utf8")
                return audit(f,("a"*64,{"first","other"}))
            def row(n):
                return dict(reviewer=str(n),fingerprint="a"*64,issues=[],
                            checks={"first":f"第{n}轮新的核验记录","other":f"第{n}轮独立题面核验"})
            r,s=row(1),row(2)
            self.assertIsNone(run([r,s]))
            with self.assertRaises(ValueError):run([r,s|{"checks":dict(zip(s["checks"],reversed(list(r["checks"].values()))))}])
            with self.assertRaises(ValueError):run([r,s|{"checks":s["checks"]|{"other":"第1 轮 新 的 核验 记录"}}])
            with self.assertRaises(ValueError):run([r|{"fingerprint":""},s,row(3)])
            with self.assertRaises(ValueError):run([r,s|{"reviewer":" ba se "}])
            missed=[row(i)|{"fingerprint":str(i)*64,"issues":["需要修正的主题内容"]} for i in (1,2,3)]
            changes=dict(before="3"*64,after="a"*64,reviewer="target",resolutions=["核对修正部分的独立结果"])
            with self.assertRaises(ValueError):run(missed)
            for edit in (dict(reviewer="2"),dict(after="f"*64),dict(resolutions=[]),dict(before="2"*64)):
                with self.assertRaises(ValueError):run(missed,repairs=changes|edit)
            self.assertEqual(run(missed,repairs=changes)["状态"],"待复核")
            with self.assertRaises(ValueError):audit(f,("a"*64,{"first","other"}),True)


if __name__=="__main__":
    unittest.main()
