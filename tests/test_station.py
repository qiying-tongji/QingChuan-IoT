import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import station
from archive import Archive

class StationTests(unittest.TestCase):
    def test_position(self):
        p=station.profile('test','west',0,0,1)
        self.assertEqual(station.parse(json.dumps(p)),p)
        with self.assertRaises(ValueError):station.profile('test','west',801,0,1)
        with self.assertRaises(ValueError):station.profile('test','west',0,float('nan'),1)
    def test_move_and_late_arrival(self):
        db=Archive(':memory:')
        try:
            for seq,i in [(1,0),(2,0),(2,1),(2,2),(1,1),(1,2)]:
                db.ingest([('test',1,2,seq,'2014-02-13 00:0%d:00'%seq,i,20,1,100+seq)])
            self.assertEqual(db.db.execute('SELECT seq,rev FROM station_samples JOIN readings USING(run,seq) ORDER BY seq').fetchall(),[(1,101),(2,102)])
        finally:db.close()
