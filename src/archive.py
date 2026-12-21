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
        CREATE TABLE IF NOT EXISTS station_versions(rev INTEGER PRIMARY KEY,body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS station_samples(run TEXT,seq INTEGER,rev INTEGER,PRIMARY KEY(run,seq));
        CREATE TABLE IF NOT EXISTS predictions(
          run TEXT REFERENCES runs(id), target INTEGER, stamp TEXT, model TEXT,
          value REAL, samples INTEGER, created TEXT DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(run,target));
        CREATE TABLE IF NOT EXISTS partials(
          run TEXT REFERENCES runs(id), seq INTEGER, ts TEXT NOT NULL,
          temp REAL, humidity REAL, pressure REAL, first_seen REAL NOT NULL,
          PRIMARY KEY(run,seq), UNIQUE(run,ts));
        CREATE TABLE IF NOT EXISTS conflicts(
          run TEXT, seq INTEGER, ts TEXT, metric INTEGER, value REAL,
          PRIMARY KEY(run,seq,ts,metric,value));
        """)
    def record_prediction(self,run,stamp,model,value,count,last):
        # Never create a retrospective prediction once any target fragment is known.
        with self.db:
            self.db.execute("""INSERT OR IGNORE INTO predictions(run,target,stamp,model,value,samples)
                SELECT run,seq+1,ts,?,?,? FROM readings AS base
                WHERE run=? AND ts=? AND seq<?
                AND NOT EXISTS(SELECT 1 FROM readings WHERE run=base.run AND seq=base.seq+1)
                AND NOT EXISTS(SELECT 1 FROM partials WHERE run=base.run AND seq=base.seq+1)""",
                (model,value,count,run,stamp,last))

    def ingest(self,items):
        """Single station 01. Commit partials and promote complete rows atomically."""
        completed=[]
        sql=self.db.execute
        with self.db:
            for run,batch,count,seq,ts,i,value,received,*location in items:
                if location and location[0]:
                    sql('INSERT OR IGNORE INTO station_samples VALUES(?,?,?)',(run,seq,location[0]))
                sql('INSERT OR IGNORE INTO runs(id,label,expected) VALUES (?,?,?)',
                    (run,f'回放 {batch:02} · {run[:5]}',count))
                key=(run,seq,ts)
                for table in ('readings','partials'):
                    row=sql(f'SELECT seq,ts,temp,humidity,pressure FROM {table} WHERE run=? AND (seq=? OR ts=?)',key).fetchone()
                    if row:break
                if row and (row[:2]!=(seq,ts) or row[i+2] is not None):
                    if row[:2]!=(seq,ts) or row[i+2]!=value:
                        sql('INSERT OR IGNORE INTO conflicts VALUES(?,?,?,?,?)',(*key,i,value))
                    continue
                values=list(row[2:]) if row else [None]*3
                values[i]=value
                if None in values:
                    sql("""INSERT INTO partials VALUES(?,?,?,?,?,?,?) ON CONFLICT(run,seq)
                        DO UPDATE SET temp=excluded.temp,humidity=excluded.humidity,pressure=excluded.pressure""",
                        (*key,*values,received))
                else:
                    sql('INSERT INTO readings VALUES(?,?,?,?,?,?)',(*key,*values))
                    sql('DELETE FROM partials WHERE run=? AND seq=?',(run,seq))
                    completed.append((run,(ts,*values)))
        return completed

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
