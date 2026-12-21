from pathlib import Path
import time,os,traceback
from PySide6.QtCore import QTimer
def supervise(w,config):
    folder=Path(os.environ['QC_UI_SELFTEST'])
    role=config[2] if config else 'A'
    mode=os.getenv('QC_MODE','single')
    path=folder/(role+'.txt')
    start=time.monotonic()
    def log(msg):path.write_text(str(msg),encoding='utf8')
    if not config:
        if mode=='forecast':w.local_view();w.change(tab=2)
        elif mode=='lan':
            w.lan=True;w.role=0;w.host=os.environ['QC_HOST'];w.port='18983';w.check(True)
        else:w.check(True)
    t=QTimer(w)
    def check():
        try:
            if time.monotonic()-start>80:
                log(('timeout',w.state,w.events,w.failed));t.stop();w.close();return
            if mode=='forecast':
                if w.failed:raise RuntimeError(w.failed)
                if w.result:
                    log(('OK',w.result['n'],w.result['scores']));t.stop();w.close()
                return
            if role=='A':
                if mode=='lan' and w.on and not w.workers:
                    for r in 'CDB':w.focus_role(r)
                if len(w.clients)!=3 or w.forwarded<60 or not all((folder/(k+'.txt')).exists() for k in 'BCD'):return
                log(('OK',w.clients,w.received,w.forwarded));t.stop();w.close()
            elif role in ('C','D') and (not w.site or not w.site_online):return
            elif role=='B' and w.acks or role=='C' and all(w.readings(i) for i in range(3)) or role=='D' and len(w.history)>=10:
                log(('OK',w.state,w.n,w.seq,len(w.history),w.db_error));t.stop()
            else:return
            w.grab().scaledToWidth(900).save(str(folder/(role+'.png')))
        except Exception:
            log(traceback.format_exc());t.stop();w.close()
    t.timeout.connect(check);t.start(300)
