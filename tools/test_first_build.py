import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"finalsprint/scripts"))
import inspect_inputs,check_answers,figure_review,check_links
from author_rows import Draft, judgement, choice
from compile_batch import checked_pages, minimum_gaps, measure
from first_build import compile_rows, reading, lock_inputs
from review_brief import read

SAMPLE="""N|cost|采购与结算|如何从报价求账单总额？
H|1:1|独立包装
U|amount|概念|单价|1:1|-|求总额先区分计量口径|单价是什么？|单价是一单位货品的价格。
L|每盒4元是总价吗？|总额还与盒数有关。|只买一盒才同价。|计价单位须统一。|N计价定义与单位均为文字
G|区分报价|说清单位|按斤报价能直接当每公斤价吗？|不能，一公斤含两斤。|N只需识别单位
Q|单|什么是单价？|*每瓶2元~整批8元~共3瓶|每瓶是一个销售单位。|N价格单位见选项|N文字区分整批
U|bill|算法|总价|1:2|amount|用单价求总额|如何计算同价商品总额？|总价等于单价乘件数。
L|买两本书需付多少？|相同价格重复相加等于乘法。|每本5元，买2本共多少元？⇒5×2=10元。|折扣会改变结算价。|N同价乘法一步即可
T|每件同价
S|定价|找每件价格|不取批发价
S|核数|数件数|统一盒数
S|相乘|相乘得总价|检查币种
G|按件结算|列乘法和元|每件2元，3件共多少？|2×3=6元。|N两个数值已给齐
Q|算|每杯4元，7杯共多少？|4×7=28元。|按杯为单位，四元重复七次。|N杯数与单价齐全|N一次乘法即得
P|pa|原创题 A|10|5|练习迁移
B|一、计算
E|bill|5|反求数量|算|每杯4元，付40元，共买几杯？|列式40÷4（3分），结果为10杯（2分）。|总额除以单价得杯数。|N条件是总额与价|N除法可独立核验
"""

class FirstBuildTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w=Path(tmp.name)
        self.src=self.w/"example.txt"
        self.src.write_text("独立包装\n单价乘数量","utf8")
        (self.w/"rows").mkdir()
        self.file=self.w/"rows"/"01.txt"
        self.file.write_text(SAMPLE,"utf8")
        (self.w/"methods.txt").write_text("bill|1:2|按件列乘除，标出单位并逆运算","utf8")
        (self.w/"player.json").write_text('{"favorites":true,"compute":true,"flashcards":true}',"utf8")
        with contextlib.redirect_stdout(io.StringIO()):
            inspect_inputs.inspect(self.src,self.w/"chunks")
        self.index,self.pages=checked_pages(self.w,self.src)
        (self.w/"chunks/exam-plan.json").write_text(json.dumps(dict(
            teacher="未提供",inferred="按例题出卷",sections=[dict(name="一、计算",types=["calculation"])])),"utf8")

    def build(self,trial=False,minimum=()):
        with contextlib.redirect_stdout(io.StringIO()):
            compile_rows(self.w,self.index,self.pages,"author",minimum,trial,expected_papers=1)

    def test_stable_practice_labels_do_not_resign(self):
        from first_build import keep_numbering, practice_numbers, verify_handoff_inputs
        from check_answers import tasks
        lock_inputs(self.w,True)
        self.build()
        old=read(self.w/"course.json")
        with tempfile.TemporaryDirectory() as tmp:
            import shutil
            dest=Path(tmp)
            for p in ("rows","chunks"):
                shutil.copytree(self.w/p,dest/p)
            (dest/"chunks/figures.json").unlink()
            for p in ("methods.txt","player.json","extraction.json"):
                shutil.copy2(self.w/p,dest/p)
            keep_numbering(dest,self.w)
            keep_numbering(dest,self.w)
            self.assertEqual(len(practice_numbers(dest)),2)
            insert="Q|单|哪一项按箱报价？|*每箱19元~每粒2元~一共3箱|只有前者给出整箱的单价。|N商品计量口径明确|N只判断每箱这个限定词\n"
            (dest/"rows/01.txt").write_text(SAMPLE.replace("U|bill",insert+"U|bill"),"utf8")
            with self.assertRaisesRegex(ValueError,"keep-numbering"):
                compile_rows(dest,self.index,self.pages,"author",(),False,expected_papers=1)
            table=dest/"practice-numbers.json"
            valid=table.read_text('utf8')
            table.write_text('{"q_x":5}','utf8')
            with self.assertRaisesRegex(ValueError,"其他编号表"):
                compile_rows(dest,self.index,self.pages,"author",(),False,expected_papers=1,previous=self.w)
            table.write_text(valid,'utf8')
            with contextlib.redirect_stdout(io.StringIO()):
                compile_rows(dest,self.index,self.pages,"author",(),False,expected_papers=1,previous=self.w)
            c=read(dest/"course.json")
            self.assertEqual(c["quiz_items"][2],old["quiz_items"][1])
            self.assertIn("003",c["quiz_items"][1]["source_ref"])
            self.assertEqual(c["mock_papers"],old["mock_papers"])
            self.assertEqual(dict(tasks(old,{})),dict(tasks(c,{})))
            c["quiz_items"][2]["answer"]="29元"
            self.assertNotEqual(dict(tasks(old,{})),dict(tasks(c,{})))
            verify_handoff_inputs(dest)
            for bad in ('{"q_a":1,"q_a":2}','{"q_A":true}','{"q_a":1,"q_b":1}','{"q_a":-1}','{"e_m":3}'):
                (dest/"practice-numbers.json").write_text(bad,"utf8")
                with self.assertRaises(ValueError):
                    practice_numbers(dest)
                with self.assertRaises(ValueError):
                    verify_handoff_inputs(dest)
            table.write_text(valid,'utf8')
            with self.assertRaisesRegex(ValueError,"已交接目录"):
                keep_numbering(dest,self.w)
            verify_handoff_inputs(dest)
            with tempfile.TemporaryDirectory() as tmp2:
                (Path(tmp2)/"extraction.json").write_text('{}','utf8')
                with self.assertRaisesRegex(ValueError,"原始分片不一致"):
                    keep_numbering(Path(tmp2),self.w)
            with self.assertRaisesRegex(ValueError,"已交接目录"):
                keep_numbering(self.w,dest)
            verify_handoff_inputs(self.w)

    def test_new_judgements_preserve_meaning(self):
        for n in range(20):
            for raw,right in [("正确~*错误","B"),("错误~*正确","A")]:
                self.assertEqual(choice(raw,str(n),False,"说明理由"),(["A. 正确","B. 错误"],right))
        self.assertEqual(choice("错误~*正确","id",False,"原题",True),(["A. 错误","B. 正确"],"B"))

    def test_delta_compares_individual_format_sources(self):
        from review_delta import format_guard
        self.build()
        c=read(self.w/"course.json")
        entries=read(self.w/"answers.json")
        old=read(self.w/"format-plan.json")
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)
            rules=(self.w/"methods.txt").read_text('utf8')
            def kept(plan,text=rules):
                (dest/"format-plan.json").write_text(json.dumps(plan),"utf8")
                (dest/"methods.txt").write_text(text,'utf8')
                test=format_guard(self.w,dest,c)
                return [r["id"] for r in entries if test(r["id"],r)]
            self.assertEqual(len(kept(old)),len(entries))
            self.assertEqual(kept(old,rules.rstrip()+"，标明单位"),[])
            self.assertEqual(kept({}),[])
            key=entries[0]["id"]
            self.assertEqual(kept({**old,key:dict(old[key],location="第20页")}),[r["id"] for r in entries[1:]])
            self.assertEqual(kept(old,rules.rstrip()+'\n'+key+'|1:1|新依据'),[r["id"] for r in entries[1:]])

    def test_teacher_plan_applies_to_both_papers(self):
        from exam_plan import check_plan
        chunks=self.w/"chunks"
        path=chunks/"exam-plan.json"
        rule=dict(name="计算题",types=["calculation"],count=1,each=5,points=5)
        spec=dict(teacher="通知第1页",inferred="无",minutes=10,total=5,sections=[rule])
        path.write_text(json.dumps(spec),"utf8")
        papers=[dict(title=name,minutes=10,total=5,questions=[
            dict(section="计算题",points=5,quiz_id=name)]) for name in "AB"]
        course=dict(mock_papers=papers,outline_nodes=[dict(id="n")],
                    quiz_items=[dict(id=k,node_id="n",q_type="calculation") for k in "AB"])
        check_plan(course,chunks)
        for item,key,value in [(papers[1],"minutes",20),(papers[1],"total",6),
                               (papers[1]["questions"][0],"section","简答题"),
                               (course["quiz_items"][1],"q_type","short_answer")]:
            old=item[key]
            item[key]=value
            with self.assertRaisesRegex(ValueError,"B "):
                check_plan(course,chunks)
            item[key]=old
        for change in ({"excluded":["n"]},{"teacher":""},*[{"sections":[dict(rule,**{key:2})]}
                        for key in ("count","each","points")]):
            path.write_text(json.dumps(dict(spec,**change)),"utf8")
            with self.assertRaises(ValueError):
                check_plan(course,chunks)
        path.unlink()
        with self.assertRaisesRegex(ValueError,"缺少"):
            check_plan(course,chunks)

    def test_complete_course_needs_two_papers(self):
        for trial in (True,False):
            with self.assertRaisesRegex(ValueError,"要求 2 套"), contextlib.redirect_stdout(io.StringIO()):
                compile_rows(self.w,self.index,self.pages,"author",[],trial)
        self.assertFalse((self.w/"course.json").exists())

    def test_preflight_errors(self):
        from first_build import chapter
        for a,b in [("按斤报价能直接当每公斤价吗？","什么是单价？"),
                    ("*每瓶2元","*每瓶2元 答案：A")]:
            self.file.write_text(SAMPLE.replace(a,b),"utf8")
            with contextlib.redirect_stdout(io.StringIO()),self.assertRaises(ValueError):
                chapter(self.w,self.index,self.pages,self.file.name)
        for a,b in [("B|一、计算","B|一、简答题"),("每瓶是一个销售单位。","7×8=56元。"),
                    ("不能，一公斤含两斤。","4÷2=2。"),("只买一盒才同价。","一共支付 3×7=21 元。")]:
            self.file.write_text(SAMPLE.replace(a,b),"utf8")
            with self.subTest(change=b),self.assertRaises(ValueError):
                self.build()

    def test_algorithm_mixed_question_tracks(self):
        from draft_checkpoints import check
        from first_build import chapter
        extra="Q|单@记|总价与单价的关系是什么？|相等~*同价时总价等于单价乘件数~无关|每件等价才可直接相乘。|N考查同价定义即可|N按适用条件比较三项\n"
        paper="E|bill|5|换问计价条件|简@记|不同商品单价不同时能直接相乘吗？|不能。|分项求总价再相加。|N只问规则适用条件|N计价口径可直接说明\n"
        one=SAMPLE.split("P|pa|")[0]+extra
        two="P|pa|原创题 A|10|5|练习迁移\nB|一、简答题\n"+paper
        self.file.write_text(one,"utf8")
        (self.w/"rows/99.txt").write_text(two,"utf8")
        lock_inputs(self.w,create=True)
        spec=self.w/"chunks/exam-plan.json"
        plan=read(spec)
        plan["sections"]=[dict(name="一、简答题",types=["short_answer"])]
        spec.write_text(json.dumps(plan),"utf8")
        with contextlib.redirect_stdout(io.StringIO()):
            check(self.w,self.index,self.pages,chapter)
        self.build()
        quiz=read(self.w/"course.json")["quiz_items"]
        self.assertEqual([q["track"] for q in quiz],["memory","compute","memory","memory"])
        self.assertEqual(quiz[1]["linked_template_id"],"bill")
        self.assertTrue(all("linked_template_id" not in q for q in quiz[2:]))
        self.assertEqual(len(read(self.w/"blind.json")),3)
        self.file.write_text(one.replace("单@记","单@bill"),"utf8")
        old=Draft(self.index,self.pages).read_all([self.file])["quiz_items"][-1]
        self.assertEqual(old["track"],"compute")
        for key in ("id","options","answer","source_ref"):
            self.assertEqual(old[key],quiz[2][key])

    def test_forbid_memory_override_for_worked_questions(self):
        from review_brief import needs_template
        for t in ("算","画","码"):
            self.file.write_text(SAMPLE.replace("|算|","|"+t+"@记|"),"utf8")
            with self.assertRaisesRegex(ValueError,"@记"):
                self.build(True)
        self.file.write_text(SAMPLE.replace("Q|算|","Q|简@记|").replace("4×7=28元。","@[x 4 7]"),"utf8")
        with self.assertRaisesRegex(ValueError,"运算指令"):
            self.build(True)
        self.file.write_text(SAMPLE.replace("Q|算|","Q|简@记|"),"utf8")
        with self.assertRaises(ValueError):
            self.build()
        for task in ("请推导总价公式","证明该循环终止。","逐步跟踪进程状态","手工模拟算法","补写伪代码","对伪代码进行纠错",
                     "跟踪下列伪代码","逐行跟踪伪代码","纠错给定伪代码","找出下列伪代码的错误并修复","请指出下面伪代码的逻辑错误","已知伪代码，列出每轮变量的值"):
            self.assertTrue(needs_template(task,""),task)
        for label in ("伪代码是什么？","证明方法有哪些？","如何区分证明题与计算题？","这条公式适用于什么范围？","给出伪代码的定义","写出伪代码的特点"):
            self.assertFalse(needs_template(label,""),label)

    def test_question_focus_is_explicit(self):
        tag="F|1:1|独立包装\n"
        self.file.write_text(SAMPLE.replace("U|bill",tag+"U|bill"),"utf8")
        self.build()
        quizzes=read(self.w/"course.json")["quiz_items"]
        self.assertEqual(quizzes[0]["teacher_focus"],dict(quote="独立包装",source="example.txt 第1段"))
        self.assertFalse(any("teacher_focus" in q for q in quizzes[1:]))
        for raw in (tag+SAMPLE,SAMPLE+tag,SAMPLE.replace("U|bill",tag*2+"U|bill"),
                    SAMPLE.replace("U|bill",tag.replace("独立","集中")+"U|bill"),
                    SAMPLE.replace("U|bill",tag.replace("独立包装","↵")+"U|bill"),
                    SAMPLE.replace("U|bill",tag.replace("1:1","1:1-2")+"U|bill")):
            self.file.write_text(raw,"utf8")
            with self.assertRaises(ValueError):
                Draft(self.index,self.pages).read_all([self.file])

    def test_delivery_pair(self):
        import delivery
        import validate_and_pack as vp
        from unittest.mock import patch
        lock_inputs(self.w,True)
        self.build()
        with contextlib.redirect_stdout(io.StringIO()):
            files=delivery.preview(self.w,1)
        pkg=self.w/files["frev"]
        web=self.w/files["html"]
        manifest=vp.check_archive(pkg,True)
        self.assertIn("待复核",manifest["title"])
        self.assertTrue(manifest["course_id"].startswith("preview-"))
        self.assertEqual(pkg.stem,web.stem)
        delivery.verify_html(web,pkg.read_bytes())
        with self.assertRaises(ValueError):
            delivery.verify_html(web,pkg.read_bytes()+b"bad")
        self.assertFalse((self.w/"full.json").exists())
        bad=self.w/"bad.html"
        bad.write_bytes(b'<title>Demo</title>'+delivery.SLOT+b'QQ==";')
        original=(web.read_bytes(),pkg.read_bytes())
        for source in (web,bad):
            with self.assertRaises(ValueError):
                delivery.preview(self.w,1,source)
            self.assertEqual(original,(web.read_bytes(),pkg.read_bytes()))
        web.write_bytes(delivery.make_html(delivery.local_player(),b"other","</title><script>"))
        self.assertNotIn(b'</title><script>',web.read_bytes())
        with self.assertRaisesRegex(ValueError,"不一致"):
            delivery.preview(self.w,1)
        web.write_bytes(original[0])
        saved=delivery.os.replace
        def fail_once(src,dst):
            if Path(dst)==pkg and Path(src).suffix==".part":
                raise PermissionError("in use")
            saved(src,dst)
        with patch.object(delivery.os,"replace",side_effect=fail_once),self.assertRaises(PermissionError):
            delivery.preview(self.w,1)
        self.assertEqual(original,(web.read_bytes(),pkg.read_bytes()))
        self.file.write_text("changed","utf8")
        with self.assertRaisesRegex(ValueError,"交接材料"):
            delivery.preview(self.w,1)

    def test_offline_handoff(self):
        import delivery, first_build
        lock_inputs(self.w,True)
        self.file.write_text(SAMPLE.split("P|pa|",1)[0],"utf8")
        (self.w/"chunks/exam-plan.json").unlink()
        with contextlib.redirect_stdout(io.StringIO()):
            compile_rows(self.w,self.index,self.pages,"author",[],False,expected_papers=0)
            first_build.handoff(self.w,self.src,[],0)
        record=read(self.w/"handoff.json")
        self.assertTrue(record["pending"])
        files=record["delivery"]
        delivery.verify_html(self.w/files["html"],(self.w/files["frev"]).read_bytes())

    def test_compile_and_handoff(self):
        reading(self.w,self.index,self.pages)
        self.assertIn("[1:2] 单价乘数量",(self.w/"reading/001-001.txt").read_text("utf8"))
        self.build(True)
        self.assertFalse((self.w/"course.json").exists())
        self.build()
        c=read(self.w/"course.json")
        self.assertEqual(measure(c),dict(units=2,checks=2,practice=2,templates=1,papers=1,per_paper=1,points=5))
        self.assertEqual(len(figure_review.verify(c,{},self.w/"chunks/figures.json")),10)
        blind=read(self.w/"blind.json")
        self.assertEqual(len(blind),4)
        self.assertTrue(all("stem" in x and set(x)<={"stem","q_type"} for x in blind.values()))
        self.assertNotIn('10元',str(blind))
        self.assertNotIn('10杯',str(blind))
        self.assertIn("5×2=10元",c["derivation_chains"][0]["lesson"]["example"])
        with self.assertRaises(ValueError):
            check_links.audit(c,self.w/"review.tsv")
        rows=read(self.w/"answers.json")
        self.assertTrue(all(x["fingerprint"] and not x["decision"] for x in rows))
        with self.assertRaisesRegex(ValueError,"reviewer"):
            check_answers.verify(c,{},rows)
        c["quiz_items"][1]["answer"]="0元"
        with self.assertRaisesRegex(ValueError,"已变"):
            check_answers.verify(c,{},rows)
        with self.assertRaisesRegex(ValueError,"覆盖"):
            self.build()

    def test_specific_format(self):
        methods=self.w/"methods.txt"
        standard=methods.read_text("utf8").rstrip()+"\n"
        methods.write_text(standard+"例题/not_found|1:1|先确认单价\n","utf8")
        with self.assertRaisesRegex(ValueError,"不存在"):
            self.build()
        methods.write_text(standard+"例题/bill|1:1|先确认单价\n","utf8")
        self.build()
        formats=read(self.w/"format-plan.json")
        self.assertIn("先确认单价",formats["例题/bill"]["pattern"])
        self.assertEqual(len([k for k,v in formats.items() if "先确认单价" in v["pattern"]]),1)

    def test_resume_bound_to_all_material(self):
        from first_build import verify_handoff_inputs
        self.build()
        verify_handoff_inputs(self.w)
        for relative in ("rows/01.txt","blind.json","methods.txt","player.json","review.tsv",
                         "chunks/figures.json","chunks/exam-plan.json","format-plan.json","answers.json"):
            file=self.w/relative
            old=file.read_bytes()
            file.write_bytes(old+b" ")
            with self.subTest(changed=relative), self.assertRaises(ValueError):
                verify_handoff_inputs(self.w)
            file.unlink()
            with self.subTest(removed=relative), self.assertRaises(ValueError):
                verify_handoff_inputs(self.w)
            file.write_bytes(old)
        verify_handoff_inputs(self.w)

    def test_checkpoint_batch(self):
        from draft_checkpoints import check
        from first_build import chapter
        lock_inputs(self.w,create=True)
        one,two=SAMPLE.split("P|pa|")
        two="P|pa|"+two
        paper=self.w/"rows"/"99.txt"
        result=self.w/"checkpoints.json"
        calls=[]
        def validator(w,index,pages,name,**kw):
            calls.append(name)
            return chapter(w,index,pages,name,**kw)
        def batch():
            with contextlib.redirect_stdout(io.StringIO()):
                return check(self.w,self.index,self.pages,validator)
        self.file.write_text(one.replace("*每瓶","每瓶"),"utf8")
        paper.write_text(two.replace("10|5|练习","10|4|练习"),"utf8")
        with self.assertRaises(ValueError):
            batch()
        self.assertEqual(read(result)["failed"],["01.txt","99.txt"])
        calls.clear()
        with self.assertRaises(ValueError):
            batch()
        self.assertEqual(calls,[])
        self.assertEqual(read(result)["failed"],["01.txt","99.txt"])
        self.file.write_text(one,"utf8")
        paper.write_text(two,"utf8")
        self.assertEqual(batch()["checked"],["01.txt","99.txt"])
        self.assertEqual(batch()["reused"],["01.txt","99.txt"])
        plan=self.w/"chunks/exam-plan.json"
        original=plan.read_text("utf8")
        plan.write_text('{"teacher":"重复",'+original[1:],"utf8")
        with self.assertRaises(ValueError):
            batch()
        self.assertIn("重复字段",str(read(result)["chapters"]["99.txt"]["issues"]))
        plan.write_text(json.dumps({**json.loads(original),"minutes":9}),"utf8")
        with self.assertRaises(ValueError):
            batch()
        self.assertEqual(read(result)["failed"],["99.txt"])
        self.assertEqual(read(result)["reused"],["01.txt"])
        plan.unlink()
        with self.assertRaises(ValueError):
            batch()
        self.assertIn("缺少",str(read(result)["chapters"]["99.txt"]["issues"]))
        plan.write_text(original,"utf8")
        self.assertEqual(batch()["checked"],["99.txt"])
        paper.write_text(two.replace("反求数量","反推杯数"),"utf8")
        self.assertEqual(batch()["checked"],["99.txt"])
        self.file.write_text(one.replace("买两本书","买两册书"),"utf8")
        self.assertEqual(batch()["checked"],["01.txt","99.txt"])
        result.write_text("bad","utf8")
        self.assertEqual(batch()["checked"],["01.txt","99.txt"])
        self.assertFalse((self.w/"course.json").exists())
        self.assertFalse((self.w/"answers.json").exists())
        self.assertFalse((self.w/"review.tsv").exists())
        # 全量首编独立检查，不能跳过正式校验。
        self.file.write_text(one.replace("4×7=28元。",""),"utf8")
        with self.assertRaises(ValueError):
            self.build()

    def test_checkpoint_combined_chapter_and_cross_chapter_paper(self):
        from draft_checkpoints import check
        from first_build import chapter
        left,right=SAMPLE.split("U|bill|")
        self.file.write_text(left,"utf8")
        mixed=self.w/"rows/02.txt"
        part="N|sum|结算|按盒收款时怎样求和？\nU|bill|"+right
        ext="E|amount|1|检验计价单位|简|价格标成每盒二元，按箱结算还缺什么？|每箱盒数。|包装量决定换算。|N包装关系可文字表示|N只需列缺失量\n"
        mixed.write_text(part.replace("10|5|练习","10|6|练习")+ext,"utf8")
        spec=self.w/"chunks/exam-plan.json"
        plan=read(spec)
        plan["sections"][0]["types"].append("short_answer")
        spec.write_text(json.dumps(plan),"utf8")
        lock_inputs(self.w,create=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check(self.w,self.index,self.pages,chapter)["failed"],[])
            self.build(trial=True)
            mixed.write_text(mixed.read_text("utf8").replace("E|amount|","E|missing|"),"utf8")
            with self.assertRaises(ValueError):
                check(self.w,self.index,self.pages,chapter)
            self.assertEqual(read(self.w/"checkpoints.json")["failed"],["02.txt"])

    def test_cross_checks_include_cached_questions_and_practice(self):
        from draft_checkpoints import check
        from first_build import chapter
        lock_inputs(self.w,create=True)
        rows,paper=SAMPLE.split("P|pa|")
        exam=self.w/"rows/99.txt"
        ask="每袋有4个独立单元，购买7袋后共有多少个单元？"
        rows=rows.replace("每杯4元，7杯共多少？",ask)
        self.file.write_text(rows,"utf8")
        def batch():
            with contextlib.redirect_stdout(io.StringIO()):
                return check(self.w,self.index,self.pages,chapter)
        def set_exam(s):
            exam.write_text("P|pa|"+paper.replace("每杯4元，付40元，共买几杯？",s),"utf8")
        set_exam(ask)
        for run in range(2):
            with self.assertRaises(ValueError):
                batch()
            data=read(self.w/"checkpoints.json")
            self.assertEqual(data["cross_errors"][0]["rule"],"FS403")
            self.assertEqual(data["failed"],["99.txt"])
            if run:
                self.assertEqual(data["checked"],[])
        set_exam(ask.replace("7袋","9袋"))
        self.assertEqual(batch()["reused"],["01.txt"])
        item,=read(self.w/"lint.json")["items"]
        self.assertEqual((item["rule"],item["severity"]),("FS403","warning"))
        set_exam("收42元，单价6元，共售出多少袋？")
        self.assertEqual(batch()["failed"],[])
        self.assertEqual(read(self.w/"lint.json")["items"],[])
        self.file.write_text(rows.replace("T|每件同价","T|每件同价|sum=price*count"),"utf8")
        with self.assertRaises(ValueError):
            batch()
        self.assertEqual(read(self.w/"checkpoints.json")["cross_errors"][0]["rule"],"FS304")
        code="Q|码@bill|写出检查件数再求金额的伪代码。|若件数小于零则拒绝，否则返回件数乘单价。|排除非法输入。|N只需数值条件|N一个分支可以说明\n"
        peer=self.w/"rows/02.txt"
        peer.write_text(rows.split("U|bill|")[0].replace("N|cost|","N|other|").replace("U|amount|","U|check|").replace("什么是单价？","零售时如何辨认单价？").replace("按斤报价能直接当每公斤价吗？","标价按斤能否直接按公斤结算？")+code,"utf8")
        self.assertEqual(batch()["failed"],[])
        self.assertEqual(batch()["checked"],[])
        peer.unlink()
        with self.assertRaises(ValueError):
            batch()
        data=read(self.w/"checkpoints.json")
        # 删除专题导致依赖完整专题表的试卷重验，模板章仍命中缓存。
        self.assertEqual(data["checked"],["99.txt"])
        self.assertEqual(data["reused"],["01.txt"])
        self.assertEqual(data["cross_errors"][0]["rule"],"FS304")

    def test_cache_reports_other_errors_and_repeated_stems_together(self):
        from draft_checkpoints import check
        from first_build import chapter
        lock_inputs(self.w,create=True)
        rows,paper=SAMPLE.split("P|pa|")
        self.file.write_text(rows,"utf8")
        repeated="P|pa|"+paper.replace("每杯4元，付40元，共买几杯？","每杯4元，7杯共多少？")
        unrelated="P|pb|"+paper.replace("原创题 A","原创题 B").replace("按杯","每个").replace("总额除以单价得杯数。","确定目标（2分）除法（1分）。")
        (self.w/"rows/90.txt").write_text(repeated,"utf8")
        (self.w/"rows/91.txt").write_text(unrelated,"utf8")
        for i in range(2):
            with contextlib.redirect_stdout(io.StringIO()),self.assertRaises(ValueError):
                check(self.w,self.index,self.pages,chapter)
            actual={(r["rule"],r["at"]) for r in read(self.w/"lint.json")["items"]}
            self.assertIn(("FS403","90.txt:3"),actual)
            self.assertIn(("FS401","91.txt:3"),actual)
            if i:
                self.assertEqual(read(self.w/"checkpoints.json")["checked"],[])

    def test_bad_compute_link_and_numeric_task_with_code(self):
        from first_build import chapter,method_coverage
        from draft_checkpoints import check
        lock_inputs(self.w,create=True)
        self.file.write_text(SAMPLE.replace("Q|算|","Q|码@later|"),"utf8")
        with contextlib.redirect_stdout(io.StringIO()),self.assertRaises(ValueError):
            check(self.w,self.index,self.pages,chapter)
        self.assertTrue(any(r["rule"]=="FS304" and r["at"]=="01.txt:14" for r in read(self.w/"lint.json")["items"]))
        t=dict(id="bill",pseudocode="price*count",lesson=dict(example="单价5元，买3本书共多少元？"))
        q=dict(id="b",track="compute",linked_template_id="bill",task_kind="pseudocode")
        coverage=method_coverage(dict(derivation_chains=[t],quiz_items=[q]))
        self.assertEqual([(x["kind"],bool(x["gaps"])) for x in coverage],[("伪代码",False),("计算",True)])

    def test_method_coverage(self):
        insert="Q|码|写出求购买金额的伪代码，拒绝负件数。|若数量为负则返回错误，否则返回价格乘以数量。|先处理非法输入。|N约束只有件数|N只需要一个条件分支\n"
        mixed=SAMPLE.replace("T|每件同价","T|每件同价|sum=price*count")
        self.file.write_text(mixed,"utf8")
        with self.assertRaisesRegex(ValueError,"专项学习"):
            self.build(trial=True)
        data=read(self.w/"preflight.json")["method_coverage"]
        self.assertEqual([r["gaps"] for r in data],[[],["缺同考法普通练习"]])
        self.file.write_text(mixed.replace("P|pa|",insert+"P|pa|"),"utf8")
        self.build(trial=True)
        data=read(self.w/"preflight.json")["method_coverage"]
        self.assertEqual([r["kind"] for r in data],["计算","伪代码"])
        self.assertTrue(all(len(r["practice"])==1 and not r["gaps"] for r in data))
        self.file.write_text(mixed.replace("Q|算|","Q|码|"),"utf8")
        with self.assertRaisesRegex(ValueError,"专项学习"):
            self.build(trial=True)
        self.assertIn("计算缺同考法普通练习",read(self.w/"preflight.json")["risks"])
        for typ in ("算","简"):
            self.file.write_text(mixed.replace("P|pa|",insert.replace("|码|","|"+typ+"|")+"P|pa|"),"utf8")
            with self.assertRaisesRegex(ValueError,"须使用码"):
                self.build(trial=True)
        from first_build import method_coverage
        tc=dict(id="t",lesson=dict(example="先求出两项的平均值，再画图。"))
        drawn=dict(id="q",track="compute",linked_template_id="t",drawing=True)
        sample=dict(derivation_chains=[tc],quiz_items=[drawn])
        self.assertEqual(method_coverage(sample)[1]["gaps"],["缺同考法普通练习"])
        tc["lesson"]["example"]="按照给出的边画有向图。"
        self.assertEqual([r["kind"] for r in method_coverage(sample)],["作图"])

    def test_missing_prerequisites(self):
        for target,change in (("1:1","1:9"),("N两个数值已给齐","11111两个数值已给齐"),
                              ("每件2元，3件共多少？","每杯4元，7杯共多少？"),("⇒",""),
                              ("G|区分报价","G|"),("H|1:1|独立包装","H|1:1|假的原话"),
                              ("总额除以单价得杯数。","原答案有误，除法得杯数。")):
            self.file.write_text(SAMPLE.replace(target,change),"utf8")
            with self.subTest(target=target),self.assertRaises(ValueError):
                self.build()
            self.assertFalse((self.w/"course.json").exists())
        self.file.write_text(SAMPLE,"utf8")
        (self.w/"methods.txt").unlink()
        with self.assertRaisesRegex(ValueError,"缺少预先"):
            self.build()

    def test_requirements(self):
        d=Draft(self.index,self.pages)
        stats=measure(d.read_all([self.file]))
        for k,v in stats.items():
            self.assertEqual(minimum_gaps(stats,[f"{k}={v+1}"]),{k:1})
        with self.assertRaisesRegex(ValueError,"尚缺"):
            self.build(minimum=["practice=3"])

    def test_paper_sections(self):
        paper=SAMPLE.replace("B|一、计算","B|按题型").replace("|10|5|","|10|7|")
        paper+="E|amount|2|识别价格|单|哪一项按个报价？|*4元每个~一批40元|按个是单件，不是整批。|N按报价方式判断|N单件与批次可区分\n"
        self.file.write_text(paper,"utf8")
        spec=self.w/"chunks/exam-plan.json"
        plan=json.loads(spec.read_text("utf8"))
        plan["sections"]=[dict(name="一、单项选择题（共 2 分）",types=["mcq_single"]),dict(name="二、计算题（共 5 分）",types=["calculation"])]
        spec.write_text(json.dumps(plan),"utf8")
        self.build()
        c=read(self.w/"course.json")
        qs=c["mock_papers"][0]["questions"]
        self.assertEqual([q["section"] for q in qs],["一、单项选择题（共 2 分）","二、计算题（共 5 分）"])
        self.assertIn("第1题",next(q for q in c["quiz_items"] if q["id"]==qs[0]["quiz_id"])["source_ref"])
        for desc in ("单项选择题","三、计算（共 8 分）","综合（每题 1 分）"):
            self.file.write_text(paper.replace("按题型",desc),"utf8")
            with self.assertRaisesRegex(ValueError,"不符"):
                Draft(self.index,self.pages).read_all([self.file])

    def test_positions_and_content(self):
        f=self.w/"chunks/001-001.json"
        original=read(f)
        for k,v in (("section",1),("text","变动")):
            obj=read(f)
            obj["parts"][1][k]=v
            f.write_text(json.dumps(obj),"utf8")
            with self.assertRaises(ValueError):
                checked_pages(self.w,self.src)
            if k=="section":
                with self.assertRaises(ValueError):
                    checked_pages(self.w)
            f.write_text(json.dumps(original),"utf8")

    def test_option_mapping(self):
        for i in range(60):
            opt,answer=choice("金~*银~*铜~铁",str(i),True,"银和铜")
            self.assertEqual(set(x[3:] for x in opt if x[0] in answer),{"银","铜"})
        for opts in ["*a~*b","*a~*b~b","*a~b~c","*a~*b~以上都对"]:
            with self.assertRaises(ValueError):
                choice(opts,"xyz",True,"理由")
        with self.assertRaises(ValueError):
            choice("*红~蓝","xyz",False,"故选A。")
        with self.assertRaises(ValueError):
            choice("*红~蓝","xyz",False,"A正确，B错误。")

    def test_automatic_track(self):
        self.file.write_text(SAMPLE.replace("Q|单|","Q|单@|").replace("每瓶是一个销售单位。","@[FIFO 2 1 2 3]"),"utf8")
        with self.assertRaisesRegex(ValueError,"模板编号不能为空"):
            self.build()
        self.file.write_text(SAMPLE.replace("|反求数量|算|","|反求数量|算@|"),"utf8")
        with self.assertRaisesRegex(ValueError,"模板编号不能为空"):
            self.build()
        self.file.write_text(SAMPLE.replace("Q|算|","Q|单|").replace("4×7=28元。","*28元~27元~29元"),"utf8")
        self.build()
        self.assertEqual(len(read(self.w/"blind.json")),4)
        q=read(self.w/"course.json")["quiz_items"][1]
        self.assertEqual((q["track"],q["linked_template_id"]),("compute","bill"))

    def test_lock_and_full_errors(self):
        with self.assertRaises(ValueError):
            lock_inputs(self.w)
        lock_inputs(self.w,True)
        lock_inputs(self.w)
        (self.w/"chunks/001-001.json").write_text("[]")
        with self.assertRaises(ValueError):
            lock_inputs(self.w)
        self.file.write_text(SAMPLE.replace("H|1:1","H|1:999").replace("T|每件同价","T|").replace("L|每盒","#每盒"),"utf8")
        with self.assertRaises(ValueError) as e:
            self.build()
        for key in ("不存在的出处","缺 L 行","字段不能为空"):
            self.assertIn(key,str(e.exception))
        self.file.write_text(SAMPLE.replace("每件2元","条件同上，每件2元"),"utf8")
        with self.assertRaises(ValueError):
            self.build()
        pre=read(self.w/"preflight.json")
        self.assertIn(pre["risks"]["自测依赖上下文"][0],pre["locations"])
        self.assertFalse((self.w/"blind.json").exists())

    def test_visual_decision(self):
        for s in ["无图可知条件","00010尚未隔离答案","N不够"]:
            with self.assertRaises(ValueError):
                judgement(s)
        self.assertEqual(judgement("01011图可减少推理步骤⇒用对照表逐项核验")["替代说明"],"用对照表逐项核验")

if __name__=="__main__":
    unittest.main()
