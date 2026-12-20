import sys, unittest, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from archive import Archive, aggregate
from dataset import load
from forecast import evaluate

class CourseTests(unittest.TestCase):
    def test_seed(self):
        import shutil
        rows = [(ts.replace('T',' '),*v) for ts,v in load()]
        with tempfile.TemporaryDirectory() as tmp:
            db=Archive(shutil.copyfile(ROOT/'data-seed.sqlite3',Path(tmp)/'test.db'))
            try:
                key=db.list_runs()[0][0]
                self.assertEqual(db.read(key),rows)
                self.assertEqual(len(db.read(key,'2014-03-01','2014-03-31')),2172)
                self.assertEqual([len(aggregate(rows,i)) for i in range(4)],[8203,2768,116,5])
                db.save([(key,1,8203,1,rows[0])])
                self.assertEqual(len(db.read(key)),8203)
            finally:
                db.close()

    def test_forecast(self):
        rows=[(ts.replace('T',' '),*v) for ts,v in load()]
        result=evaluate(rows)
        self.assertEqual(len(result['points']),1641)
        self.assertEqual(result['chosen'],3)
        self.assertAlmostEqual(result['scores'][3][1],0.53323,places=4)
        short=rows[:60]
        initial=evaluate(short)['points'][0][2:]
        short[48]=(short[48][0],99,99,999)
        self.assertEqual(initial,evaluate(short)['points'][0][2:])
