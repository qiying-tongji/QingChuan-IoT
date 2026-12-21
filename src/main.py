import station
from bisect import insort
import multiprocessing as mp
import time,os,subprocess,threading,json,uuid,queue,socket
from collections import deque
from PySide6.QtWidgets import QInputDialog,QMessageBox
from ui import *
import network as net
import dataset,filters
from archive import Archive,aggregate,sqlite3

class App(Screen):
    def __init__(self,config=None):
        self.site=None;self.site_online=False;self.site_time='—';self.read_rev=[0]*3
        self.source=[]; self.total=0; self.start=0; self.outbox=deque(); self.acks=0; self.ready_at=0; self.pipe=None;self.child=bool(config); self.workers={}; self.clients={}
        self.lan_backup=None;self.state='未连接'; self.service=self.client=None
        self.archive=None;self.unsaved=[];self.db_error=''
        self.offline=False; self.selection=None; self.grain=0;self.cached=None
        self.retired=set();self.epoch=0
        self.reset_data()
        super().__init__()
        self.poll=QTimer(self);self.poll.timeout.connect(self.drain);self.poll.start(80)
        if config:
            self.host,self.port,role,key,self.pipe=config
            self.begin(role,key)
            threading.Thread(target=self.commands,daemon=True).start()
    def commands(self):
        try:
            while True: net.events.put((self.pipe.recv(),))
        except (EOFError,OSError):net.events.put(('quit',))
    def focus_role(self,r):
        item=self.workers.get(r)
        if item and item[0].is_alive():
            try:
                item[1].send('focus');return
            except OSError: pass
        rx,tx=mp.Pipe(duplex=False)
        proc=mp.Process(target=launch,args=((self.host,self.port,r,net.keys[r],rx),))
        proc.start();rx.close();self.workers[r]=(proc,tx)
    def show_keys(self):
        QMessageBox.information(self,'临时连接码',f'服务地址  {self.host}  端口 {self.port}\n仅用于隔离的演示局域网，按角色分发。\n\n'+'\n'.join(f'{r}   {ROLES[i+1]}     {net.keys[r]}' for i,r in enumerate('BCD')))
    def reset_data(self):
        self.updated=[0.0]*3;self.run=None;self.seq=[0]*3;self.buffers=[deque(maxlen=72) for _ in range(3)]
        self.latest_time=[""]*3; self.restore=False; self.overdue=0; self.seen={}; self.times={}; self.high=0; self.history=[]; self.missing=0; self.expected=0; self.snapshot=[]; self.batch=0
    def local_view(self):
        self.site=None;self.site_online=False
        self.archive=Archive();self.offline=True;self.page=4
        self.setWindowTitle('晴川  /  本地历史')
        self.state='本地历史';self.on=False;self.tab=4;self.grain=2
        self.reset_data();self.selection=None;self.cached=None
        runs=self.archive.list_runs()
        if runs:
            key,label,_,_,_,start,end=runs[0]
            self.show_archive(key,label,start[:10],end[:10],self.archive.read(key))
        else:self.build()
    def show_archive(self,key,label,start,end,rows):
        self.selection=(key,label,start,end,rows)
        self.cached=None;self.change(batch=0,offset=0)
    def select_range(self):
        filters.choose(self)
    def follow(self):
        self.selection=None;self.cached=None;self.change(batch=0,offset=0)
    def source_rows(self):
        if self.selection:return self.selection[-1]
        return self.snapshot if self.batch else self.history
    def grouped(self):
        rows=self.source_rows()
        token=(id(rows),len(rows),self.grain)
        if self.cached is None or self.cached[0]!=token:
            self.cached=(token,aggregate(rows,self.grain))
        return self.cached[1]
    def browse(self,delta):
        last=max(0,(len(self.grouped())-1)//7*7)
        self.change(offset=max(0,min(last,self.offset+delta)))
    def begin(self,r,key):
        self.offline=False
        self.site=None;self.site_online=False;self.site_time='—';self.read_rev=[0]*3
        if r=='B':
            try:
                self.site=station.load()
                self.source=dataset.load()
            except (OSError,ValueError,TypeError,KeyError) as e:
                QMessageBox.warning(self,'数据加载失败',str(e));return
            self.total=len(self.source); self.start=0; self.outbox.clear();self.acks=0
        self.page='ABCD'.index(r)+1
        self.setWindowTitle('晴川  /  '+r+' '+ROLES[self.page-1]+'   ·   课程数据   |   F11 全屏')
        self.on=False; self.state='连接中';self.note=''
        self.n=0;self.play=True;self.round_id=1;self.batch=self.offset=0
        self.retired.clear();self.epoch=0
        self.reset_data();self.sub=[True]*3;self.settings=False
        if r=='D':
            self.archive=Archive()
            self.selection=None;self.cached=None;self.tab=4
        if r=='A':
            net.keys={r:os.urandom(6).hex() for r in 'BCD'}
            self.switch_service()
        else:
            self.run_id=uuid.uuid4().hex;self.run_epoch=time.time_ns()
            self.client=net.connect(r,self.host,self.port,key,self.sub)
        self.timer.start();self.build()
    def check(self,start=False):
        if not self.lan:
            self.lan_backup=(self.host,self.port)
            self.host='127.0.0.1';self.port='1889'
        try:
            ip=ipaddress.IPv4Address(self.host)
            if ip.is_unspecified or ip.is_multicast or not (ip.is_private or ip in ipaddress.ip_network('100.64.0.0/10')) or not self.port.isascii() or not self.port.isdecimal() or not 0<int(self.port)<65536: raise ValueError
            self.port=str(int(self.port))
        except ValueError:
            self.note='请填写本机或私有 IPv4 地址和有效端口';self.update();return
        if self.lan and ip.is_loopback:
            self.note='四机请使用 A 端局域网地址';self.update();return
        if not start:
            self.note='地址格式正确，启动后验证 MQTT 连接';self.update();return
        role='ABCD'[self.role] if self.lan else 'A'
        key=''
        if role!='A':
            key,ok=QInputDialog.getText(self,'连接 MQTT',role+' 端连接码（由 A 端提供）',QLineEdit.Password)
            if not ok or not key.strip():return
        self.begin(role,key.strip())
    def switch_service(self):
        self.clients.clear()
        if self.service:
            self.service.close();self.service=None
            self.on=False;self.state='已停止';self.log('代理已停止')
        else:
            self.reset_stats();self.baseline=(0,0)
            self.state='启动中';self.service=net.Service(self.host,self.port)
        self.build()
    def change(self,**kw):
        self.note=''
        if kw.pop('restart',False):
            kw['n']=self.start;self.acks=0;self.outbox.clear()
            self.round_id+=1;self.run_id=uuid.uuid4().hex;self.run_epoch=time.time_ns()
        if kw.get('batch')==1:self.snapshot=list(self.source_rows());self.selection=None;self.cached=None
        for k,v in kw.items():setattr(self,k,v)
        self.build()
    def choose_start(self):
        index,ok=QInputDialog.getInt(self,'设置起点','从第几组开始（将开启新批次）',self.start+1,1,self.total)
        if ok:
            self.start=index-1
            self.change(restart=True,play=True)
    def choose_data(self):
        folder=QFileDialog.getExistingDirectory(self,'选择含三份 TXT 的目录',str(dataset.DEFAULT))
        if not folder:return
        try:rows=dataset.load(folder)
        except (OSError,ValueError,TypeError,KeyError) as e:
            QMessageBox.warning(self,'文件无效',str(e));return
        self.source=rows;self.total=len(rows);self.start=0
        self.change(restart=True,play=False)
    def toggle(self,i):
        self.sub[i]=not self.sub[i]
        self.buffers[i].clear()
        if self.on:
            if self.sub[i]: self.client.subscribe(net.topics[i],1)
            else:self.client.unsubscribe(net.topics[i])
        self.build()
    def tick(self):
        if not self.on:return
        if self.page==4 and self.archive and self.run:
            try:
                self.overdue=self.archive.db.execute(
                    "SELECT count(*) FROM partials WHERE run=? AND first_seen<=?",
                    (self.run,time.time()-10)).fetchone()[0]
            except sqlite3.Error:self.db_error='读取失败，请检查磁盘'
        if self.page==1:
            self.seconds+=1
            self.rate=self.rate[1:]+[self.received-self.baseline[0]]
            self.out_rate=self.out_rate[1:]+[self.forwarded-self.baseline[1]]
            self.baseline=(self.received,self.forwarded)
        if self.page==2:
            while self.outbox and self.outbox[0].is_published():
                self.acks+=1;self.outbox.popleft()
            if self.play and time.monotonic()>=self.ready_at and len(self.outbox)<600:
                for _ in range(min(self.total-self.n,SPEEDS[self.speed])):
                    ts,values=self.source[self.n]
                    self.flare=time.monotonic();self.n+=1
                    for topic,value in zip(net.topics,values):
                        payload=dict(run=self.run_id,epoch=self.run_epoch,batch=self.round_id,seq=self.n,time=ts,value=value,
                                     start=self.start+1,total=self.total,station='01',revision=self.site['revision'])
                        self.outbox.append(self.client.publish(topic,json.dumps(payload),qos=1))
                if self.n==self.total:self.change(play=False)
        self.update()
    def accept(self,topic,raw):
        self.site_time=datetime.now().strftime('%H:%M:%S')
        if topic==net.STATUS:
            self.site_online=raw==b'online'
            return
        if topic==net.INFO:
            self.site=station.parse(raw)
            if self.page==4 and self.archive:
                with self.archive.db:
                    self.archive.db.execute('INSERT OR IGNORE INTO station_versions VALUES(?,?)',
                        (self.site['revision'],json.dumps(self.site)))
            return
        i=net.topics.index(topic)
        if not self.sub[i] or not self.on:return
        d=json.loads(raw);seq=int(d['seq']);value=float(d['value']);tm=d['time']
        run=d['run'];batch=int(d['batch']);first=int(d['start']);total=int(d['total'])
        epoch=int(d.get('epoch',0))
        if not isinstance(run,str) or not run or d.get('station','01')!='01':return
        if not 1<=first<=seq<=total<2**63 or not math.isfinite(value) or abs(value)>9999:return
        tm=datetime.strptime(tm,'%Y-%m-%dT%H:%M:%S').strftime('%Y-%m-%d %H:%M:%S')
        rev=int(d.get('revision',0))
        if not 0<=rev<2**63:return
        count=total-first+1
        # D archives even a delayed fragment of a previous replay.
        if self.page==4 and self.archive:
            self.unsaved.append((run,batch,count,seq,tm,i,value,time.time(),rev))
        if run!=self.run:
            if run in self.retired or (epoch and epoch<self.epoch):return
            if self.run:self.retired.add(self.run)
            save=(self.batch,self.snapshot,self.offset)
            self.cached=None;self.reset_data()
            if save[0] or self.selection:self.batch,self.snapshot,self.offset=save
            self.run=run;self.epoch=epoch;self.round_id=batch
            self.first=first;self.expected=count
            self.restore=self.page==4
            self.build()
        if (first,count,batch)!=(self.first,self.expected,self.round_id):return
        if self.times.setdefault(tm,seq)!=seq:return
        group=self.seen.setdefault(seq,{'time':tm})
        if group['time']!=tm or i in group:return
        group[i]=value
        self.high=max(self.high,seq)
        buf=self.buffers[i]
        latest=tm>self.latest_time[i]
        if latest:
            if hasattr(self,'read_rev'):self.read_rev[i]=rev
            self.latest_time[i]=tm
            self.flare=self.updated[i]=time.monotonic()
            self.seq[i]=seq
            buf.append((tm,value))
        elif buf and (len(buf)<buf.maxlen or tm>buf[0][0]):
            points=list(buf)
            insort(points,(tm,value))
            buf.clear();buf.extend(points)
    def readings(self,i):
        return list(self.buffers[i]) if self.on and self.sub[i] else []
    def flush(self):
        if self.archive and self.unsaved:
            try:
                if self.restore:
                    self.history=self.archive.read(self.run)
                    stored=self.archive.db.execute(
                        "SELECT max(seq) FROM (SELECT seq FROM readings WHERE run=? UNION ALL SELECT seq FROM partials WHERE run=?)",
                        (self.run,self.run)).fetchone()[0]
                    self.high=max(self.high,stored or 0)
                    self.restore=False
                for run,row in self.archive.ingest(self.unsaved):
                    if run==self.run:insort(self.history,row)
                self.missing=max(0,self.high-self.first+1-len(self.history))
                self.overdue=min(self.overdue,self.missing)
                self.unsaved.clear();self.db_error=''
            except sqlite3.Error:
                self.db_error='写入失败，请检查磁盘'
    def drain(self):
        if not self.page or net.events.empty():return
        for _ in range(2500):
            try:kind,*args=net.events.get_nowait()
            except queue.Empty:break
            if kind=='focus':
                self.showMaximized();self.raise_();self.activateWindow()
            elif kind=='quit':self.close();return
            elif kind=='ready' and self.service:
                self.on=True;self.state='运行中';self.log('MQTT 代理已启动');self.build()
                if not self.lan:
                    for r in 'CDB':
                        if r not in self.workers:self.focus_role(r)
            elif kind=='fail':
                self.service=None;self.on=False;self.state='启动失败';self.log('请检查网卡地址和端口占用')
                if not self.lan:self.log('可改用局域网模式自选端口')
                self.build()
            elif kind in ('join','left'):
                r=args[0]
                if kind=='join':self.clients[r]=(args[1],datetime.now().strftime('%H:%M:%S'))
                else:self.clients.pop(r,None)
                self.log(r+(' 端已连接' if kind=='join' else ' 端已离线'))
            elif kind=='in':self.received+=1
            elif kind=='out':self.forwarded+=1
            elif kind=='up':
                self.on=True
                if self.page==2:station.publish(self)
                self.state='已连接';self.ready_at=time.monotonic()+1.5
            elif kind in ('down','denied'):
                self.site_online=False
                self.on=False;self.state='认证失败' if kind=='denied' or self.state=='认证失败' else '重连中'
                # Hide cached values while offline; preserve ordering across reconnects.
            elif kind=='data':
                try:self.accept(*args)
                except sqlite3.Error:self.db_error="位置归档失败"
                except (ValueError,TypeError,KeyError,OverflowError):pass
        self.flush()
        if self.page==4:self.sync_forecast()
        self.update()
    def shutdown(self):
        self.flush()
        if self.archive:
            self.archive.close();self.archive=None
        self.timer.stop()
        for proc,tx in self.workers.values():tx.close()
        self.workers.clear()
        if self.client:
            if self.page==2 and self.client.is_connected():
                try:self.client.publish(net.STATUS,'offline',qos=1,retain=True).wait_for_publish(timeout=1)
                except (RuntimeError,ValueError):pass
            self.client.disconnect();self.client.loop_stop();self.client=None
        if self.service:self.service.close();self.service=None
        self.clients.clear()
        while not net.events.empty():net.events.get()
    def closeEvent(self,event):
        self.shutdown();event.accept()
    def back(self):
        if self.isFullScreen() and self.sender() and self.sender().inherits('QShortcut'):self.full();return
        if self.child:self.close();return
        if self.page:
            if self.lan_backup:
                self.host,self.port=self.lan_backup;self.lan_backup=None
            self.shutdown();self.setWindowTitle('晴川  /  历史分析')
            self.page=0;self.on=False;self.note='';self.build()
        elif self.isFullScreen():self.showNormal()

def launch(config=None):
    app=QApplication(sys.argv)
    w=App(config)
    if os.environ.get('QC_UI_SELFTEST'):
        w.setAttribute(Qt.WA_DontShowOnScreen)
        from smoke import supervise
        supervise(w,config)
    if '--forecast' in sys.argv and not config:
        w.local_view();w.change(tab=2)
    w.showMaximized()
    sys.exit(app.exec())

if __name__=='__main__':
    mp.freeze_support()
    launch()

