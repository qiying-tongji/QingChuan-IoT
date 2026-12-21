import json,sys,unittest,tempfile
from pathlib import Path
from datetime import datetime,timedelta
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from main import App,net,Archive

class Receiver:
    reset_data=App.reset_data
    accept=App.accept
    flush=App.flush
    readings=App.readings
    toggle=App.toggle
    def build(self):pass
    def __init__(self,db=None):
        self.page=4 if db else 3
        self.archive=db
        self.unsaved=[]
        self.sub=[True]*3
        self.on=True
        self.offset=self.epoch=0
        self.retired=set()
        self.selection=None
        self.client=Mock()
        self.reset_data()
    def send(self,n,i=0,run='a',value=None,stamp=None):
        ts=datetime(2014,3,1)+timedelta(minutes=stamp or n)
        self.accept(net.topics[i],json.dumps(dict(seq=n,time=ts.isoformat(),run=run,
            epoch=ord(run),batch=1,start=1,total=100,station='01',value=n if value is None else value)))

class Ordering(unittest.TestCase):
    def test_card(self):
        c=Receiver()
        c.send(1);c.send(3)
        before=c.updated[0]
        c.send(2);c.send(2,value=88)
        self.assertEqual(c.updated[0],before)
        self.assertEqual([v for _,v in c.readings(0)],[1,2,3])
        c.send(4,stamp=10);c.send(5,stamp=9)
        self.assertEqual(c.readings(0)[-1][1],4)
        c.toggle(0);c.send(6);c.toggle(0);c.send(7)
        self.assertFalse(c.readings(0))
        c.send(11)
        self.assertEqual(len(c.readings(0)),1)
    def test_window(self):
        c=Receiver()
        for n in reversed(range(1,101)):c.send(n)
        self.assertEqual([v for _,v in c.readings(0)],list(range(29,101)))
    def test_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.db'
            d=Receiver(Archive(path))
            for n in range(1,31):
                d.send(n);d.send(n,1)
            d.flush()
            self.assertEqual(d.archive.db.execute('SELECT count(*) FROM partials WHERE pressure IS NULL').fetchone()[0],30)
            d.archive.close()
            db=Archive(path)
            try:
                d=Receiver(db)
                for n in reversed(range(1,31)):d.send(n,2)
                d.flush()
                self.assertEqual(d.missing,0)
                self.assertEqual([x[1] for x in d.history],list(range(1,31)))
                d.send(2);d.send(2,value=90);d.flush()
                self.assertEqual(len(d.history),30)
                self.assertEqual(db.db.execute('SELECT count(*) FROM conflicts').fetchone()[0],1)
                d.send(31);d.send(1,run='b');d.send(31,1);d.send(31,2);d.flush()
                self.assertEqual(len(db.read('a')),31)
                self.assertEqual(d.run,'b')
                self.assertEqual(d.history,[])
            finally:db.close()
