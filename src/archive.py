"""D only. Each run is an independent playback, indexed by the source sequence."""
import sqlite3,os,sys,shutil
from pathlib import Path
FROZEN = getattr(sys, 'frozen', False)
BASE = Path(sys.executable if FROZEN else __file__).resolve().parent
DB = Path(os.environ.get('QC_DB', BASE / 'weather.sqlite3'))
class Archive:
    def __init__(self,path=DB):
        if not FROZEN and path==DB and 'QC_DB' not in os.environ and not DB.exists():
            shutil.copyfile(BASE.parent / 'data-seed.sqlite3', DB)
        self.db=sqlite3.connect(path,timeout=4)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS runs(
          id TEXT PRIMARY KEY, label TEXT NOT NULL, expected INTEGER NOT NULL,
          created TEXT DEFAULT (datetime('now','localtime')));
        CREATE TABLE IF NOT EXISTS readings(
          run TEXT REFERENCES runs(id), seq INTEGER, ts TEXT NOT NULL,
          temp REAL NOT NULL, humidity REAL NOT NULL, pressure REAL NOT NULL,
          PRIMARY KEY(run,seq), UNIQUE(run,ts));
        """)
    def save(self,items):
        if not items:return
        with self.db:
            for run,batch,count,seq,row in items:
                self.db.execute('INSERT OR IGNORE INTO runs(id,label,expected) VALUES (?,?,?)',(run,f'回放 {batch:02} · {run[:5]}',count))
                self.db.execute('INSERT INTO readings VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING',(run,seq,*row))
    def list_runs(self):
        return self.db.execute("""SELECT id,label,created,expected,count(*),min(ts),max(ts)
          FROM runs JOIN readings ON id=run GROUP BY id ORDER BY runs.rowid DESC""").fetchall()
    def rename(self,run,label):
        with self.db:self.db.execute('UPDATE runs SET label=? WHERE id=?',(label,run))
    def read(self,run,start='',end='9999-12-31'):
        return self.db.execute('SELECT ts,temp,humidity,pressure FROM readings WHERE run=? AND ts>=? AND ts<=? ORDER BY ts',(run,start,end+' 23:59:59')).fetchall()
    def close(self):self.db.close()

def aggregate(rows,mode):
    if not mode:return [(*r,1) for r in rows]
    from itertools import groupby
    n=[0,13,10,7][mode]
    result=[]
    for key,part in groupby(rows,key=lambda r:r[0][:n]):
        values=list(part)
        result.append((key+(':00' if mode==1 else ''),*(sum(col)/len(values) for col in list(zip(*values))[1:]),len(values)))
    return result
