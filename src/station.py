"""Offline schematic. Coordinates are fictional, not surveyed campus locations."""
from pathlib import Path
from datetime import datetime
import time,sys,json,math,os
from PySide6.QtCore import Qt,QTimer,QPointF,QRectF
from PySide6.QtGui import QColor,QPen,QPainter,QPainterPath,QFont
from PySide6.QtWidgets import (QWidget,QDialog,QHBoxLayout,QVBoxLayout,QLabel,
    QLineEdit,QPushButton,QMessageBox,QComboBox)
import network as net

PATH=Path(os.environ.get('QC_STATION',Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent/'station.json'))
SENSORS=['QC-T001','QC-H001','QC-P001']
def profile(name,place,x,y,rev):
    name=name.strip();place=place.strip()
    if not (0<len(name)<=20 and 0<len(place)<=24 and 0<=x<=800 and 0<=y<=600 and 0<=rev<2**63):
        raise ValueError('设备信息超出范围')
    return dict(station_id='01',device_id='QC-001',name=name,location=place,x=x,y=y,
                longitude=round(121.205+x*.00002,6),latitude=round(31.294-y*.00002,6),
                location_type='simulated',revision=rev,sensors=SENSORS)
def parse(raw):
    d=json.loads(raw)
    if not isinstance(d,dict) or d.get('station_id')!='01':raise ValueError()
    return profile(str(d['name']),str(d['location']),float(d['x']),float(d['y']),int(d['revision']))
def load():
    if PATH.exists():return parse(PATH.read_bytes())
    return profile('嘉定校区环境监测站','中央草坪',405,308,1)
def publish(app):
    if app.on:
        app.client.publish(net.INFO,json.dumps(app.site),qos=1,retain=True)
        app.client.publish(net.STATUS,'online',qos=1,retain=True)

class Campus(QWidget):
    def __init__(self,dlg):
        super().__init__()
        self.dlg=dlg;self.zoom=1;self.pan=QPointF();self.start=None
        self.setMinimumSize(425,338);self.setMouseTracking(True)
    def scale(self):
        return min(self.width()/800,self.height()/600)*self.zoom
    def centre(self):return QPointF(self.width()/2,self.height()/2)
    def project(self,pt):
        return (pt-QPointF(400,300))*self.scale()+self.centre()+self.pan
    def focus(self):
        self.zoom=1.55;self.pan=(QPointF(400,300)-self.dlg.pt)*self.scale();self.update()
    def adjust(self,factor,where=None):
        p=where if where is not None else self.centre()
        old=self.zoom;self.zoom=min(4,max(1,self.zoom*factor))
        self.pan=(p-self.centre())-(p-self.centre()-self.pan)*(self.zoom/old)
        if self.zoom==1:self.pan=QPointF()
        self.update()
    def wheelEvent(self,e):self.adjust(1.25 if e.angleDelta().y>0 else .8,e.position())
    def mousePressEvent(self,e):
        self.start=e.position();self.base=self.pan
    def mouseMoveEvent(self,e):
        if self.start is not None:
            shift=e.position()-self.start
            if shift.manhattanLength()>4:
                q=self.base+shift;s=self.scale()
                self.pan=QPointF(max(-380*s,min(380*s,q.x())),max(-280*s,min(280*s,q.y())))
                self.update()
        hit=self.dlg.known and (self.project(self.dlg.pt)-e.position()).manhattanLength()<30
        self.setCursor(Qt.PointingHandCursor if hit else Qt.OpenHandCursor)
        self.setToolTip(self.dlg.tip if hit else '')
    def mouseReleaseEvent(self,e):
        if self.start is None:return
        click=(e.position()-self.start).manhattanLength()<=4;self.start=None
        if not click:return
        pt=(e.position()-self.centre()-self.pan)/self.scale()+QPointF(400,300)
        if self.dlg.edit and 0<=pt.x()<=800 and 0<=pt.y()<=600:
            self.dlg.pt=pt
            x,y=pt.x(),pt.y()
            if y<250:name='教学区' if x<260 else '图书馆' if x<540 else '实验楼'
            elif x<260:name='运动场'
            elif x>540:name='校园湖'
            else:name='中央草坪' if y<402 else '学生活动中心'
            self.dlg.place.setText(name)
            self.dlg.refresh()
        elif self.dlg.known and (self.project(self.dlg.pt)-e.position()).manhattanLength()<35:
            self.focus();self.dlg.details.show()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor('#071a2a'))
        p.translate(self.centre()+self.pan);p.scale(self.scale(),self.scale());p.translate(-400,-300)
        def rect(x,y,w,h,col,edge,r=6):
            p.setBrush(QColor(col));p.setPen(QPen(QColor(edge),1.6));p.drawRoundedRect(QRectF(x,y,w,h),r,r)
        def label(x,y,s,color='#bbd9e8',size=16):
            p.setFont(QFont('Microsoft YaHei UI',size));p.setPen(QColor(color));p.drawText(QPointF(x,y),s)
        rect(0,0,800,600,'#0c2637','#24465a')
        for x,y,w,h in [(30,36,211,193),(280,36,240,193),(560,36,210,193),(30,270,212,288),(280,270,240,112),(280,421,240,137),(560,270,210,288)]:
            rect(x,y,w,h,'#103b3e','#205458',15)
        for x in (260,540):
            for width,col in [(19,'#20475c'),(2,'#568299')]:
                p.setPen(QPen(QColor(col),width));p.drawLine(x,0,x,600)
        for y in (250,402):
            for width,col in [(18,'#20475c'),(2,'#568299')]:
                p.setPen(QPen(QColor(col),width));p.drawLine(0 if y==250 else 260,y,800 if y==250 else 540,y)
        for x,y,w,h in [(51,61,157,29),(51,107,157,29),(51,153,157,29),(322,65,155,95),
                        (582,57,63,120),(675,57,65,120),(310,443,83,66),(416,443,77,66)]:
            rect(x,y,w,h,'#23516a','#46829a')
        rect(61,296,147,212,'#174958','#65b6bc',72)
        rect(78,314,113,176,'#18504b','#488d8a',56)
        rect(600,307,126,182,'#0b4568','#217797',56)
        # Paths, tree rows and water contours in schematic coordinates.
        for x,y in [(35,236),(290,236),(563,236),(43,563),(286,563),(570,563)]:
            for j in range(9):
                p.setPen(Qt.NoPen);p.setBrush(QColor('#28665e'))
                p.drawEllipse(QPointF(x+j*21,y),4,4)
        for y in [365,386,407,428]:
            p.setPen(QPen(QColor('#287394'),1.6))
            p.drawLine(630,y,678,y);p.drawLine(687,y,696,y)
        for j in range(4):rect(328+j*35,78,20,66,'#183b54','#325d75',2)
        p.setPen(QPen(QColor('#417971'),1))
        p.drawLine(78,402,191,402);p.setBrush(Qt.NoBrush);p.drawEllipse(QPointF(135,402),22,22)
        for x,y,s in [(96,213,'教学区'),(359,200,'图书馆'),(625,209,'实验楼'),(100,541,'运动场'),(354,367,'中央草坪'),(360,543,'学生活动中心'),(640,530,'校园湖')]:
            label(x,y,s,size=13)
        label(746,29,'↑ N',size=12)
        p.resetTransform()
        if self.dlg.known:
            pos=self.project(self.dlg.pt)
            p.setPen(Qt.NoPen)
            for rad,alpha in [(25,42),(15,90),(8,255),(3,255)]:
                col=QColor(self.dlg.color if rad>3 else 'white');col.setAlpha(alpha)
                p.setBrush(col);p.drawEllipse(pos,rad,rad)
            x=max(4,min(self.width()-116,pos.x()-56));y=pos.y()-64 if pos.y()>70 else pos.y()+22
            rect(x,y,112,35,'#052035',self.dlg.color)
            label(x+10,y+23,self.dlg.badge,self.dlg.color,10)
        p.end()

class StationDialog(QDialog):
    def __init__(self,app):
        super().__init__(app)
        self.app=app;self.edit=app.page==2
        self.setWindowTitle('晴川   /   监测站地图');self.resize(min(1100,app.width()),min(720,max(530,app.height())))
        self.setStyleSheet("""QDialog,QLabel {background:#081e31;color:#dceffa;font:15px 'Microsoft YaHei UI'}
        QPushButton,QLineEdit,QComboBox{background:#10324b;color:#dceffa;border:1px solid #286583;border-radius:8px;padding:8px;font:15px 'Microsoft YaHei UI'}
        QPushButton:hover{background:#116193} QComboBox QAbstractItemView{background:#10324b;color:white}""")
        self.pt=QPointF();self.known=False;self.color='#42e3fb';self.badge='';self.tip=''
        root=QHBoxLayout(self);left=QVBoxLayout();right=QVBoxLayout()
        root.addLayout(left,1);root.addLayout(right)
        self.map=Campus(self)
        left.addWidget(QLabel('嘉定校区   /   离线示意图     ·     模拟部署，非实测坐标'))
        left.addWidget(self.map,1)
        tools=QHBoxLayout();left.addLayout(tools)
        def btn(layout,text,fn):
            b=QPushButton(text);b.setAutoDefault(False);b.clicked.connect(lambda:fn());layout.addWidget(b);return b
        btn(tools,'＋',lambda:self.map.adjust(1.25));btn(tools,'－',lambda:self.map.adjust(.8))
        btn(tools,'全图',lambda:self.map.adjust(.2));btn(tools,'定位站点',lambda:self.known and self.map.focus())
        tools.addStretch()
        left.addWidget(QLabel('单击选择安装位置，拖动平移，滚轮缩放' if self.edit else '点击标记定位   ·   拖动平移   ·   滚轮缩放'))
        self.head=QLabel();self.head.setFixedWidth(286);right.addWidget(self.head)
        self.previous=None;self.history=QComboBox();self.history.setFixedWidth(286)
        if app.page==4:
            self.history.addItem('当前设备   /   实时位置',None)
            for raw, in app.archive.db.execute('SELECT body FROM station_versions ORDER BY rev DESC'):
                d=parse(raw);r=d['revision']
                self.history.addItem(('初始' if r==1 else datetime.fromtimestamp(r/1e9).strftime('%m-%d %H:%M:%S'))+'  '+d['location'],d)
            if app.offline and self.history.count()>1:self.history.setCurrentIndex(1)
            right.addWidget(self.history)
        if self.edit:
            self.pt=QPointF(app.site['x'],app.site['y'])
            self.name=QLineEdit(app.site['name']);self.place=QLineEdit(app.site['location'])
            for title,w,n in [('设备名称',self.name,20),('安装位置描述',self.place,24)]:
                right.addWidget(QLabel(title));right.addWidget(w);w.setMaxLength(n)
        self.details=QLabel();self.details.setTextFormat(Qt.PlainText);self.details.setWordWrap(True)
        self.details.setFixedWidth(286);right.addWidget(self.details)
        right.addStretch()
        if self.edit:
            b=btn(right,'保存并发布',self.save);b.setStyleSheet('background:#006dc0')
        btn(right,'返回天气' if app.page==3 else '关闭',self.reject)
        self.history.currentIndexChanged.connect(self.refresh)
        self.timer=QTimer(self);self.timer.timeout.connect(self.refresh);self.timer.start(400)
        self.refresh()

    def refresh(self):
        a=self.app;old=self.history.currentData()
        d=old or a.site
        self.known=bool(d)
        online=a.on and (self.edit or a.site_online)
        status='位置档案' if old else '在线' if online else '离线' if d else '等待配置'
        self.color='#44edca' if online and not old else '#ffbf67'
        self.head.setText(f'<b style="color:{self.color}">● {status}</b>　 QC-001')
        self.badge='  QC-001';self.tip='监测站 01'
        text='暂无位置记录。\n请等待发布端配置。'
        if d:
            if self.edit:d=profile('x','x',self.pt.x(),self.pt.y(),1)
            else:
                self.pt=QPointF(d['x'],d['y'])
                if self.previous!=self.pt and self.map.zoom>1:self.map.focus()
                self.previous=self.pt
            text='' if self.edit else d['name']+'\n'+d['location']+'\n\n'
            text+=f"模拟经度   {d['longitude']:.6f}°\n模拟纬度   {d['latitude']:.6f}°"
            if old:
                counts=a.archive.db.execute('SELECT count(*),min(ts),max(ts) FROM station_samples JOIN readings USING(run,seq) WHERE rev=?',(d['revision'],)).fetchone()
                text+=f'\n\n关联完整组   {counts[0]}\n{counts[1] or ""}\n{counts[2] or ""}\n\n按发布时的位置版本归档'
            elif not self.edit:
                text+='\n\n'
                for i,(name,unit) in enumerate(zip(['温度','湿度','气压'],['°C','%','hPa'])):
                    readings=a.readings(i)
                    value='未订阅' if not a.sub[i] else '等待' if online else '离线'
                    if readings and online and a.read_rev[i]==d['revision']:
                        stale=time.monotonic()-a.updated[i]>8
                        value=f'{readings[-1][1]:g} {unit}'+('  旧' if stale else '')
                        if i==0:self.badge=value;self.tip='温度  '+value
                    text+=f'{SENSORS[i]}   {name}   {value}\n'
                text+='\n最近收包   '+a.site_time
                if a.page==4 and a.history:text+=f'\n本轮完整率   {len(a.history)/(len(a.history)+a.missing):.2%}'
            else:text+='\n\nQC-T001    温度\nQC-H001    湿度\nQC-P001    气压'
        self.details.setText(text);self.map.update()
    def save(self):
        try:
            data=profile(self.name.text(),self.place.text(),self.pt.x(),self.pt.y(),time.time_ns())
            tmp=PATH.with_suffix('.tmp')
            tmp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
            tmp.replace(PATH)
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self,'保存失败',str(exc));return
        self.app.site=data;publish(self.app)
        if not self.app.on:QMessageBox.information(self,'已保存','连接恢复后自动发布。')
        self.accept()
