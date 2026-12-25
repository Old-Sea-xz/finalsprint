import sys,copy,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'finalsprint/scripts'))
from validate_and_pack import check_course,CourseError
class Teaching(unittest.TestCase):
    def setUp(self):
        self.goal=dict(action="已知就绪状态，判断下一步",criterion="选择最短任务",check="甲需3秒乙需5秒，均就绪，SJF先选谁？",answer="甲")
        self.lesson=dict(stage="调度",kind="算法",question="先选谁",principle="比较执行时间",example="1秒优于2秒",boundary="尚未到达不能选",quiz_ids=["q"],goals=[self.goal])
        self.card=dict(id="c",node_id="n",term="短作业优先",track="memory",source_ref="课件 P40",definition="优先短作业",lesson=self.lesson)
        self.d=dict(outline_nodes=[dict(id="n",parent_id=None,order=1,title="进程",priority="mid",focus="如何分配时间")],concept_cards=[self.card],contrast_matrices=[],derivation_chains=[],quiz_items=[dict(id="q",node_id="n",track="memory",q_type="short_answer",stem="选择规则是什么？",answer="选短作业",source_ref="题1")])
    def reject(self): self.assertRaises(CourseError,check_course,self.d,set(),True)
    def test_source_labels(self):
        from validate_and_pack import check_display_sources
        file='AF01'*8+'.JPG'
        self.d["quiz_items"][0]["source_ref"]=file+"第1页"
        check_course(self.d,set(),False)
        self.reject()
        check_display_sources({'legacy':{'source_ref':file},'images':[{'path':file,'caption':'试卷图 1'}]})
        for k in ['source_ref','caption','source']:
            with self.assertRaises(CourseError):
                check_display_sources({'nested':[{k:'图 1；'+file+' P1'}]})
    def test_ok(self): check_course(self.d,set(),True)
    def test_legacy(self):
        del self.card["lesson"]
        check_course(self.d,set())
        self.reject()
    def test_editorial(self):
        for obj,field,text in [(self.goal,"answer","按原题要求"),(self.lesson,"principle","按题库用语，选择短任务"),(self.goal,"check","按照 题库要求回答"),(self.d["quiz_items"][0],"explanation","课件指出最短优先")]:
            obj[field]=text
            self.reject()
            obj[field]="比较已就绪的任务时长"
        self.d["quiz_items"][0]["teacher_focus"]=dict(quote="按课件要求",source="录音 01:02")
        self.card["source_ref"]="课件指出 P1"
        self.d["quiz_items"][0]["stem"]="按题库用语说明调度算法"
        check_course(self.d,set(),True)
    def test_evidence(self):
        self.d["outline_nodes"][0]["priority"]="high"
        self.reject()
        self.d["outline_nodes"][0]["priority"]="mid"
        self.d["quiz_items"][0]["task_kind"]="pseudocode"
        self.reject()
    def test_missing(self):
        for obj,key in [(self.goal,"criterion"),(self.goal,"answer"),(self.lesson,"example"),(self.lesson,"stage"),(self.card,"source_ref"),(self.d["outline_nodes"][0],"focus")]:
            v=obj.pop(key);self.reject();obj[key]=v
    def test_duplicates(self):
        self.lesson["goals"].append(copy.copy(self.goal));self.reject()
    def test_copy(self):
        self.goal["check"]=self.d["quiz_items"][0]["stem"];self.reject()
    def test_orphan(self):
        self.lesson["quiz_ids"]=[];self.reject()
    def test_reference(self):
        self.lesson["quiz_ids"]=["q","bad"];self.reject()
if __name__=="__main__":unittest.main()
