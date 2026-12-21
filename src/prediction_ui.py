"""Automatic chronological evaluation and independent next-reading inference."""
import time,queue,threading
from PySide6.QtWidgets import QFileDialog,QMenu,QDialog,QVBoxLayout,QTableWidget,QTableWidgetItem,QHeaderView,QLabel
from PySide6.QtGui import QCursor
from PySide6.QtCore import QTimer
import forecast
from forecast import NAMES,MIN_ROWS

BLUE='#45eaff'
GOLD='#ffc05c'
DIM='#a5bfd6'
GREEN='#26efb2'
STYLE='QMenu,QDialog,QTableWidget,QHeaderView::section,QLabel {background:#092237;color:#def6ff;font:16px "Microsoft YaHei UI";padding:8px} QMenu::item{padding:10px 26px} QMenu::item:selected{background:#146398}'

class ForecastView:
    def setup_forecast(self):
        self.result=None;self.working=False;self.model=0;self.window=0;self.block=72
        self.answers=queue.Queue()
        self.failed='';self.bound=None;self.manual_model=None
        self.next_values=[];self.last_input=None
        self.watcher=QTimer(self)
        self.watcher.timeout.connect(self.check_forecast)
        self.watcher.start(250)

    def sync_forecast(self):
        src=self.source_rows()
        now=time.monotonic()
        if src is not self.bound:
            self.bound=src;self.result=None;self.failed=''
            self.window=self.model=0;self.manual_model=None
            self.last_input=None;self.next_values=[]
            self.last_count=-1;self.trained=0;self.retry=0
        n=len(src)
        if n!=self.last_count:
            self.changed=now;self.last_count=n
        if not n:return
        r=self.result
        # Infer immediately, even if the background fit is still running.
        key=(n,id(r))
        if key!=self.last_input:
            self.next_values=forecast.infer(src[-6:],r['models']) if r else [src[-1][1]]*4
            self.last_input=key
            if src is self.history and self.archive and self.run and self.on:
                try:
                    self.archive.record_prediction(self.run,src[-1][0],NAMES[self.model],
                                                   self.next_values[self.model],n,self.first+self.expected-1)
                except Exception as exc:self.db_error='预测留档失败：'+str(exc)[:20]
            self.update()
        added=n-r['n'] if r else n
        due=(not r or added>=300 or now-self.changed>=3 or now-self.trained>=300
             or (src is self.history and n==self.expected))
        if not self.working and n>=MIN_ROWS and added>0 and due and now>=self.retry:
            self.working=True;self.failed=''
            snapshot=list(src)
            def run():
                try:self.answers.put((src,forecast.evaluate(snapshot,live=True),''))
                except Exception as exc:self.answers.put((src,None,str(exc)))
            threading.Thread(target=run,daemon=True).start()
            self.update()

    def check_forecast(self):
        if self.page!=4:return
        self.sync_forecast()
        try:src,result,err=self.answers.get_nowait()
        except queue.Empty:return
        self.working=False
        if self.bound is src:
            if result:
                self.result=result;self.trained=time.monotonic()
                self.model=result['chosen'] if self.manual_model is None else self.manual_model
                self.window=min(self.window,len(result['points'])-1)
                self.note=''
            else:self.failed=err;self.retry=time.monotonic()+15
        self.sync_forecast()
        self.build()

    def source_menu(self):
        menu=QMenu(self);menu.setStyleSheet(STYLE)
        if not self.offline:
            menu.addAction('实时接收',self.follow)
            menu.addAction('暂停更新 · 后台继续接收',lambda:self.change(batch=1,offset=0))
        menu.addAction('历史数据 · 批次与日期',self.select_range)
        menu.exec(QCursor.pos());menu.deleteLater()

    def records_dialog(self,online=False):
        if not self.archive:return
        key=self.selection[0] if self.selection else self.run
        if not key:return
        lo,hi=self.selection[2:4] if self.selection else ('','9999-12-31')
        if online:
            headers=['目标组','依据采集时间','模型','预测 °C','实测 °C','绝对误差']
            sql="""SELECT f.target,f.stamp,f.model,round(f.value,3),r.temp,round(abs(r.temp-f.value),3)
              FROM predictions f LEFT JOIN readings r ON r.run=f.run AND r.seq=f.target
              WHERE f.run=? AND f.stamp BETWEEN ? AND ? ORDER BY f.target DESC LIMIT 500"""
        else:
            headers=['组号','采集时间','温度','湿度','气压','状态']
            sql="""SELECT seq,ts,temp,humidity,pressure,CASE WHEN unixepoch()-first_seen>=10
              THEN '超时保留' ELSE '待补齐' END FROM partials WHERE run=? AND ts BETWEEN ? AND ? ORDER BY seq DESC LIMIT 500"""
        rows=self.archive.db.execute(sql,(key,lo,hi+' 23:59:59')).fetchall()
        dlg=QDialog(self);dlg.setStyleSheet(STYLE);dlg.resize(960,490)
        dlg.setWindowTitle('在线预测核验' if online else '未齐记录')
        layout=QVBoxLayout(dlg)
        msg=('每个目标组只保留首次预测，实测收齐后核对。' if online else '空项显示为横线，超时仍可补齐。')
        layout.addWidget(QLabel(msg+'  打开时查询，最多 500 行。' if rows else '所选范围暂无记录。'))
        table=QTableWidget(len(rows),6);layout.addWidget(table)
        table.setHorizontalHeaderLabels(headers);table.setEditTriggers(QTableWidget.NoEditTriggers)
        for i,row in enumerate(rows):
            for j,v in enumerate(row):table.setItem(i,j,QTableWidgetItem('—' if v is None else str(v)))
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeToContents)
        dlg.exec();dlg.deleteLater()

    def forecast_buttons(self):
        if not self.batch:self.btn('在线核验',1052,810,155,46,lambda:self.records_dialog(True),False,19)
        if self.bound is not self.source_rows() or not self.result:return
        for i,name in enumerate(NAMES):
            self.btn(name,1081,447+i*60,163,43,lambda i=i:self.change(model=i,manual_model=i),i==self.model,19)
        self.btn('自动推荐',1400,347,140,39,lambda:self.change(model=self.result['chosen'],manual_model=None),self.manual_model is None,18)
        self.btn('前一段',32,810,110,46,lambda:self.move_chart(1),False,18)
        self.btn('后一段',153,810,110,46,lambda:self.move_chart(-1),False,18)
        self.btn(f'{self.block} 点 ↻',275,810,121,46,lambda:self.change(window=0,block={72:144,144:24,24:72}[self.block]),False,18)
        self.btn('训练说明',1217,810,151,46,self.explain,False,19)
        self.btn('导出回测',1380,810,178,46,self.save_predictions,False,19)

    def move_chart(self,step):
        if self.result:self.change(window=max(0,min((len(self.result['points'])-1)//self.block*self.block,self.window+step*self.block)))

    def explain(self):
        r=self.result
        if not r:return
        a,b,n=r['split'],r['cut'],r['n']
        dlg=QDialog(self);dlg.setStyleSheet(STYLE);dlg.setWindowTitle('模型怎样学习与验证')
        layout=QVBoxLayout(dlg)
        for text in ['按采集时间从早到晚划分，当前回测共 %s 组。'%n,
            f'① 训练 60%（{a}）   →   验证 20%（{b-a}）   →   留出测试 20%（{n-b}）',
            f'验证 RMSE 最低的是{NAMES[r["chosen"]]}，为 {r["validation"][r["chosen"]][1]:.3f} °C。',
            f'② 合并前 80%（{b} 组）重新拟合，在最后 {n-b} 组逐点测试。',
            '每一步用此前的实测预测下一条。基线沿用上次温度，三点均值取最近三次平均。',
            '线性回归和随机森林学习温度变化。上线预测用训练快照全部记录重新拟合。',
            'MAE 表示平均偏差大小，RMSE 更重视大误差。两者越低越好。',
            '回测指标仅覆盖测试段。在线核验按目标组保存首次预测，高速回放可能跳组。']:
            layout.addWidget(QLabel(text))
        dlg.exec();dlg.deleteLater()

    def save_predictions(self):
        r=self.result
        if not r:return
        path,_=QFileDialog.getSaveFileName(self,'导出当前历史回测','晴川-历史回测.csv','CSV (*.csv)')
        if path:
            try:forecast.export(path,r);self.note=f"已导出 {len(r['points'])} 个测试点"
            except OSError:self.note='导出失败'
            self.update()

    def overview(self,raw,desc):
        t=self.text
        if not raw:
            t(55,270,'等待第一组完整的温度、湿度和气压记录',26,DIM);return
        for i,(name,unit,color) in enumerate(zip(['温度','湿度','气压'],['°C','%RH','hPa'],[BLUE,GREEN,GOLD])):
            x=26+i*522;self.box(x,178,504,161)
            t(x+27,223,name+'    /    '+unit,21,DIM)
            t(x+27,301,f'{raw[-1][i+1]:g}',49,color,True)
            if len(raw)>1:t(x+268,295,f'较上次   {raw[-1][i+1]-raw[-2][i+1]:+.2f}',20)
        self.box(26,360,1008,501);self.box(1054,360,520,501)
        rows=raw[-72:]
        t(56,411,'近期变化    /    最近 '+str(len(rows))+' 组',24,'#ffffff',True)
        t(665,411,rows[-1][0],21,DIM)
        for i,(name,color) in enumerate(zip(['温度','湿度','气压'],[BLUE,GREEN,GOLD])):
            y=450+i*128;t(57,y+51,name,21,color)
            if len(rows)>1:self.spark(149,y,843,87,[r[i+1] for r in rows],color)
        t(1086,414,'数据质量',24,'#ffffff',True)
        t(1086,473,f'完整记录     {len(raw):,} 组',24,BLUE)
        if raw is self.history:
            t(1086,519,f'待补 {self.missing} 组    其中超时 {self.overdue} 组',20,DIM)
            t(1086,561,f'已到序号范围完整率    {len(raw)/(len(raw)+self.missing):.2%}',19,GREEN)
        else:t(1086,521,'固定范围   ·   仅统计完整组',20,DIM)
        self.line(1086,598,452)
        t(1086,654,'下一采样点预测',22,DIM)
        t(1086,731,f'{self.next_values[self.model]:.2f} °C',43,GOLD,True)
        t(1086,799,NAMES[self.model]+('   ·   临时估计' if not self.result else '   ·   依据最新完整组'),19,DIM)

    def draw_predictions(self,desc):
        t=self.text;raw=self.source_rows();r=self.result;k=self.model
        if not raw:
            t(62,300,'等待完整记录，或从右上角选择历史数据',26,DIM);return
        current=raw[-1][1];future=self.next_values[k]
        self.box(26,170,1548,144)
        for x,title,value,col in [(57,'末尾实测',current,BLUE),(397,'下一采样点预测',future,GOLD),(774,'预计变化',future-current,GREEN)]:
            t(x,214,title,20,DIM);t(x,280,(f'{value:+.2f}' if x==774 else f'{value:.2f}')+' °C',39,col,True)
        t(1084,216,'依据   '+raw[-1][0],20,DIM)
        t(1084,271,NAMES[k]+('   ·   正在训练' if self.working else '   ·   临时估计' if not r else f"   ·   拟合范围 {r['n']} 组"),21,BLUE)
        if not r:
            t(65,455,'历史回测',30,'#ffffff',True)
            t(65,520,self.failed or ('正在后台比较四种方法，暂用末尾实测值预测。' if self.working else f'已收齐 {len(raw)} 组，满 60 组自动训练。当前暂用末尾实测值预测。'),22,DIM);return
        points=r['points'];end=len(points)-self.window;part=points[max(0,end-self.block):end]
        self.box(26,335,1008,450);self.box(1054,335,520,450)
        t(56,384,'历史回测    /    '+NAMES[k],24,'#ffffff',True)
        t(655,384,'━   实测',20,BLUE);t(829,384,'┄   预测',20,GOLD)
        t(56,427,part[0][0]+'    —    '+part[-1][0],19,DIM)
        m=min(5,len(part)-1)
        if m:
            series=[[row[j] for row in part] for j in [1,k+2]]
            self.chart(123,466,812,160,series,[part[round(i*(len(part)-1)/m)][0][11:16] for i in range(m+1)])
            vals=sum(series,[])
            self.probe(123,466,812,160,len(part),lambda j:[(part[j][0],DIM),(f'实测 {series[0][j]:.2f} °C',BLUE),(f'预测 {series[1][j]:.2f} °C',GOLD)],[(v,min(vals)-1,max(vals)+1,col) for v,col in zip(series,[BLUE,GOLD])])
        else:t(125,520,f'实测 {part[0][1]:.2f}    预测 {part[0][k+2]:.2f}',23)
        for i,name in enumerate(['平均绝对误差','均方根误差','最大绝对误差']):
            x=60+i*312;t(x,712,name,18,DIM);t(x,758,f"{r['scores'][k][i]:.3f} °C",26,BLUE,True)
        t(1081,384,'模型对比   /   °C',22)
        t(1270,427,'MAE',19,DIM);t(1413,427,'RMSE',19,DIM)
        for i,score in enumerate(r['scores']):
            for j in range(2):t(1271+j*144,478+60*i,f'{score[j]:.3f}',22,BLUE if score[j]==min(a[j] for a in r['scores']) else '#ffffff')
        t(1082,727,'验证推荐    '+NAMES[r['chosen']],20,GREEN)
        t(1082,761,'青色标记各列最低测试误差',17,DIM)
        pending=len(raw)-r['n']
        t(427,841,self.failed[:32] or self.note or f"回测 {r['n']} 组  ·  测试 {len(points)} 点"+(f'  ·  新增 {pending} 组待评估' if pending else ''),17,GOLD if pending else DIM)
