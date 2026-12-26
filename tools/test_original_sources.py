import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"finalsprint/scripts"))
import unpack_sources as unpack
import source_questions as sq
from author_rows import Draft, original_choice
from first_build import chapter, draft_risks
from review_brief import clipped_evidence, repeated_evidence


def archive(rows):
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z:
        for k,v in rows:
            z.writestr(k,v)
    return b.getvalue()


class IntakeTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.src=Path(t.name)/"raw"
        self.src.mkdir()
        self.w=self.src.parent/"build"

    def test_nested_files(self):
        (self.src/"original.txt").write_bytes(b"example")
        (self.src/"a.zip").write_bytes(archive([("a/note.txt","example"),("b.zip",archive([
            ("src/text.asm","; 笔记".encode("gb18030")),("课件.html","<head>ignored</head><p>abc</p><script>alert(1)</script>"),
            ("__MACOSX/._index.pdf","mac")]))]))
        report=unpack.unpack(self.src,self.w)
        self.assertEqual(len(report["aliases"]),1)
        self.assertEqual(len(report["ignored"]),1)
        self.assertEqual(len(report["archives"]),2)
        texts=[p.read_text("utf8") for p in (self.w/"sources").iterdir()]
        self.assertCountEqual(texts,["example","; 笔记","abc"])
        self.assertEqual(report,unpack.unpack(self.src,self.w,True))
        with self.assertRaises(ValueError):
            unpack.unpack(self.src,self.w)
        next((self.w/"sources").iterdir()).write_bytes(b"edit")
        with self.assertRaises(ValueError):
            unpack.unpack(self.src,self.w,True)

    def test_unsafe_inputs(self):
        for path in ("../x.txt","C:\\x.txt","/root/abc.txt","a\\..\\b.txt","nul.txt","a:stream.txt",".hidden.txt","a./b.txt"):
            with self.subTest(path=path),self.assertRaises(ValueError):
                (self.src/"a.zip").write_bytes(archive([(path,b"a")]))
                unpack.unpack(self.src,self.w)
            self.assertFalse((self.w/"sources").exists())
        link=zipfile.ZipInfo("a.txt")
        link.external_attr=0o120777<<16
        files=[(link,b"b.txt")]
        for content in (files,[("A.TXT",b"a"),("a.txt",b"a")],[("x.docm",b"x")]):
            (self.src/"a.zip").write_bytes(archive(content))
            with self.assertRaises(ValueError):
                unpack.unpack(self.src,self.w)

    def test_zip_limits(self):
        from unittest.mock import patch
        (self.src/"a.zip").write_bytes(archive([("a/",b""),("b/",b""),("c/",b""),("d.txt",b"x")]))
        with patch.object(unpack,"MAX_ITEMS",3),self.assertRaises(ValueError):
            unpack.unpack(self.src,self.w)
        data=archive([("a.txt",b"1")])
        for _ in range(unpack.MAX_DEPTH):
            data=archive([("b.zip",data)])
        (self.src/"a.zip").write_bytes(data)
        with self.assertRaises(ValueError):
            unpack.unpack(self.src,self.w)
        with self.assertRaises(ValueError):
            unpack.unpack(self.src,self.src/"build")


class SourcesTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.w=Path(t.name)
        (self.w/"rows").mkdir()
        self.f=self.w/"rows"/"01.txt"
        self.pages={1:[{"text":"一、选择题\n1. 下列哪项采用米作单位？ A. 质量 B. 长度\nC. 速度"},
                       {"text":"D. 频率\n二、填空题\n1．时间的基本单位是___。\n三、简答题\n1、如何确定单价？\n四、其他\n1．比热的单位是什么？"}]}
        self.index=[{"source":"练习一.pdf"}]
        self.orig=sq.catalogue(self.index,self.pages,[1])
        self.base="""N|n|单位|单位如何选择？
U|u|概念|量纲|1:1|-|度量以单位为基础|长度用什么单位？|长度以米计量。
L|绳有多长？|选择单位才有意义。|这条绳长一米。|时间和距离具有不同量纲。|N长度单位在题中直接给出
G|选长度单位|辨认米|绳长写一秒合适吗？|不合适，秒表示时间。|N只按单位的物理含义判断
R|1s1|单|B|米度量长度，频率用赫兹。|N选项均是物理量名称|N按基本单位逐个排除
R|1f1|填|秒|时间的基本单位是秒。|N题干只留基本单位一空|N符号对应秒即可
R|1a1|简|总价除以数量|数量必须是正数。|N给定的是价格定义|N按单价的单位分解除法
J|1:2|第四部分第1题|简|比热的单位是什么？|焦耳每千克开尔文|以热量除以质量和温差。|N只需明确复合单位|N由能量质量和温差推出
"""
        self.f.write_text(self.base,"utf8")
        self.meta=self.w/"questions.json"
        self.meta.write_text(json.dumps(dict(sources=[1],records=self.orig)),"utf8")

    def test_literal_signs_and_reference_integrity(self):
        from author_rows import choice, original_text
        page=self.pages[1][0]
        page["text"]=page["text"].replace("B. 长度","B. '$'")
        self.pages[1][1]["text"]=self.pages[1][1]["text"].replace("时间的基本单位是___。","符号 $ 表示当前值，LEN EQU $-BUF。").replace("如何确定单价？","ORG $+3 使地址怎样变化？")
        data=sq.catalogue(self.index,self.pages,[1])
        self.f.write_text(self.base.replace("长度以米计量。",r"范围 0\~255。~执行 LED=\~LED。"),"utf8")
        draft=Draft(self.index,self.pages,data).read_all([self.f])
        q=draft["quiz_items"]
        self.assertEqual(data["1s1"]["options"][1],"B. '$'")
        self.assertEqual(q[0]["options"][1],r"B. '\$'")
        self.assertEqual(q[1]["stem"],r"符号 \$ 表示当前值，LEN EQU \$-BUF。")
        self.assertIn(r"ORG \$+3",q[2]["stem"])
        self.assertEqual(draft["concept_cards"][0]["recall"],["范围 0~255。","执行 LED=~LED。"])
        for value in ("$a+b$",r"\$", "$a+b", "$$x^2$$"):
            self.assertEqual(original_text(value),value)
        for text in ("端口 B，DIR 决定方向。","地址 35764H，CS 有效。"):
            choice("*输入~输出","q",False,text)
        for text in ("选A","A、B 同时成立。","B项错误。"):
            with self.assertRaisesRegex(ValueError,"重排"):
                choice("*输入~输出","q",False,text)

    def test_original_order_and_provenance(self):
        self.assertEqual(set(self.orig),{"1s1","1f1","1a1"})
        self.assertEqual(self.orig["1s1"]["end"],2)
        with redirect_stdout(io.StringIO()):
            chapter(self.w,self.index,self.pages,self.f.name)
        d=Draft(self.index,self.pages,sq.load(self.w,self.index,self.pages))
        q=d.read_all([self.f])["quiz_items"]
        self.assertEqual(q[0]["answer"],"B")
        self.assertEqual(q[0]["options"],["A. 质量","B. 长度","C. 速度","D. 频率"])
        self.assertIn("第1–2页 选择题第1题",q[0]["source_ref"])
        self.assertIn("第四部分第1题",q[-1]["source_ref"])
        self.assertNotIn("原创",q[1]["source_ref"])
        self.assertEqual(original_choice(q[0]["options"],"DA",True)[1],["A","D"])
        self.f.write_text(self.base+"J|1:1|练习3|单|怎样计算？|加~*减~除|采用B项。|N符号一字可见含义|N按给定加减方法核算\n","utf8")
        end=Draft(self.index,self.pages,self.orig).read_all([self.f])["quiz_items"][-1]
        self.assertEqual(end["answer"],"B")
        self.assertEqual(end["options"],["A. 加","B. 减","C. 除"])

    def test_memory_override_keeps_originals(self):
        before=Draft(self.index,self.pages,self.orig).read_all([self.f])["quiz_items"]
        self.f.write_text(self.base.replace("|单|","|单@记|").replace("|简|","|简@记|"),"utf8")
        after=Draft(self.index,self.pages,self.orig).read_all([self.f])["quiz_items"]
        self.assertEqual(before,after)

    def test_per_question_source_focus(self):
        tag="F|1:1|一、选择题\n"
        self.f.write_text(self.base.replace("R|1f1",tag+"R|1f1")+tag,"utf8")
        quiz=Draft(self.index,self.pages,self.orig).read_all([self.f])["quiz_items"]
        self.assertEqual([i for i,q in enumerate(quiz) if "teacher_focus" in q],[0,3])
        self.assertEqual(quiz[0]["teacher_focus"]["quote"],"一、选择题")
        self.assertTrue(quiz[3]["teacher_focus"]["source"].endswith("第1页"))

    def test_missing_or_invalid(self):
        for a,b in [("1s1|单|B","1s1|单|E"),("1s1|单|B","1s1|多|B"),("R|1a1","R|1s1"),
                    ("R|1a1","#R|1a1"),("1s1|单|B","1s1|简|B"),("R|1s1","R|1s9"),("J|1:2","J|1:3")]:
            self.f.write_text(self.base.replace(a,b),"utf8")
            with self.subTest(change=b),self.assertRaises(ValueError):
                Draft(self.index,self.pages,self.orig).read_all([self.f])
        for text in ["一、选择题\n1. 题 A. 甲 C. 乙","一、简答题\n1. 甲\n1. 乙","一、简答题\n1. "]:
            with self.assertRaises(ValueError):
                sq.scan(1,[{"text":text}])
        self.orig["1a1"]["stem"]="new"
        self.meta.write_text(json.dumps(dict(sources=[1],records=self.orig)),"utf8")
        with self.assertRaises(ValueError):
            sq.load(self.w,self.index,self.pages)
        with self.assertRaises(ValueError):
            chapter(self.w,self.index,self.pages,"../x.txt")

    def test_no_answers_in_source_questions(self):
        for trailer in ["答案：B","正确答案为B","【解析】逆推即可。","答：4元。","答案\nB","答案 B",
                        "答案是28元。","答案为 B（4×7=28）","标准答案 28 元","评分标准：选B得2分。",
                        "答 B","答案为零元。","B（正确）","答案=28","选B得2分","选AB","正确选项：A",
                        "选择 B，得2分。","选择B得2分","回答 A，计1分","填写 B，给 0.5 分"]:
            with self.subTest(trailer=trailer), self.assertRaisesRegex(ValueError,"答案"):
                sq.scan(1,[dict(text="一、单选题\n1. 题 A. 甲 B. 乙\n"+trailer)])
        self.assertEqual(sq.scan(1,[dict(text="一、单选题\n1、2+3是多少？ A. 2 B. 5")])["1s1"]["stem"],"2+3是多少？")
        self.assertIsNone(sq.SOLUTION.search("怎样理解：同一对象可以有多种视图？"))
        self.f.write_text(self.base.replace("比热的单位是什么？","比热的单位是什么？答案：见下"),"utf8")
        with self.assertRaisesRegex(ValueError,"含答案"):
            Draft(self.index,self.pages,self.orig).read_all([self.f])

    def test_source_types_and_labels(self):
        pages=[{"text":"一、单选题\n1. 题 A. 甲 B. 乙\n二、多项选择题\n1. 题二 A. 甲 B. 乙 C. 丙"}]
        records=sq.scan(1,pages)
        self.assertEqual(records["1m1"]["styles"],"多")
        for a,b in [("1s1|单|B","1s1|多|AB"),("1f1|填","1f1|简"),
                    ("第四部分第1题","填空题第1题"),("u|概念","u|虚构")]:
            self.f.write_text(self.base.replace(a,b),"utf8")
            with self.subTest(change=b),self.assertRaises(ValueError):
                Draft(self.index,self.pages,{**self.orig,"1s1":records["1s1"]}).read_all([self.f])
        self.f.write_text(self.base+self.base.splitlines()[-1].replace("比热","电流")+"\n","utf8")
        with self.assertRaisesRegex(ValueError,"题号重复"):
            Draft(self.index,self.pages,self.orig).read_all([self.f])
        for value in [None,[],[True],[1.0],["1"],[0],[-1]]:
            self.meta.write_text(json.dumps(dict(sources=value,records=self.orig)),"utf8")
            with self.assertRaises(ValueError):
                sq.load(self.w,self.index,self.pages)
        self.meta.unlink()
        (self.w/"questions-1.txt").write_text("原题","utf8")
        with self.assertRaises(ValueError):
            sq.load(self.w,self.index,self.pages)

    def test_preflight(self):
        d=Draft(self.index,self.pages,self.orig)
        c=d.read_all([self.f])
        for q in c["quiz_items"]:
            q["explanation"]="各有对应的物理量，单位应由量纲推导"+q["id"]
            d.figures["解析/"+q["id"]]["依据"]='解析“引文”，各有对应的物理量单，文字核对即可。'
        self.assertEqual(len(clipped_evidence(c,d.figures)[0]),4)
        d.traces={"test":{"a","b"}}
        for name in ("配图依据重复","图判截取题解套话","运算输入重复"):
            self.assertIn(name,draft_risks(c,d,d.figures))
        for x in c["quiz_items"]:
            x["explanation"]="其他不同的解题依据"
        self.assertFalse(clipped_evidence(c,d.figures))
        for x in c["quiz_items"]:
            x["answer"]="各有对应的物理量，单位应由量纲推导"+x["id"]
        self.assertEqual(len(clipped_evidence(c,d.figures)[0]),4)

if __name__=="__main__":
    unittest.main()
