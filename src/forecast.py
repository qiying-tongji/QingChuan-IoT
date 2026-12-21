"""Chronological walk-forward evaluation. Features end at t-1, target is T(t)."""
from datetime import datetime
import csv, math
NAMES=['持续性基线','三点均值','线性回归','随机森林']
MIN_ROWS=60

def features(rows):
    from numpy import asarray
    x=[]
    for i in range(6,len(rows)+1):
        stamp,t,h,p=rows[i-1]
        dt=datetime.fromisoformat(stamp)
        angle=math.tau*(dt.hour*60+dt.minute)/1440
        minutes=(dt-datetime.fromisoformat(rows[i-2][0])).total_seconds()/60
        x.append([t,h,p,math.sin(angle),math.cos(angle),minutes,
                  *[rows[i-1][j]-rows[i-k][j] for j in (1,2,3) for k in (2,4,6)]])
    return asarray(x,dtype=float)

def infer(rows,models):
    x=features(rows[-6:])
    last=rows[-1][1]
    return [last,sum(r[1] for r in rows[-3:])/3,
            *(last+float(model.predict(x)[0]) for model in models)]

def evaluate(rows,live=False):
    import numpy as np
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import LinearRegression
    n=len(rows)
    if n<MIN_ROWS:raise ValueError('至少需要 60 组记录')
    if any(a[0]>=b[0] for a,b in zip(rows,rows[1:])):raise ValueError('采集时间须严格递增')
    temp=np.asarray([r[1] for r in rows],dtype=float)
    X=features(rows)
    y=temp[6:]-temp[5:-1]
    split=n*3//5; cut=n*4//5
    def predict(start,end):
        # end exclusive: n+1 includes the genuinely unobserved next reading
        q=X[start-6:end-6]
        pred=[q[:,0],(temp[start-1:end-1]+temp[start-2:end-2]+temp[start-3:end-3])/3]
        for model in [LinearRegression(),RandomForestRegressor(n_estimators=64,max_depth=12,min_samples_leaf=6,random_state=42,n_jobs=1)]:
            model.fit(X[:start-6],y[:start-6])
            pred.append(q[:,0]+model.predict(q))
        return np.column_stack(pred)
    def metrics(err):
        return np.column_stack((np.mean(abs(err),axis=0),np.sqrt(np.mean(err**2,axis=0)),np.max(abs(err),axis=0)))
    val=metrics(predict(split,cut)-temp[split:cut,None])
    chosen=int(val[:,1].argmin())
    pred=predict(cut,n+1)
    scores=metrics(pred[:-1]-temp[cut:,None])
    models=[]
    if live:
        for model in [LinearRegression(),RandomForestRegressor(n_estimators=64,max_depth=12,min_samples_leaf=6,random_state=42,n_jobs=1)]:
            models.append(model.fit(X[:-1],y))
    return dict(models=models,n=n,split=split,cut=cut,validation=val.tolist(),chosen=chosen,
                scores=scores.tolist(),next=pred[-1].tolist(),first=rows[0][0],
                points=[(r[0],r[1],*p) for r,p in zip(rows[cut:],pred[:-1].tolist())])

def export(path,result):
    with open(path,'w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        w.writerow(['采集时间','实测温度 °C',*[name+' °C' for name in NAMES],*[name+'绝对误差 °C' for name in NAMES]])
        for tm,v,*pred in result['points']:
            w.writerow([tm,v,*pred,*[abs(p-v) for p in pred]])
