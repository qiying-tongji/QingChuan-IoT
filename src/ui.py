"""Desktop views for MQTT demo."""
import time,sys,math,ipaddress,csv,statistics
from pathlib import Path
from collections import Counter
from datetime import datetime,timedelta
from PySide6.QtWidgets import QApplication,QWidget,QPushButton,QLineEdit,QFileDialog
from PySide6.QtGui import QColor,QPainter,QPen,QFont,QPixmap,QLinearGradient,QPainterPath,QIcon,QShortcut,QKeySequence
from PySide6.QtCore import Qt,QTimer,QRectF,QPointF,QRect

ROOT=Path(__file__).resolve().parent
ART=ROOT/'art' if getattr(sys,'frozen',False) else ROOT.parent/'assets'
BLUE='#45eaff'; DIM='#a5bfd6'; WHITE='#f1f8ff'; GOLD='#ffc05c'; GREEN='#26efb2'
ROLES=['服务端','发布端','订阅端','分析端']
MET=['温度','湿度','气压']
UNITS=['°C','%RH','hPa']
SPEEDS=[1,10,30,60,150]
from prediction_ui import ForecastView
from polish import Polish
class Screen(Polish,ForecastView,QWidget):
    def __init__(self):
        super().__init__()
        self.art={f.name[0]:QPixmap(str(f)) for f in ART.glob('*.png')}
        self.setWindowIcon(QIcon(str(ROOT/'QingChuan.ico')))
        self.setWindowTitle('晴川   /   区域环境监测平台     F11 全屏')
        self.setMinimumSize(800,450)
        self.resize(1280,720)
        self.settings=False; self.page=0; self.role=2; self.lan=False
        self.on=True; self.play=True; self.speed=1; self.n=0
        self.sub=[True]*3; self.idx=0; self.tab=2; self.batch=0; self.round_id=1; self.offset=0
        self.note=''; self.host=''; self.port='1883'
        self.init_polish(); self.setup_forecast()
        self.widgets=[]
        self.events=[]; self.reset_stats()
        self.timer=QTimer(self); self.timer.timeout.connect(self.tick); self.timer.setInterval(1000)
        for k,fn in [('F11',self.full),('Esc',self.back)]:
            QShortcut(QKeySequence(k),self,activated=fn)
        self.build()
    def full(self):
        if self.isFullScreen():
            self.showMaximized() if self.was_max else self.showNormal()
        else:
            self.was_max=self.isMaximized();self.showFullScreen()
    def back(self):
        if self.page: self.change(page=0)
        elif self.isFullScreen(): self.showNormal()
    def log(self,message):
        self.events.insert(0,(datetime.now().strftime('%H:%M:%S'),message))
        del self.events[5:]
    def reset_stats(self):
        self.rate=[0]*61
        self.out_rate=[0]*61
        self.received=self.forwarded=self.seconds=0
        self.connected=datetime.now().strftime('%H:%M:%S')
    def layout_ui(self):
        self.s=min(self.width()/1600,self.height()/900)
        self.dx=(self.width()-1600*self.s)/2; self.dy=(self.height()-900*self.s)/2
        for obj,x,y,w,h,size,style in self.widgets:
            if isinstance(obj,QPushButton) and not obj.icon().isNull():
                from PySide6.QtCore import QSize
                side=round(42*self.s);obj.setIconSize(QSize(side,side))
            obj.setGeometry(round(self.dx+x*self.s),round(self.dy+y*self.s),round(w*self.s),round(h*self.s))
            obj.setStyleSheet(style.replace('SIZE',str(round(size*self.s))).replace('RAD',str(round(min(h/2,16)*self.s))))
    def resizeEvent(self,event):
        self.layout_ui()
    def btn(self,title,x,y,w,h,action,active=False,size=22,icon=None):
        b=QPushButton(title,self)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda:action())
        bg='qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #087fcd,stop:1 #0656ad)' if active else '#0b253b'
        edge='#44e7ff' if active else '#26536e'
        if icon:
            b.setIcon(QIcon(icon))
            from PySide6.QtCore import QSize
            b.setIconSize(QSize(34,34))
        style=f'QPushButton{{background:{bg};color:#f1f8ff;border:1px solid {edge};border-radius:RADpx;font:SIZEpx "Microsoft YaHei UI"}} QPushButton:hover{{background:#105078;border-color:#56efff}} QPushButton:focus{{border:2px solid #8defff}} QPushButton:pressed{{background:#0065a9}}'
        self.widgets.append((b,x,y,w,h,size,style)); b.show()
    def edit(self,key,x,y,w):
        e=QLineEdit(getattr(self,key),self)
        if key=='host':e.setPlaceholderText('选择本机网卡' if self.role==0 else '填写 A 端的地址')
        e.textEdited.connect(lambda value:setattr(self,key,value.strip()))
        self.widgets.append((e,x,y,w,50,23,'QLineEdit{background:#041525;color:white;border:1px solid #356280;border-radius:8px;padding-left:10px;font:SIZEpx "Segoe UI"} QLineEdit:focus{border-color:cyan}'))
        e.show()
    def role_icon(self,i):
        pic=QPixmap(64,64); pic.fill(Qt.transparent)
        p=QPainter(pic); p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor('#76faff'),3.5,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        if i==0:
            for y in (10,36):
                p.drawRoundedRect(6,y,52,18,4,4)
                p.drawLine(43,y+9,48,y+9)
        elif i==1:
            for x,y,a,b in [(5,26,58,6),(58,6,42,57),(42,57,5,26),(24,42,58,6)]:
                p.drawLine(x,y,a,b)
        elif i==2:
            for r in (16,26):
                for ang in (-48,132): p.drawArc(32-r,30-r,2*r,2*r,ang*16,96*16)
            p.drawEllipse(28,26,8,8);p.drawLine(32,35,32,56)
        else:
            p.drawRoundedRect(6,8,52,39,4,4); p.drawLine(32,47,32,56);p.drawLine(22,56,42,56)
            for x,y in [(19,29),(31,18),(43,24)]: p.drawLine(x,y,x,37)
        p.end()
        return pic
    def station_map(self):
        from station import StationDialog
        dialog=StationDialog(self)
        dialog.exec();dialog.deleteLater()
    def build(self):
        for b,*_ in self.widgets: b.hide(); b.deleteLater()
        self.widgets=[]
        self.pointer=None
        btn=self.btn
        if not self.page:
            for i,t in enumerate(['单机运行','局域网运行']):
                btn(t,1060+i*225,111,215,52,lambda i=i:self.change(lan=bool(i)),i==self.lan)
            for i,t in enumerate(ROLES):
                icon=self.role_icon(i)
                btn('  '+chr(65+i)+'   '+t,714+425*(i%2),250+157*(i//2),402,138,lambda i=i:self.change(role=i,lan=True),self.lan and i==self.role,26,icon)
            if self.lan:
                self.edit('host',899,602,323); self.edit('port',1320,602,185)
                if self.role==0:btn('本机网卡',1115,674,180,48,self.choose_adapter,False,20)
                btn('检查格式',1320,674,185,48,self.check,False,20)
            btn('本地历史',1275,748,230,66,self.local_view,False,21)
            btn('启动'+ROLES[self.role] if self.lan else '启动单机系统',714,748,539,66,lambda:self.check(True),True,26)
        else:
            btn('关闭窗口' if self.child else '返回启动器',1412,14,162,46,self.back,False,19)
            if self.page==1 and self.lan: btn('查看连接码',544,14,196,46,self.show_keys,False,19)
            if self.page==1 and not self.lan:
                for i,r in enumerate('BCD'):
                    btn(r+' '+ROLES[i+1],491+i*163,14,152,46,lambda r=r:self.focus_role(r),False,19)
        if self.page==1:
            btn('停止服务' if self.on else '启动服务',1161,467,365,48,self.switch_service,not self.on)
        if self.page==2:
            btn('设备配置',390,14,156,46,self.station_map,False,19)
            btn('选择目录',565,14,165,46,self.choose_data,False,19)
            btn('设置起点',745,14,165,46,self.choose_start,False,19)
            btn(str(SPEEDS[self.speed])+' 组/秒   ▾',52,295,195,52,self.choose_speed)
            btn('暂停发布' if self.play else '再次播放' if self.n==self.total else '继续发布',268,295,185,52,lambda:self.change(play=not self.play,restart=self.n==self.total),True)
            btn('重新回放',474,295,175,52,lambda:self.change(restart=True,play=True))
        if self.page==3:
            btn("站点地图",602,14,176,46,self.station_map,False,19)
            btn("提醒偏好",802,14,176,46,self.preferences,False,19)
            btn("返回天气" if self.settings else "订阅设置",1380,400,151,46,lambda:self.change(settings=not self.settings),False,19)
            for i,t in enumerate(MET):
                btn(t,694+i*110,403,101,43,lambda i=i:self.change(idx=i),self.idx==i,20)
                if self.settings: btn('已订阅' if self.sub[i] else '已退订',1388,489+i*107,133,44,lambda i=i:self.toggle(i),self.sub[i],19)
        if self.page==4:
            btn('监测设备',570,14,172,46,self.station_map,False,19)
            self.sync_forecast()
            for i,(label,tab) in enumerate([('数据概览',4),('趋势分析',3),('温度预测',2),('数据管理',0)]):
                btn(label,26+i*157,100,145,48,lambda tab=tab:self.change(tab=tab,offset=0),self.tab==tab or (tab==3 and self.tab==1),20)
            source='历史数据' if self.selection or self.offline else '暂停更新' if self.batch else '实时接收'
            btn('数据来源  /  '+source+'  ▾',1290,100,280,48,self.source_menu,False,19)
            if self.tab in (1,3):
                btn('变化趋势',42,190,148,44,lambda:self.change(tab=3),self.tab==3,19)
                btn('参数关联',200,190,148,44,lambda:self.change(tab=1),self.tab==1,19)
            if self.tab in (0,3):
                for i,label in enumerate(['原始','小时','日','月']):
                    btn(label,1105+i*114,191,101,42,lambda i=i:self.change(grain=i,offset=0),self.grain==i,19)
            if self.tab==0:
                for x,label,delta in [(844,'首页',-10**8),(958,'上一页',-7),(1072,'下一页',7),(1186,'末页',10**8)]:
                    btn(label,x,800,104,46,lambda delta=delta:self.browse(delta),False,18)
                if not self.batch:btn('未齐记录',657,800,155,46,self.records_dialog,False,18)
            if self.tab==2:self.forecast_buttons()
            elif self.tab!=4:btn('导出当前数据',1325,800,218,46,self.export,False,19)
        self.layout_ui(); self.update()
    def export(self):
        summary=self.page==4 and self.tab in (0,3) and self.grain
        rows=list(self.grouped() if summary else self.source_rows())
        if not rows: return
        path,_=QFileDialog.getSaveFileName(self,'导出已接收的完整记录','晴川-历史回放.csv','CSV (*.csv)')
        if path:
            try:
                with open(path,'w',newline='',encoding='utf-8-sig') as f:
                    header=['时段','平均温度(°C)','平均湿度(%RH)','平均气压(hPa)','样本数'] if summary else ['采集时间','温度(°C)','湿度(%RH)','气压(hPa)']
                    csv.writer(f).writerows([header,*rows])
                self.note=f'已导出 {len(rows)} 组记录'
            except OSError: self.note='写入失败，请换一个目录'
            self.update()
    def text(self,x,y,value,size=22,color=WHITE,bold=False):
        font=QFont('Microsoft YaHei UI'); font.setPixelSize(size); font.setBold(bold)
        self.p.setFont(font); self.p.setPen(QColor(color))
        self.p.drawText(QPointF(x,y),str(value))
    def box(self,x,y,w,h):
        grad=QLinearGradient(0,y,0,y+h); grad.setColorAt(0,'#0b2a43'); grad.setColorAt(1,'#051727')
        self.p.setBrush(grad); self.p.setPen(QPen(QColor('#205272'),1.4))
        self.p.drawRoundedRect(QRectF(x,y,w,h),18,18)
    def line(self,x,y,w):
        self.p.setPen(QPen(QColor('#21425b'),1)); self.p.drawLine(QPointF(x,y),QPointF(x+w,y))
    def chart(self,x,y,w,h,series,labels):
        vals=sum(series,[]); low=min(vals)-1; high=max(vals)+1
        if self.page==1: low=0; high=max(10,math.ceil(max(vals)/40)*50)
        for j in range(6):
            yy=y+h*j/5
            self.line(x,yy,w)
            self.text(x-78,yy+6,str(int(high*(5-j)/5)) if self.page==1 else f'{high-(high-low)*j/5:.1f}',18,DIM)
        for j,s in enumerate(labels): self.text(x-20+w*j/(len(labels)-1),y+h+34,s,17,DIM)
        for k,vs in enumerate(series):
            path=QPainterPath()
            for j,v in enumerate(vs):
                px=x+w*j/(len(vs)-1); py=y+h*(high-v)/(high-low)
                (path.lineTo if j else path.moveTo)(px,py)
            if not k:
                fill=QPainterPath(path); fill.lineTo(x+w,y+h); fill.lineTo(x,y+h)
                g=QLinearGradient(0,y,0,y+h); g.setColorAt(0,'#700798ed'); g.setColorAt(1,'#000183fc')
                self.p.fillPath(fill,g)
            self.p.strokePath(path,QPen(QColor(GOLD if k else BLUE),3.4,Qt.DashLine if k else Qt.SolidLine))
            self.p.setBrush(QColor(GOLD if k else BLUE)); self.p.setPen(Qt.NoPen)
            self.p.drawEllipse(QPointF(px,py),6,6)
    def paintEvent(self,event):
        p=QPainter(self); self.p=p
        try:
            p.fillRect(self.rect(),QColor('#020d19'))
            p.translate(self.dx,self.dy); p.scale(self.s,self.s)
            p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
            p.fillRect(0,0,1600,900,QColor('#031528'))
            p.drawPixmap(QRect(33,17,63,39),self.art['0'],QRect(37,9,66,38))
            t=self.text
            t(107,46,'晴川   │',23,DIM)
            t(227,47,['系统启动器','MQTT 服务','数据发布','站点天气','分析预测'][self.page],26,WHITE,True)
            t(1060,44,['协议版本','MQTT','历史回放','历史回放','SQLite'][self.page],19,DIM)
            if self.page and not getattr(self,'offline',False):
                color=GREEN if self.on else GOLD
                p.setPen(Qt.NoPen);p.setBrush(QColor(color))
                p.drawEllipse(QPointF(1171,37),5,5)
                phase=(time.monotonic()-self.flare)/.68
                if 0<=phase<1 and self.on:
                    ink=QColor(color);ink.setAlpha(int(170*(1-phase)))
                    p.setBrush(Qt.NoBrush);p.setPen(QPen(ink,2))
                    p.drawEllipse(QPointF(1171,37),7+phase*10,7+phase*10)
            t(1194,44,self.state if self.page else 'MQTT 3.1.1',19,GREEN if self.page and self.on else DIM)
            self.line(0,73,1600)
            [self.home,self.server,self.publish,self.monitor,self.analysis][self.page]()
        finally: p.end()
    def home(self):
        self.box(25,94,589,780); self.box(635,94,940,780)
        self.p.drawPixmap(QRect(27,178,585,681),self.art['0'],QRect(21,174,618,728))
        t=self.text
        t(65,154,'区域环境监测平台',31,WHITE,True)
        t(715,149,'运行模式',26); self.line(715,192,790)
        t(715,229,'选择当前电脑的角色' if self.lan else '单机将同时启动以下四端',23)
        if self.lan:
            t(715,637,'监听地址' if self.role==0 else '服务器地址')
            t(1244,637,'端口')
            t(715,706,self.note or ('请选择局域网网卡' if self.role==0 else '先启动 A，再凭各角色连接码加入'),18,GOLD if self.note else DIM)
        else:
            t(715,628,'单机运行   /   四个独立进程 · MQTT 本机通信',25,BLUE)
            t(715,688,self.note or '自动启动四个窗口，关闭服务端窗口可一起退出。',21,GOLD if self.note else DIM)
        t(716,853,'F11  全屏切换      ·      点击角色可单独配置局域网运行',17,DIM)
    def server(self):
        t=self.text
        elapsed=f'{self.seconds//3600:02}:{self.seconds//60%60:02}:{self.seconds%60:02}'
        stats=[('在线客户端',str(len(self.clients))+' / 3',GREEN if self.on else DIM),
               ('累计接收',f'{self.received:,}',BLUE),('累计转发',f'{self.forwarded:,}',GOLD),
               ('运行时长',elapsed,WHITE)]
        for i,(label,val,color) in enumerate(stats):
            x=26+i*392
            self.box(x,94,372,125)
            t(x+28,134,label,21,DIM)
            t(x+26,193,val,42,color,True)
        self.box(26,238,1064,304)
        t(60,288,'消息流量',26,WHITE,True)
        t(258,287,'最近 60 秒',18,DIM)
        t(504,287,f'━  接收   {self.rate[-1] if self.on else 0} 条/秒',21,BLUE)
        t(790,287,f'┄  转发   {self.out_rate[-1] if self.on else 0} 条/秒',21,GOLD)
        self.chart(139,327,884,154,[self.rate,self.out_rate],['−60 s','−45 s','−30 s','−15 s','现在'])
        self.probe(139,327,884,154,61,lambda j:[(f'{60-j} 秒前' if j<60 else '当前',DIM),(f'接收   {self.rate[j]} 条/秒',BLUE),(f'转发   {self.out_rate[j]} 条/秒',GOLD)])
        self.box(1110,238,464,304)
        t(1145,288,'服务信息',26,WHITE,True)
        t(1399,285,'●  运行中' if self.on else '●  已停止',20,GREEN if self.on else GOLD)
        self.line(1145,309,390)
        for i,(key,value) in enumerate([('服务地址',self.host),
                                          ('监听端口',self.port),('协议版本','MQTT 3.1.1')]):
            t(1145,348+45*i,key,21,DIM); t(1300,348+45*i,value,22)
        self.box(26,561,867,311); self.box(913,561,661,311)
        t(60,612,'客户端连接',26,WHITE,True)
        t(948,612,'运行日志',26,WHITE,True)
        t(1360,610,'最近 5 条',19,DIM)
        xs=[62,257,526,737]
        for x,h in zip(xs,['设备','客户端 IP','连接时间','状态']): t(x,662,h,20,DIM)
        for i,name in enumerate(ROLES[1:]):
            y=720+56*i
            self.line(60,y-37,790)
            addr,when=self.clients.get(chr(66+i),('—','—'))
            for x,v in zip(xs,[chr(66+i)+'   '+name,addr,when]): t(x,y,v,20)
            t(xs[-1],y,'●  在线' if when!='—' else '○  离线',21,GREEN if when!='—' else DIM)
        self.line(948,632,590)
        for i,(when,msg) in enumerate(self.events):
            y=673+i*41
            warning=any(word in msg for word in ('断开','离线','检查','停止','失败'))
            t(948,y,when,19,DIM); t(1076,y,'提示' if warning else '状态',17,GOLD if warning else BLUE); t(1160,y,msg,19)
    def hero(self,key):
        self.p.drawPixmap(QRect(652,76,948,294),self.art[key],QRect(750,91,922,319) if key=='B' else QRect(667,129,1005,330))
        g=QLinearGradient(652,0,865,0); g.setColorAt(0,'#031528'); g.setColorAt(1,'#00031528')
        self.p.fillRect(QRect(652,76,948,294),g)
    def spark(self,x,y,w,h,vs,color=BLUE):
        if len(vs)<2: return
        low,high=min(vs),max(vs)
        line=QPainterPath()
        for j,v in enumerate(vs):
            ratio=(v-low)/(high-low) if high>low else .5
            (line.lineTo if j else line.moveTo)(x+j*w/(len(vs)-1),y+h*(1-ratio))
        self.p.strokePath(line,QPen(QColor(color),2.6))
    def status(self):
        return '离线' if not self.on else '已完成' if self.n==self.total and not self.outbox else '确认中' if self.outbox and self.n==self.total else '回放中' if self.play else '已暂停'
    def publish(self):
        self.hero('B'); t=self.text
        t(52,124,f'●  原始采集    /    回放 {self.round_id:02}    ·    '+self.status(),22,BLUE)
        t(52,179,self.source[self.n-1][0].replace('T',' ') if self.n>self.start else '等待首条数据',42,WHITE,True)
        t(52,233,f'{self.n-self.start:,}  /  {self.total-self.start:,} 组',24)
        t(510,233,f'{(self.n-self.start)/(self.total-self.start):.1%}',23,BLUE)
        self.p.fillRect(52,253,595,9,QColor('#21425b'))
        self.p.fillRect(52,253,round(595*(self.n-self.start)/(self.total-self.start)),9,QColor(BLUE))
        speed=SPEEDS[self.speed]
        sec=math.ceil((self.total-self.n)/speed)
        stats=[('已提交消息',f'{(self.n-self.start)*3:,} 条'),('设定速率',f'{speed*3 if self.on and self.play else 0} 条/秒'),('剩余样本',f'{self.total-self.n:,} 组'),('按设定速度剩余',f'{sec//60:02}:{sec%60:02}')]
        for i,(name,v) in enumerate(stats):
            x=26+i*392; self.box(x,388,372,111)
            t(x+27,426,name,20,DIM); t(x+26,477,v,34,BLUE if i==1 else WHITE,True)
        self.box(26,518,1548,355)
        t(57,565,'发布主题',26,WHITE,True);t(1120,565,f'代理已确认   {self.acks:,} / {(self.n-self.start)*3:,} 条',19,DIM)
        xs=[60,233,647,867,1100,1400]
        for x,h in zip(xs,['指标','主题','当前值','较上条','最近 24 组','已提交']): t(x,611,h,20,DIM)
        for i,k in enumerate(['temperature','humidity','pressure']):
            y=671+79*i; self.line(60,y-39,1468)
            v=self.source[self.n-1][1][i]; diff=v-self.source[max(0,self.n-2)][1][i]
            t(60,y,MET[i],24,BLUE);t(233,y,'weather/'+k,22)
            t(647,y,f'{v:g} {UNITS[i]}' if self.n>self.start else '—',24)
            t(867,y,(f'{diff:+.1f}' if diff else '持平') if self.n>self.start+1 else '—',22,GOLD if diff>0 else BLUE if diff<0 else DIM)
            self.spark(1100,y-25,179,31,[self.source[j-1][1][i] for j in range(max(self.start+1,self.n-23),self.n+1)])
            t(1400,y,f'{self.n-self.start:,}',23,GREEN)
    def monitor(self):
        self.hero('C'); t=self.text
        data=[self.readings(i) for i in range(3)]
        temp,hum,pressure=[v[-1][1] if v else None for v in data]
        old=[bool(v) and time.monotonic()-self.updated[i]>8 for i,v in enumerate(data)]
        stale=any(old)
        warn=self.warnings(None if old[0] else temp,None if old[1] else hum)
        t(50,128,'站点 01   /   历史天气',22,BLUE)
        if stale or warn:
            message='  ·  '.join(warn)+'提醒' if warn else '保留上次读数'
            self.p.setBrush(QColor('#362b21'));self.p.setPen(QPen(QColor('#996837'),1))
            self.p.drawRoundedRect(QRectF(353,96,276,46),12,12)
            t(376,127,'!    '+message,21,GOLD,True)
        t(47,238,f'{temp:g} °C' if temp!=None else '— °C',85,WHITE,True)
        t(420,191,'湿度   '+(f'{hum:g} %RH' if hum!=None else '—'),26)
        t(420,246,'气压   '+(f'{pressure:g} hPa' if pressure!=None else '—'),26)
        latest='   '.join(MET[i]+' '+v[-1][0][5:]+(' (旧)' if old[i] else '') for i,v in enumerate(data) if v)
        t(52,324,'已断开，等待恢复连接' if not self.on else latest if latest else '请在右侧订阅设置中开启指标' if not any(self.sub) else '正在等待站点发送数据',17,DIM)
        self.box(26,380,1040,493);self.box(1086,380,488,493)
        t(59,435,MET[self.idx]+'趋势   /   '+UNITS[self.idx],25,WHITE,True)
        t(1121,435,'关注的指标' if self.settings else '生活建议',25,WHITE,True)
        self.line(1120,466,420)
        if self.settings:
            for i,name in enumerate(MET):
                y=520+i*107
                t(1121,y,name,24); self.line(1121,y+48,416)
            t(1121,840,'选择天气页要显示的指标',19,DIM)
        else:
            advice=('暂无温度','开启温度订阅后查看建议' if not self.sub[0] else '等收到温度后再推荐穿搭')
            if old[0]:advice=('温度未更新','等待新温度后再推荐穿搭')
            elif temp!=None:
                advice=next((title,msg) for limit,title,msg in [
                    (5,'寒冷','穿厚外套，搭配围巾和手套'),
                    (12,'较冷','建议穿毛衣，外搭保暖夹克'),
                    (18,'微凉','长袖搭配薄外套，方便增减'),
                    (24,'温和','长袖衬衫即可，怕冷可带薄外套'),
                    (29,'暖和','短袖配轻薄长裤，出门更轻便'),
                    (math.inf,'炎热','选择宽松透气的短袖衣物')] if temp<limit)
            t(1120,522,'穿衣   /   '+advice[0],24,GOLD,True)
            t(1120,563,advice[1],21)
            self.line(1120,594,414);self.line(1120,716,414)
            t(1120,642,'湿度感受',23,BLUE,True)
            t(1120,682,'湿度未更新' if old[1] else '暂无湿度读数' if hum==None else '空气偏干，记得补水' if hum<40 else '湿度较高，衣物宜选透气面料' if hum>70 else '湿度适中，日常穿着即可',21)
            t(1120,760,'近期温差',23,BLUE,True)
            vals=[] if old[0] else [v for _,v in data[0]]
            t(1120,804,'等待温度变化' if len(vals)<2 else f'相差 {max(vals)-min(vals):.1f} °C，'+('建议分层穿搭' if max(vals)-min(vals)>6 else '温差不大'),21)
        rows=data[self.idx]
        if rows:
            vs=[v for _,v in rows]
            if len(vs)>1:
                m=min(5,len(vs)-1)
                self.chart(129,512,862,210,[vs],[rows[round(i*(len(rows)-1)/m)][0][11:16] for i in range(m+1)])
            else:t(315,620,'等待下一次更新',22,DIM)
            if len(vs)>1:
                self.probe(129,512,862,210,len(rows),lambda j:[(rows[j][0],DIM),(MET[self.idx]+'    '+f'{vs[j]:g} '+UNITS[self.idx],BLUE)],[(vs,min(vs)-1,max(vs)+1,BLUE)])
            t(59,479,rows[0][0]+'  —  '+rows[-1][0],18,DIM)
            self.line(59,780,967)
            for i,(k,v) in enumerate(zip(['最低','平均','最高','变化'],[min(vs),statistics.mean(vs),max(vs),vs[-1]-vs[0]])):
                t(60+245*i,834,k,20,DIM); t(124+245*i,835,f'{v:.1f}',25,BLUE)
        else:t(296,640,'连接已断开' if not self.on else '等待更新' if self.sub[self.idx] else '请在订阅设置中开启'+MET[self.idx],24,DIM)
    def analysis(self):
        t=self.text; raw=self.source_rows()
        desc=self.selection[1][:12] if self.selection else '冻结窗口' if self.batch else f'回放 {self.round_id:02}'
        state=f'{len(raw):,} 组 · 已归档' if self.selection else f'{len(raw):,} 组 · 已暂停' if self.batch else f'{len(raw):,} / {self.expected:,} 组 · 待补 {self.missing}'
        if not self.selection and not self.batch and self.overdue:state+=f' (超时 {self.overdue})'
        t(670,133,self.db_error or state,19,GOLD if self.db_error or self.missing and not self.selection else BLUE)
        if self.tab==4:
            self.overview(raw,desc);return
        if self.tab==2 and not raw:
            self.draw_predictions(desc);return
        if not raw:
            t(485,473,self.note or '等待接收，或点击「批次与日期」查看历史',25,DIM);return
        if self.tab in (0,3):
            self.trends(raw,desc);return
        if self.tab==2:
            self.draw_predictions(desc);return
        rows=raw;cols=list(zip(*rows))
        if self.tab==1:
            self.box(26,179,1548,694)
            t(400,223,'Pearson 相关系数',22,WHITE,True)
            t(910,235,f'点越亮，重复观测越多    ·    共 {len(rows):,} 组',19,DIM)
            for i,(a,b) in enumerate([(1,2),(1,3),(2,3)]):
                x=76+i*505; u,v=cols[a],cols[b]
                t(x,302,MET[a-1]+' × '+MET[b-1],24)
                if min(len(set(u)),len(set(v)))<2 or len(u)<3:
                    t(x,495,'等待更多不同数值',20,DIM);continue
                r=statistics.correlation(u,v);color=GOLD if r<0 else BLUE
                t(x+236,303,f'r = {r:+.3f}',23,color)
                t(x,335,'线性关系较弱' if abs(r)<.3 else ('同向变化' if r>0 else '反向变化'),17,color)
                for j in range(5):
                    self.line(x+82,360+68*j,317)
                    t(x-8,366+j*68,f'{max(v)-(max(v)-min(v))*j/4:g}',16,DIM)
                self.p.setPen(Qt.NoPen); self.p.setBrush(QColor(color))
                freq=Counter(zip(u,v));peak=max(freq.values())
                radius=2.5 if len(freq)>250 else 4.5
                for (xx,yy),count in freq.items():
                    ink=QColor(color);ink.setAlpha(round(78+177*math.sqrt(count/peak)))
                    self.p.setBrush(ink)
                    self.p.drawEllipse(QPointF(x+82+317*(xx-min(u))/(max(u)-min(u)),360+272*(max(v)-yy)/(max(v)-min(v))),radius,radius)
                t(x+79,665,str(min(u)),17,DIM); t(x+369,665,str(max(u)),17,DIM)
                t(x,717,f'横轴 {MET[a-1]} ({UNITS[a-1]})     纵轴 {MET[b-1]} ({UNITS[b-1]})',18,DIM)
            t(61,770,'正值表示同向变化，负值表示反向变化。相关性不能证明因果关系。',19,DIM)

        t(66,832,self.note or f'{desc}   ·   {len(rows)} 组     {rows[0][0]}  —  {rows[-1][0]}',19,DIM)


    def trends(self,raw,desc):
        t=self.text; rows=self.grouped()
        colors=[BLUE,'#68e5ae',GOLD]
        self.box(26,170,1548,83)
        text=f'{desc}    /    {raw[0][0][:10]}    —    {raw[-1][0][:10]}'
        t(58 if self.tab==0 else 375,223,text if self.tab==0 else text.split(" / ")[-1],19)
        t(844,223,f'{len(rows):,} '+('个时段 · 均值' if self.grain else '个采样点'),19,DIM)
        if self.tab==0:
            for i,name in enumerate(MET):
                x=26+522*i; self.box(x,269,504,127)
                vs=[r[i+1] for r in raw]
                t(x+23,307,name+'均值   /   '+UNITS[i],19,DIM)
                t(x+22,364,f'{sum(vs)/len(vs):.2f}',35,colors[i],True)
                t(x+266,316,f'最高    {max(vs):g}',20)
                t(x+266,363,f'最低    {min(vs):g}',20)
            self.box(26,413,1548,459)
            xs=[62,467,765,1052,1373]
            for x,h in zip(xs,['时段' if self.grain else '采集时间','温度 °C','湿度 %RH','气压 hPa','样本数']):t(x,460,h,21,BLUE)
            end=len(rows)-self.offset
            for j,r in enumerate(reversed(rows[max(0,end-7):end])):
                y=510+43*j;self.line(60,y-30,1460)
                for x,v in zip(xs,[r[0],*[f'{v:.2f}' for v in r[1:4]],r[4]]):t(x,y,v,20)
            t(60,832,self.note or f'第 {1+self.offset//7} / {(len(rows)+6)//7} 页    ·    新到旧    /    顶部按原始样本统计',19,DIM)
        else:
            self.box(26,270,1548,602)
            for i,name in enumerate(MET):
                y=303+147*i;vs=[r[i+1] for r in rows]
                t(60,y+39,name+'   '+UNITS[i],21,colors[i],True)
                t(60,y+81,f'{min(vs):.1f} — {max(vs):.1f}',18,DIM)
                for k in range(3):self.line(310,y+k*52,1180)
                if len(vs)>1:self.spark(310,y,1180,104,vs,colors[i])
                else:t(800,y+65,f'{vs[0]:.2f}',22,colors[i])
            self.probe(310,303,1180,398,len(rows),lambda j:[(rows[j][0],DIM)]+[(f'{MET[k]}   {rows[j][k+1]:.2f} {UNITS[k]}',colors[k]) for k in range(3)])
            m=min(5,len(rows)-1)
            for j in range(m+1):
                tm=rows[round((len(rows)-1)*j/max(1,m))][0]
                t(255+j*1180/max(1,m),758,tm[5:16] if len(tm)>7 else tm,17,DIM)
            t(60,832,self.note or '悬停查看同一时点的三项读数。各图纵轴独立，横轴按样本顺序等距排列。',19,DIM)
