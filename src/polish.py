import time,math
from PySide6.QtWidgets import (QDialog,QGridLayout,QPushButton,QLabel,QSpinBox,QCheckBox,QMenu)
from PySide6.QtCore import Qt,QTimer,QPointF,QRectF,QSettings
from PySide6.QtGui import QColor,QPen

CYAN='#42e6fa'
AMBER='#ffbf62'
MINT='#70dfbe'
MUTED='#a5bfd6'

class Polish:
    def init_polish(self):
        self.setMouseTracking(True)
        self.pointer=None
        self.prefs=QSettings('QingChuan','WeatherLab8')
        self.notifications=self.prefs.value('enabled',True,type=bool)
        self.limits=[self.prefs.value(k,v,type=int) for k,v in zip(('cold','hot','dry','wet'),(5,30,30,85))]
        self.anim=QTimer(self)
        self.anim.timeout.connect(self.frame)
        self.anim.start(65)
        self.flare=0
        self.was_max=False
    def frame(self):
        if self.page in (2,3) and self.on and time.monotonic()-self.flare<.68 and not self.isMinimized():
            self.update()
    def mouseMoveEvent(self,event):
        pos=event.position()
        self.pointer=((pos.x()-self.dx)/self.s,(pos.y()-self.dy)/self.s)
        if self.page:self.update()
    def leaveEvent(self,event):
        self.pointer=None;self.update()
    def probe(self,x,y,w,h,total,make,spans=None):
        if not self.pointer or total<2:return
        a,b=self.pointer
        if not (x<=a<=x+w and y<=b<=y+h):return
        j=round((a-x)/w*(total-1));px=x+w*j/(total-1)
        lines=make(j)
        p=self.p;p.save()
        p.setPen(QPen(QColor('#91dff9'),1.6,Qt.DashLine))
        p.drawLine(QPointF(px,y),QPointF(px,y+h))
        for vs,low,high,tint in spans or []:
            py=y+h*(high-vs[j])/(high-low)
            p.setBrush(QColor(tint));p.setPen(QPen(QColor('#ffffff'),2))
            p.drawEllipse(QPointF(px,py),5.3,5.3)
        width=295; height=22+31*len(lines)
        left=px+17 if px+width+17<x+w else px-width-17
        top=max(y-12,min(y+h-height,b-height/2))
        p.setBrush(QColor('#f5071d31'));p.setPen(QPen(QColor('#44819d'),1.3))
        p.drawRoundedRect(QRectF(left,top,width,height),12,12)
        for k,(msg,c) in enumerate(lines):self.text(left+17,top+32+k*31,msg,19,c)
        p.restore()
    def warnings(self,temp,hum):
        if not self.notifications or not self.on:return []
        low,high,dry,wet=self.limits
        out=[]
        if temp is not None:
            if temp<=low:out.append('低温')
            elif temp>=high:out.append('高温')
        if hum is not None:
            if hum<=dry:out.append('干燥')
            elif hum>=wet:out.append('高湿')
        return out
    def preferences(self):
        dlg=QDialog(self);dlg.setWindowTitle('天气提醒偏好');dlg.setMinimumWidth(480)
        dlg.setStyleSheet("""QDialog{background:#06192d} QWidget{color:#e2f3ff;font:16px 'Microsoft YaHei UI'}
        QSpinBox,QPushButton{background:#10324b;border:1px solid #286080;border-radius:7px;padding:9px}
        QPushButton:hover{background:#116695} QCheckBox::indicator{width:20px;height:20px}""")
        g=QGridLayout(dlg);g.setContentsMargins(26,24,26,24);g.setSpacing(17)
        flag=QCheckBox('显示站点温湿度提醒');flag.setChecked(self.notifications);g.addWidget(flag,0,0,1,4)
        g.addWidget(QLabel('仅用于历史回放，达到设定值时在天气页提示。'),1,0,1,4)
        boxes=[]
        for j,(title,v) in enumerate(zip(['低温 ≤','高温 ≥','干燥 ≤','高湿 ≥'],self.limits)):
            spin=QSpinBox();spin.setRange(-50 if j<2 else 0,60 if j<2 else 100)
            spin.setSuffix(' °C' if j<2 else ' %');spin.setValue(v);boxes.append(spin)
            g.addWidget(QLabel(title),2+j//2,j%2*2);g.addWidget(spin,2+j//2,j%2*2+1)
        note=QLabel('偏好保存在这台电脑上。');g.addWidget(note,4,0,1,4)
        def save():
            vals=[box.value() for box in boxes]
            if vals[0]>=vals[1] or vals[2]>=vals[3]:
                note.setText('请将下限设为小于上限的数值。');return
            self.notifications=flag.isChecked();self.limits=vals
            for key,v in zip(('enabled','cold','hot','dry','wet'),[self.notifications,*vals]):self.prefs.setValue(key,v)
            self.prefs.sync();dlg.accept();self.update()
        for j,(lbl,fn) in enumerate([('取消',dlg.reject),('保存设置',save)]):
            b=QPushButton(lbl);b.clicked.connect(fn);g.addWidget(b,5,2*j,1,2)
        dlg.exec()
    def choose_speed(self):
        from ui import SPEEDS
        m=QMenu(self)
        m.setStyleSheet('QMenu{background:#082039;color:white;font:16px "Microsoft YaHei UI";border:1px solid #3484a8} QMenu::item{padding:10px 24px} QMenu::item:selected{background:#095898}')
        for i,s in enumerate(SPEEDS):
            a=m.addAction(f'{s} 组/秒    '+('快速回放' if i==4 else ''))
            a.setCheckable(True);a.setChecked(i==self.speed)
        from PySide6.QtCore import QPoint
        action=m.exec(self.mapToGlobal(QPoint(round(self.dx+52*self.s),round(self.dy+350*self.s))))
        if action:self.change(speed=m.actions().index(action))
        m.deleteLater()
    def choose_adapter(self):
        from PySide6.QtNetwork import QNetworkInterface
        from PySide6.QtWidgets import QInputDialog,QMessageBox
        import ipaddress
        choices={}
        for card in QNetworkInterface.allInterfaces():
            if not card.flags() & QNetworkInterface.IsUp:continue
            for entry in card.addressEntries():
                ip=entry.ip().toString()
                if ':' in ip:continue
                addr=ipaddress.ip_address(ip)
                if (addr.is_private or addr in ipaddress.ip_network("100.64.0.0/10")) and not addr.is_loopback and not addr.is_link_local:
                    choices[f'{ip}    ·    {card.humanReadableName()}']=ip
        if not choices:
            QMessageBox.information(self,'网卡地址','未找到局域网 IPv4 地址，请先连接演示网络。')
            return
        label,ok=QInputDialog.getItem(self,'选择服务地址','请选择与另外三台电脑连接同一网络的网卡',list(choices),0,False)
        if ok:self.change(host=choices[label])
