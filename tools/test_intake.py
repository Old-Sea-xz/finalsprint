"""资料缺口回复、范围与合课重点的回归测试。"""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"finalsprint/scripts"))
import intake
from author_rows import Draft
from first_build import lock_inputs
from exam_plan import check_plan


class IntakeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/"chunks"
        self.root.mkdir()
        self.path = self.root/"intake.json"
        self.index = [{"source":n, "parts":["chunk"]} for n in
                      ("本期作业.pdf", "单片机测验.pdf", "旧卷.pdf", "下篇课件.pdf")]
        self.write("index.json", self.index)
        self.write("chunk", {"parts":[{"text":"存储器的地址通过译码器选择芯片。"}]})
        self.write("sources.json", {})
        with redirect_stdout(io.StringIO()):
            intake.begin(self.root)
        self.d = dict(status="answered", course="两门合课", scope={"上篇":[1], "下篇":[2,4]},
                      past="exclude", past_files=[3], distribution="practice",
                      focus=dict(files=[1], label="作业", quote="重点是作业", source="本次答疑"),
                      types=["简答"], questions=[dict(ask="公布分值了吗？",reply="没公布，按练习编")])
        self.plan = dict(teacher="答疑明确考简答", inferred="练习方案", sections=[dict(name="一、简答", types=["short_answer"])])
        self.course = dict(outline_nodes=[dict(id="n")], quiz_items=[
            dict(id="q",q_type="short_answer",source_ref="模拟卷 A",node_id="n")],
            mock_papers=[dict(title="A",minutes=10,total=5,questions=[dict(quiz_id="q",section="一、简答",points=5)])])

    def write(self, name, data):
        (self.root/name).write_text(json.dumps(data,ensure_ascii=False),"utf-8")

    def load(self, **overrides):
        self.write("intake.json",self.d | overrides)
        return intake.load(self.root)

    def test_no_work_before_actual_reply(self):
        with self.assertRaisesRegex(ValueError, "尚未"):
            intake.load(self.root)
        for status, replies in [("waiting", []), ("answered", []), ("sufficient", self.d["questions"])]:
            with self.assertRaises(ValueError):
                self.load(status=status, questions=replies)
        for token in ("", "  ", "超时", "待回复", "有说吗？", "待回复。", "超时，按默认继续", "没有收到回复", "有公布吗？", "未答", "未作答", "用户尚未作答", "用户还没回", "还未收到用户的回复"):
            with self.assertRaises(ValueError):
                self.load(questions=[dict(ask="有说吗？",reply=token)])
        with self.assertRaises(ValueError):
            self.load(questions=self.d["questions"]*3)
        self.assertEqual(self.load()["status"],"answered")
        for reply in ("未公布呢", "题量我也不知道呢", "资料就这些，按现有编译"):
            self.assertEqual(self.load(questions=[dict(ask="配分？",reply=reply)])["status"],"answered")
        with self.assertRaisesRegex(ValueError,"配分"):
            self.load(distribution="published")

    def test_single_current_source_without_questions(self):
        self.assertEqual(self.load(status="sufficient",scope={"课件":[4]},focus=None,
                                 questions=[],types=[])["status"],"sufficient")
        self.assertTrue(self.load(status="sufficient",scope={"题库":[2]},focus=None,questions=[]))

    def test_missing_and_invalid_sources(self):
        for edits in [dict(course=" "),dict(scope={"通知":[]}),dict(scope={"旧卷":[3]}),
                      dict(scope={"题库":[True]}),dict(scope={"教材":[10]}),dict(focus=self.d["focus"]|{"files":[2]}),
                      dict(scope={"上篇":[1],"下篇":[]},status="sufficient",questions=[])]:
            with self.subTest(edits=edits),self.assertRaises(ValueError):
                self.load(**edits)
        self.assertTrue(self.load(scope={"上篇":[1],"下篇":[]}))
        self.write("exam-plan.json",self.plan)
        with self.assertRaisesRegex(ValueError,"未覆盖"):
            check_plan(self.course,self.root)

    def test_no_lost_record_or_duplicate_fields(self):
        lock_inputs(self.root.parent,True)
        self.path.unlink()
        with self.assertRaisesRegex(ValueError,"记录丢失"):
            intake.load(self.root)
        self.path.write_text('{"status":"waiting","status":"sufficient"}','utf-8')
        with self.assertRaisesRegex(ValueError,"重复"):
            intake.load(self.root)

    def test_excluded_history_and_unspecified_marks(self):
        self.load(focus=None)
        self.write("exam-plan.json",self.plan)
        check_plan(self.course,self.root)
        self.write("exam-plan.json",self.plan|{"inferred":"均为教师要求"})
        with self.assertRaisesRegex(ValueError,"练习"):
            check_plan(self.course,self.root)
        self.write("exam-plan.json",self.plan)
        self.load(types=["选择","简答"])
        with self.assertRaisesRegex(ValueError,"题型"):
            check_plan(self.course,self.root)
        self.load()
        self.course["quiz_items"][0]["exam_refs"]=[{"exam_id":"去年"}]
        with self.assertRaisesRegex(ValueError,"往届"):
            check_plan(self.course,self.root)

    def test_missing_record_without_extraction_lock(self):
        self.path.unlink()
        with self.assertRaisesRegex(ValueError,"记录丢失"):
            check_plan(self.course,self.root)

    def test_reject_notice_only_or_blank(self):
        for s in ("","  ","考试题型：选择，简答，存储器设计，综合系统设计","考试题型有四类\n尚未公布题量","考试题型有四类\n不公布题量","题型：选择题、简答题、存储器设计、综合系统设计\n题量、配分及时间未公布","答案：1.A，2.B\n3.C，4.D","期末考试通知" + "\n" + "单选10题，每题2分"):
            self.write("chunk",{"parts":[{"text":s}]})
            with self.assertRaisesRegex(ValueError,"只有通知"):
                self.load()
        self.assertTrue(self.load(visual_files=[1,2]))
        self.write("chunk",{"parts":[{"text":"计算 2+5\n计算 4+6"}]})
        self.assertTrue(self.load())

    def test_full_name_not_path_and_mandatory_focus(self):
        self.index[1]["source"]="作业和测验/本期测验.pdf"
        self.write("index.json",self.index)
        with self.assertRaisesRegex(ValueError,"类别"):
            self.load(focus=self.d["focus"]|{"files":[2]})
        self.load()
        with self.assertRaisesRegex(ValueError,"重点原题"):
            check_plan({"quiz_items":[]},self.root)
        self.load(scope={"上":[1],"下":[]})
        with self.assertRaisesRegex(ValueError,"未覆盖"):
            check_plan({"quiz_items":[]},self.root)

    def test_published_requires_evidence_and_counts(self):
        self.plan["sections"][0]["name"]=self.course["mock_papers"][0]["questions"][0]["section"]="一、简答（共 5 分）"
        self.write("exam-plan.json",self.plan)
        self.load(distribution="published",focus=None,status="sufficient",questions=[])
        with self.assertRaisesRegex(ValueError,"完整公布"):
            check_plan(self.course,self.root)
        self.plan["sections"][0].update(count=1,each=5)
        self.write("exam-plan.json", self.plan|{"total":5,"minutes":10})
        check_plan(self.course,self.root)

    def test_flag_only_explicit_homework(self):
        self.index[1]["source"]="另一讲义/本期作业.pdf"
        self.write("index.json",self.index)
        d=Draft(self.index,{i:[{"text":"题干"}] for i in range(1,5)},intake=self.load())
        d.at="test"
        d.line("N",["n","接口","系统设计"])
        d.line("U",["u","概念","地址译码","1:1","-","从接口功能开始","怎样分址？","各区间应区分。"])
        d.card["lesson"]={"quiz_ids":[]}
        with self.assertRaisesRegex(ValueError,"往年"):
            d.ref("3:1")
        d.available.remove(4)
        with self.assertRaisesRegex(ValueError,"超出"):
            d.ref("4:1")
        for label in ("第一题 答案：单价","第1题（答：单价）","第1题（选B）"):
            with self.assertRaisesRegex(ValueError,"不可附答案"):
                d.line("J",["1:1",label,"简","解释接口功能。","交换信息。",
                        "接口负责适配。","N给出完整文字要求","N仅涉及接口职能定义"])
        for source in (1,2):
            d.line("J",[f"{source}:1","简答1","简",f"条件{source}，解释接口功能。","交换信息。",
                        "接口负责适配。","N给出完整文字要求","N仅涉及接口职能定义"])
        questions=d.course["quiz_items"]
        self.assertNotIn("地址译码",questions[0]["source_ref"])
        self.assertEqual(questions[0]["teacher_focus"]["quote"],"重点是作业")
        self.assertNotIn("teacher_focus",questions[1])
        intake.check(self.d,self.plan,d.course,self.index)
        questions[1]["teacher_focus"]=questions[0]["teacher_focus"]
        with self.assertRaisesRegex(ValueError,"重点"):
            intake.check(self.d,self.plan,d.course,self.index)


    def mixed(self):
        self.index[1].update(parts=["head.json","tail.json"],units=2)
        self.write("index.json",self.index)
        self.parts=[{"page":1,"text":"随堂测验4：\n请写出相邻两个脉冲的时间差。"},
                    {"page":2,"text":"课后作业 ５：\n请说明为什么电路需要\n同步时钟。\n随堂测验6：\n请写出计数器溢出的判别方法。"}]
        for name,part in zip(self.index[1]["parts"],self.parts):
            self.write(name,{"parts":[part]})
        self.item=dict(file=2,page=2,heading="课后作业5",excerpt="为什么电路需要同步时钟")
        self.d["focus"].update(files=[],items=[self.item])
        return self.load()

    def test_mixed_boundaries_and_options(self):
        from source_questions import scan
        stem="20 毫秒内哪一种信号会保持高电平？"
        data="课后作业\n一、单选题\n1. "+stem+"\nA. 输出始终保持低电平 B. 输入为高\n第 1 页\n"
        for header in ("课堂小测验","【课堂测验】","模拟题","讲义","授课讲义"):
            pages=[dict(page=1,text=data+header+"\n其他例子")]
            self.assertEqual(scan(2,pages)["2s1"]["options"][1],"B. 输入为高")
            item=dict(file=2,page=1,number=1,heading="课后作业",excerpt=stem)
            focus=intake.VerifiedFocus(dict(files=[],label="作业",items=[item]))
            intake.bind(focus,2,pages)
            q=dict(origin_file=2,stem=stem,q_type="mcq_single",options=["A. 输出始终保持低电平","B. 输入为高"],
                   source_ref="单选题　原题 001 · 单片机测验 第1页 课后作业第1题")
            self.assertIsNotNone(intake.focus_match(q,focus,self.index))
            self.assertIsNone(intake.focus_match(q|dict(q_type="mcq_multi"),focus,self.index))
            self.assertIsNone(intake.focus_match(q|dict(options=q["options"][::-1]),focus,self.index))
            item["excerpt"]="输出始终保持低电平"
            with self.assertRaisesRegex(ValueError,"重点"):
                intake.bind(focus,2,pages)
        pages=[dict(page=1,text="课后作业\n一、简答题\n1. 第一题\n答：甲\n2. 第二题\n答：乙")]
        self.assertEqual([v[-1] for v in intake.prompts(intake.headings(pages)[0])],["第一题","第二题"])

    def test_missing_mixed_headings(self):
        d=self.mixed()
        intake.mixed_headings(d,{2:self.parts})
        with self.assertRaisesRegex(ValueError,"重点混合材料 2:2"):
            intake.mixed_headings(d|dict(focus={k:v for k,v in d["focus"].items() if k!="items"}),{2:self.parts})
        # 课件正文提及、作业答案和非作业声明均不可据此标成重点。
        intake.mixed_headings(d,{2:[self.parts[0],dict(text="作业答案：\n作业通过课程群提交。\n非作业5：\n关于作业的说明")]})

    def test_only_one_mixed_original(self):
        record=self.mixed()
        d=Draft(self.index,{1:[dict(text="说明。")],2:self.parts},intake=record)
        d.at="mixed"
        d.line("N",["t","计数","时序"])
        d.line("U",["s","概念","时序","2:1","-","从信号开始","如何划分时序？","根据时钟划分。"])
        d.card["lesson"]={"quiz_ids":[]}
        for n,label,stem in [(1,"随堂测验4","请写出相邻两个脉冲的时间差。"),
                             (2,"课后作业5","请说明为什么电路需要同步时钟。"),
                             (2,"随堂测验6","请写出计数器溢出的判别方法。")]:
            d.line("J",[f"2:{n}",label,"简",stem,"由时钟确定。","对照时钟前沿。","N题面已说明信号名称","N仅需文字说明时序"])
        questions=d.course["quiz_items"]
        self.assertEqual(["teacher_focus" in q for q in questions],[False,True,False])
        q=questions[1]
        intake.check(record,self.plan,d.course,self.index)
        for replace in [dict(stem="这段文字与原件无关"),dict(source_ref=q["source_ref"].replace("第2页","第1页")),
                        dict(source_ref=q["source_ref"].replace("课后作业5","课后作业50")),
                        dict(teacher_focus={"quote":"重点","source":"推测"}),dict(teacher_focus=None)]:
            with self.subTest(replace=replace),self.assertRaisesRegex(ValueError,"重点"):
                intake.check(record,self.plan,dict(quiz_items=[q|replace]),self.index)
        intake.check(record,None,dict(quiz_items=questions[:1]),self.index,partial=True)
        with self.assertRaisesRegex(ValueError,"重点局部原题"):
            intake.check(record,None,dict(quiz_items=questions[:1]),self.index)
        with self.assertRaisesRegex(ValueError,"重点原题重复"):
            intake.check(record,None,dict(quiz_items=[q,q|{"id":"r"}]),self.index,partial=True)

    def test_reject_spurious_item(self):
        self.mixed()
        f=self.d["focus"]
        for edit in [dict(file=1),dict(file=True),dict(file=3),dict(file=8),dict(page=0),dict(page=True),
                     dict(page=3),dict(heading="随堂测验6"),dict(heading="课后作业"),dict(heading="课后作业6"),
                     dict(excerpt="脉冲"),dict(excerpt="请写出计数器溢出的判别方法"),dict(excerpt="请写出相邻两个脉冲的时间差"),
                     dict(number=True),dict(extra=42)]:
            with self.subTest(edit=edit),self.assertRaisesRegex(ValueError,"重点"):
                self.load(focus=f|dict(items=[self.item|edit]))
        for edit in [dict(label="测验"),dict(items=[]),dict(items=[self.item]*2),dict(items=True)]:
            with self.assertRaisesRegex(ValueError,"重点"):
                self.load(focus=f|edit)
        self.index[1]["source"]="作业与课堂练习.pdf"
        self.write("index.json",self.index)
        with self.assertRaisesRegex(ValueError,"重点"):
            self.load(focus=f|dict(files=[2]))
        for heading in ("非作业5","作业答案","作业讲评","课后作业5参考解答","测验作业不限"):
            self.write("tail.json",dict(parts=[dict(text=heading+"：\n"+self.item["excerpt"])]))
            with self.assertRaisesRegex(ValueError,"重点"):
                self.load(focus=f|dict(items=[self.item|dict(heading=heading)]))

    def test_multiple_numbers_and_parts(self):
        self.mixed()
        self.write("tail.json",{"parts":[{"section":2,"text":"课后作业5\n一、简答题\n1. 为什么电路需要同步时钟？\n2. 请估算时钟漂移的误差范围。\n参考答案：\n满足时序裕量的前提是时钟稳定。"}]})
        self.item.update(number=1)
        with self.assertRaisesRegex(ValueError,"第2题"):
            self.load()
        self.d["focus"]["items"].append(self.item|dict(number=2,excerpt="请估算时钟漂移的误差范围"))
        record=self.load()
        focus=record["focus"]
        stem=self.item["excerpt"]+"？"
        for ref in ("课后作业5第1题","简答题第1题"):
            q=dict(origin_file=2,stem=stem,source_ref=f"练习 · 单片机测验 第2段 {ref}")
            self.assertIsNotNone(intake.focus_match(q,focus,self.index))
            self.assertIsNone(intake.focus_match(q|dict(stem=stem+"替换了剩余条件"),focus,self.index))
            self.assertIsNone(intake.focus_match(q|dict(source_ref=q["source_ref"].replace("段","页")),focus,self.index))
            self.assertIsNone(intake.focus_match(q,focus,self.index,"J" if ref.startswith("简答") else "R"))
        for edit in [dict(number=2),dict(excerpt="请估算时钟漂移的误差范围"),
                     dict(excerpt="满足时序裕量的前提是时钟稳定")]:
            with self.assertRaises(ValueError):
                self.load(focus=focus|dict(items=[self.item|edit]))
        for text in ("课后作业5\n1. "+stem+"\n1. "+stem,"课后作业5\n1. "+stem+"\n课后作业5\n请说明时钟。"):
            self.write("tail.json",{"parts":[{"section":2,"text":text}]})
            with self.assertRaises(ValueError):
                self.load()
        self.index[1]["parts"]=["../chunk.json"]
        self.write("index.json",self.index)
        self.write("../chunk.json",{"parts":self.parts})
        with self.assertRaisesRegex(ValueError,"分片"):
            self.load()


if __name__ == "__main__":
    unittest.main()
