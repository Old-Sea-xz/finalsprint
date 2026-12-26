import json
import copy
import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'finalsprint/scripts'))
from order_lessons import plan
from check_links import rows, HEADER, audit
from validate_and_pack import pack_course, check_archive


def point(key, kind, requires, source=1, node='intro'):
    return dict(id=key,node_id=node,term=key,track='memory',definition=key+'的定义',source_ref='示例讲义',
                sequence=dict(requires=requires,reason='讲解'+key+'所用的条件',source_order=source),
                prompt=key+'的定义是什么？',recall=[key+'的定义'],check_ids={'判断':'check_'+key},lesson=dict(kind=kind,stage='基础',question='如何判断'+key,principle='判断条件',
                            example='示例',boundary='边界',quiz_ids=[],
                            goals=[dict(action='判断',criterion='准确',check='辨认'+key,answer=key)]))


class Ordering(unittest.TestCase):
    def setUp(self):
        self.c = dict(outline_nodes=[dict(id=n,order=i,parent_id=None,title=n,priority='mid',focus='问题')
                                     for i,n in enumerate(['intro','end'],1)],
                      concept_cards=[point('compare','综合应用',['reform','date'],node='end'),
                                     point('reform','机制',['date']),point('date','概念',[])],
                      contrast_matrices=[],derivation_chains=[],quiz_items=[])

    def test_parallel(self):
        self.c['contrast_matrices']=[point('z','辨析',['date'],3),point('a','辨析',['date'],3)]
        self.c['derivation_chains']=[point('algo','算法',['date'],2)]
        for _ in range(2):
            result=plan(self.c,assign=True)
            self.assertEqual([p['id'] for p in result],['date','reform','algo','a','z','compare'])
            self.assertEqual([r[1] for r in rows(self.c)],[p['id'] for p in result])
            self.c['contrast_matrices'].reverse()

    def test_reject(self):
        for index, deps in [(0,[]),(1,['reform']),(1,['missing']),(1,['date','date']),
                            (2,['reform']),(2,['compare'])]:
            c=copy.deepcopy(self.c)
            c['concept_cards'][index]['sequence']['requires']=deps
            with self.assertRaises(ValueError): plan(c,assign=True)
        plan(self.c,assign=True)
        for name, value in [('reason',' '),('position',1),('source_order',0)]:
            c=copy.deepcopy(self.c)
            c['concept_cards'][0]['sequence'][name]=value
            with self.assertRaises(ValueError): plan(c)
        self.c['outline_nodes'][1]['order']=1
        with self.assertRaises(ValueError): plan(self.c,assign=True)

    def test_recall_pair(self):
        from validate_and_pack import check_recall_pairs, CourseError
        c=self.c['concept_cards'][0]
        check_recall_pairs(self.c)
        q=c.pop('prompt')
        with self.assertRaises(CourseError): check_recall_pairs(self.c)
        c['prompt']=q
        c['lesson']['boundary']='正确吗？'
        with self.assertRaises(CourseError): check_recall_pairs(self.c)

    def test_resolved_answers(self):
        from validate_and_pack import check_resolved_answers, CourseError
        item = dict(answer="B", q_type="mcq_single")
        check_resolved_answers(dict(quiz_items=[item]))
        for overrides in [dict(answer=None),dict(answer="待核"),dict(answer="待核。"),dict(answer="待核：原题缺条件"),dict(answer="暂无确定答案"),dict(explanation="暂无答案"),dict(answer="按条件自评"),dict(answer_status="unavailable"),
                          dict(source_ref="缺确定答案"),dict(legacy=dict(verification_status="reference_only"))]:
            with self.assertRaises(CourseError):
                check_resolved_answers(dict(quiz_items=[dict(item,**overrides)]))

    def test_review_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet=Path(tmp)/'review.tsv'
            out=Path(tmp)/'test.frev'
            plan(self.c,assign=True)
            with sheet.open('w',encoding='utf8',newline='') as f:
                csv.writer(f,delimiter='\t').writerows([HEADER]+[r+[r[1]+'联系','通过'] for r in rows(self.c)])
            audit(self.c,sheet)
            for flags in [{},{"teaching":False}]:
                with self.assertRaises(ValueError):
                    pack_course(self.c,None,out,course_id='demo',title='历史示例',review=sheet,**flags)
            with self.assertRaises(ValueError):
                pack_course(self.c,None,out,course_id='demo',title='历史示例',teaching=True)
            chunks=Path(tmp)/"chunks"
            chunks.mkdir()
            (chunks/"index.json").write_text('[{"source":"doc","parts":["1.json"]}]')
            (chunks/"sources.json").write_text(json.dumps({"doc":"1"*64}))
            (chunks/"1.json").write_text('{}')
            log=Path(tmp)/"full.json"
            def pack(**kw):
                return pack_course(self.c,None,out,course_id='demo',title='历史示例',teaching=True,
                                   review=sheet,chunks=chunks,course_review=log,expected_papers=0,**kw)
            def round_(session,issues):
                pack(next_review=True)
                data=json.loads(log.read_text("utf8"))
                data["author"]="writer"
                row=data["rounds"][-1]
                row.update(reviewer=session,issues=issues)
                row["checks"]={k:session+" checked "+k for k in row["checks"]}
                log.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,"缺少配图判定表"):
                pack(next_review=True)
            import figure_review
            from validate_and_pack import normalized
            fixture = figure_review.inventory(normalized(self.c),{})
            for record in fixture.values():
                record.update(等级="无需",依据="历史例题文本包含完整条件")
                record.update(zip(figure_review.QUESTIONS,[False,False,False,True,True]))
            (chunks/"figures.json").write_text(json.dumps(fixture))
            import review_delta
            course = Path(tmp)/"course.json"
            course.write_text(json.dumps(self.c))
            next_dir = Path(tmp)/"revised"
            next_dir.mkdir()
            (next_dir/"course.json").write_bytes(course.read_bytes())
            (next_dir/"chunks").mkdir()
            for f in ("index.json","sources.json","1.json"):
                (next_dir/"chunks"/f).write_bytes((chunks/f).read_bytes())
            self.assertFalse(review_delta.prepare(Path(tmp),next_dir))
            with self.assertRaises(ValueError):
                review_delta.prepare(Path(tmp),next_dir)
            revised = json.loads(course.read_bytes())
            revised["concept_cards"][0]["definition"] += "追加条件"
            changed = Path(tmp)/"changed"
            changed.mkdir()
            (changed/"course.json").write_text(json.dumps(revised))
            delta = review_delta.prepare(Path(tmp),changed)
            self.assertIn("资料",delta)
            self.assertEqual(delta["配图"],len(fixture))
            self.assertGreaterEqual(delta["承接"],1)
            round_("a",["讲义第2页缺少完整定义"])
            with self.assertRaises(ValueError): pack()
            (chunks/"1.json").write_text('{"revision":1}')
            round_("b",[])
            with self.assertRaises(ValueError): pack()
            round_("c",[])
            self.assertFalse(out.exists())
            pack()
            with self.assertRaises(ValueError): pack(version='2.0.0')
            with self.assertRaises(ValueError): pack(player={"favorites":True})
            data=json.loads(log.read_text("utf8"))
            data["rounds"][-1]["issues"]=["第2章示例描述不充分"]
            log.write_text(json.dumps(data))
            original = out.read_bytes()
            pack()
            pending = out.with_name(out.stem+"-待复核.frev")
            check_archive(pending,True)
            from delivery import verify_html
            for pair in (out,pending):
                verify_html(pair.with_suffix(".html"),pair.read_bytes())
            report=pending.with_suffix(".json")
            old_report=report.read_bytes()
            report.write_text('{"custom":"user"}',"utf8")
            with self.assertRaisesRegex(ValueError,"已有报告|现有报告"):
                pack()
            self.assertEqual(json.loads(report.read_bytes()),dict(custom="user"))
            report.write_bytes(old_report)
            self.assertEqual(out.read_bytes(),original)
            self.assertEqual(json.loads(pending.with_suffix(".json").read_bytes())["本轮问题"],
                             data["rounds"][-1]["issues"])
            data["rounds"][-1]["reviewer"]="b"
            log.write_text(json.dumps(data))
            with self.assertRaises(ValueError): pack()
            data["rounds"][-1]["reviewer"]="c"
            data["rounds"][-1]["checks"].popitem()
            log.write_text(json.dumps(data))
            with self.assertRaises(ValueError): pack()
            check_archive(out,True)
            self.c['concept_cards'][0]['sequence']['reason']='改变理由'
            with self.assertRaises(ValueError): audit(self.c,sheet)

if __name__=='__main__':
    unittest.main()
