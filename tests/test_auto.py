import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from archive import Archive
from dataset import load
from forecast import evaluate,infer
from prediction_ui import ForecastView

class AutoTests(unittest.TestCase):
    def test_first_prediction_only(self):
        db=Archive(':memory:')
        try:
            db.save([('r',1,3,1,('2014-01-01 00:00:00',10,55,1012))])
            for v in (10,999):
                db.record_prediction('r','2014-01-01 00:00:00','baseline',v,1,3)
            db.save([('r',1,3,2,('2014-01-01 00:10:00',11,55,1012))])
            db.ingest([('r',1,3,3,'2014-01-01 00:20:00',1,40,10)])
            db.record_prediction('r','2014-01-01 00:10:00','baseline',11,2,3)
            self.assertEqual(db.db.execute('select target,value from predictions').fetchall(),[(2,10.)])
        finally:db.close()

    def test_inference_and_idle_refresh(self):
        rows=[(ts.replace('T',' '),*v) for ts,v in load()[:99]]
        r=evaluate(rows[:60],live=True)
        self.assertEqual(len(r['models']),2)
        self.assertEqual(infer(rows,r['models'])[0],rows[-1][1])
        f=ForecastView()
        f.history=f.bound=rows
        f.source_rows=lambda:rows
        f.expected=100
        f.working=False
        f.result=r
        f.last_input=None
        f.last_count=60
        f.trained=__import__('time').monotonic()
        f.retry=0
        f.archive=None
        f.update=lambda:None
        f.answers=__import__('queue').Queue()
        f.sync_forecast()
        self.assertEqual(f.next_values[0],rows[-1][1])
        self.assertFalse(f.working)
        f.changed-=4
        f.sync_forecast()
        source,result,error=f.answers.get(timeout=25)
        self.assertFalse(error)
        self.assertEqual(result['n'],99)
