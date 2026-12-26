import sys,json,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'finalsprint/scripts'))
from compile_batch import combine,measure

class BatchTests(unittest.TestCase):
    def test_separate_paper_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            paths=[Path(folder)/name for name in ("a.json","b.json")]
            paths[0].write_text(json.dumps(dict(quiz_items=[dict(id="a")])),"utf8")
            paths[1].write_text(json.dumps(dict(quiz_items=[dict(id="b")],
                mock_papers=[dict(questions=[dict(quiz_id="b")],total=100)])),"utf8")
            data=combine(paths)
            self.assertEqual(measure(data)['practice'],1)
            self.assertEqual(measure(data)['per_paper'],1)
            with self.assertRaises(ValueError):
                measure(combine(paths+paths))
            paths[1].write_text('{"unknown":[]}',"utf8")
            with self.assertRaises(ValueError):
                combine(paths)
