import copy, sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"finalsprint/scripts"))
from check_answers import init,verify,audit_answers

class AnswerReview(unittest.TestCase):
    def setUp(self):
        self.q=dict(id="q",track="compute",q_type="mcq_single",linked_template_id="t",answer="B")
        self.t=dict(id="t",steps=["求和"],images=[{"path":"img"}],lesson=dict(goals=[dict(action="a")]),check_ids={"a":"s"})
        self.course=dict(quiz_items=[self.q],concept_cards=[],contrast_matrices=[],derivation_chains=[self.t])
        self.files={"img":"checksum"}
        self.rows=init(self.course,self.files)
        for row in self.rows:row.update(author="test-writer",format_source=dict(kind="local",source="测试讲义",location="p1",pattern="先列式后给值"))
    def check(self,rows=None):
        verify(self.course,self.files,self.rows if rows is None else rows)
    def complete(self):
        verify(self.course,self.files,self.rows,True)
        for row in self.rows:row.update(reviewer="test-reviewer",blind_result="3+2=5",format_check="列式与结果齐全",verification="5-2=3",decision="通过")
    def test_coverage(self):
        self.assertEqual(len(self.rows),3)
        self.assertRaises(ValueError,audit_answers,self.course,self.files,None)
        self.complete()
        self.check()
        for rows in [self.rows[:1],self.rows*2]:
            self.assertRaises(ValueError,self.check,rows)
        self.course.update(quiz_items=[],derivation_chains=[])
        audit_answers(self.course,{},None)
    def test_unreviewed(self):
        self.assertRaises(ValueError,self.check)
        self.complete()
        for key,value in [('reviewer','test-writer'),('blind_result',''),('decision','待核'),('format_check','同上'),('verification','')]:
            rows=copy.deepcopy(self.rows)
            rows[0][key]=value
            self.assertRaises(ValueError,self.check,rows)
    def test_changed(self):
        self.complete()
        for obj,key in [(self.files,'img'),(self.q,'answer'),(self.t,'steps'),(self.rows[0]['format_source'],'pattern')]:
            old=obj[key];obj[key]='changed'
            self.assertRaises(ValueError,self.check)
            obj[key]=old
    def test_web_gap(self):
        src=self.rows[0]['format_source']
        src.update(kind='web',source='https://example.org/p')
        self.assertRaises(ValueError,verify,self.course,self.files,self.rows,True)
        src['local_gap']='本地无讲评'
        self.complete()
        self.check()
