"""Forecast page with a stable data snapshot and background model fitting."""
import threading,queue
from PySide6.QtWidgets import QFileDialog
from PySide6.QtCore import QTimer
import forecast
from forecast import NAMES,MIN_ROWS

class ForecastView:
    def setup_forecast(self):
        self.result=None;self.working=False;self.model=0;self.window=0;self.block=72
        self.answers=queue.Queue()
        self.failed='';self.bound=None
        self.watcher=QTimer(self);self.watcher.timeout.connect(self.check_forecast)
    def forecast_buttons(self):
        btn=self.btn
        btn('计算中…' if self.working else '重新计算',1350,183,202,48,self.fit,False,20)
        if not self.result:return
        for i,name in enumerate(NAMES):
            btn(name,1080,367+i*66,166,46,lambda i=i:self.change(model=i),i==self.model,20)
        btn('前一段',55,799,128,48,lambda:self.move_chart(1),False,19)
        btn('后一段',195,799,128,48,lambda:self.move_chart(-1),False,19)
        btn(f'{self.block} 点  ↻',335,799,128,48,self.zoom,False,19)
    def move_chart(self,step):
        limit=max(0,len(self.result['points'])-self.block)
        self.change(window=min(limit,max(0,self.window+step*self.block)))
    def zoom(self):
        self.change(window=0,block={72:144,144:24,24:72}[self.block])
    def sync_forecast(self):
        src=self.source_rows()
        if src is not self.bound:
            if self.result:QTimer.singleShot(0,self.build)
            self.failed='';self.result=None;self.bound=src
        if self.result and not self.working and src is self.history and len(src)==self.expected and len(src)>self.result['n']:
            self.fit()
        if not self.result and not self.failed and len(src)>=MIN_ROWS and not self.working:
            self.fit()
    def fit(self):
        if self.working or len(self.source_rows())<MIN_ROWS:return
        self.working=True;self.failed='';self.note=''
        src=self.source_rows();self.bound=src
        copy=list(src)
        def run():
            try:self.answers.put((src,forecast.evaluate(copy),''))
            except Exception as exc:self.answers.put((src,None,str(exc)))
        threading.Thread(target=run,daemon=True).start()
        self.watcher.start(90)
        QTimer.singleShot(0,self.build)
    def check_forecast(self):
        try:src,result,err=self.answers.get_nowait()
        except queue.Empty:return
        self.watcher.stop();self.working=False
        if self.page==4 and self.source_rows() is src:
            self.result=result; self.failed=err
            if result:
                self.model=result['chosen'];self.window=0
        self.build()
    def save_predictions(self):
        r=self.result
        if not r or self.working:return
        path,_=QFileDialog.getSaveFileName(self,'导出测试段四种模型的预测和绝对误差','晴川-温度预测.csv','CSV (*.csv)')
        if path:
            try:
                forecast.export(path,r)
                self.note=f"已导出 {len(r['points'])} 个测试点"
            except OSError:self.note='导出失败，请检查目标目录'
            self.update()
    def draw_predictions(self,desc):
        blue='#45eaff';gold='#ffc05c';dim='#a5bfd6';white='#f1f8ff'
        self.sync_forecast()
        t=self.text;r=self.result
        raw=self.source_rows()
        if not r:
            self.box(26,270,1548,495)
            t(100,403,'下一采样点温度预测',37,white,True)
            t(100,481,('正在拟合并验证四种模型…' if self.working else self.failed[:55] or f'已收到 {len(raw)} 组，至少需要 {MIN_ROWS} 组才能划分训练、验证和测试段。'),24,blue)
            t(100,568,'按时间先后划分：前 60% 训练，中间 20% 选择模型，最后 20% 测试。',22,dim)
            t(100,623,'每一步只使用此前已知的观测。可通过「批次与日期」选择完整回放。',22,dim)
            return
        n=r['n'];k=self.model;mae,rmse,worst=r['scores'][k]
        points=r['points'];total=len(points)
        title=f"{desc}    /    {r['first'][:10]} — {points[-1][0][:10]}    ·    训练 {r['split']:,}    验证 {r['cut']-r['split']:,}    测试 {total:,}"
        t(40,214,title,20,dim)
        if len(raw)>n:t(1085,214,f'新增 {len(raw)-n} 组待更新',19,gold)
        self.box(26,255,1014,515);self.box(1056,255,518,515)
        t(59,307,NAMES[k]+'   /   温度 °C',25,white,True)
        t(641,307,'━   实测',21,blue);t(825,307,'┄   预测',21,gold)
        end=total-self.window
        part=points[max(0,end-self.block):end]
        t(60,350,part[0][0]+'     —     '+part[-1][0]+f'      ·    {len(part)} 点',19,dim)
        m=min(6,len(part)-1)
        self.chart(132,400,835,206,[[row[i] for row in part] for i in [1,k+2]],[part[round(i*(len(part)-1)/m)][0][11:16] for i in range(m+1)])
        values=[v for row in part for v in (row[1],row[k+2])]
        self.probe(132,400,835,206,len(part),lambda j:[(part[j][0],dim),(f'实测   {part[j][1]:.2f} °C',blue),(f'预测   {part[j][k+2]:.2f} °C',gold),(f'绝对误差   {abs(part[j][k+2]-part[j][1]):.2f} °C',white)], [([r[i] for r in part],min(values)-1,max(values)+1,c) for i,c in [(1,blue),(k+2,gold)]])
        self.line(60,670,940)
        for j,(label,v) in enumerate([('测试 MAE',mae),('测试 RMSE',rmse),('最大绝对误差',worst)]):
            t(60+321*j,708,label,18,dim);t(60+321*j,749,f'{v:.3f} °C',28,white,True)
        t(1083,305,'模型对比',24,white,True);t(1283,305,'测试误差  /  °C',19,dim)
        t(1083,346,'点击切换',18,dim);t(1271,346,'MAE',18,dim);t(1411,346,'RMSE',18,dim)
        for i,score in enumerate(r['scores']):
            for j in (0,1):
                best=score[j]==min(v[j] for v in r['scores'])
                t(1271+140*j,399+66*i,f'{score[j]:.3f}',22,blue if best else white,best)
        self.line(1084,632,455)
        t(1083,672,'序列末尾实测',19,dim);t(1310,672,'下一采样点预测',19,dim)
        t(1083,725,f'{points[-1][1]:.1f} °C',30,white,True)
        t(1310,725,f"{r['next'][k]:.2f} °C",30,gold,True)
        chosen=r['chosen']
        t(498,830,self.note or f"验证 RMSE 最低：{NAMES[chosen]}  {r['validation'][chosen][1]:.3f} °C  ·  青色为各列最低值",18,dim)
        t(50,882,'单步滚动测试    /    每次用先前实测值预测下一条。采样间隔不固定，横轴按采样顺序排列。',17,dim)
