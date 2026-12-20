"""Only publisher B opens the original course data."""
import json, math
from datetime import datetime
from pathlib import Path

DEFAULT=Path(__import__('sys').executable).parent/'data' if getattr(__import__('sys'),'frozen',False) else Path(__file__).resolve().parent.parent/'data'
NAMES=('temperature','humidity','pressure')
def load(folder=DEFAULT):
    streams=[]
    for key in NAMES:
        path=Path(folder)/(key+'.txt')
        data={}
        with path.open(encoding='utf-8-sig') as src:
            for line in src:
                if not line.strip():continue
                obj=json.loads(line)
                if not isinstance(obj,dict):raise ValueError(path.name)
                for ts,raw in obj.items():
                    if raw is None or not str(raw).strip():continue
                    dt=datetime.strptime(ts,'%Y-%m-%dT%H:%M:%S')
                    value=float(raw)
                    if not math.isfinite(value) or abs(value)>9999: raise ValueError(path.name)
                    data[dt]=value
        streams.append(data)
    common=sorted(set.intersection(*(set(d) for d in streams)))
    if not common:raise ValueError('没有共同的有效时间点')
    return [(t.isoformat(),tuple(d[t] for d in streams)) for t in common]
