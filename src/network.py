import asyncio, threading, queue, secrets, json
from amqtt.broker import Broker
from amqtt.plugins.base import BaseAuthPlugin
from amqtt.mqtt.publish import PublishPacket
import paho.mqtt.client as mqtt

topics=['weather/'+k for k in ('temperature','humidity','pressure')]
INFO='station/01/info'
STATUS='station/01/status'
channels=topics+[INFO,STATUS]
events=queue.Queue()
keys={r:secrets.token_hex(6) for r in 'BCD'}

class Gate(BaseAuthPlugin):
    async def authenticate(self,*,session):
        r=session.username
        return (r in keys and session.client_id=='QingChuan-'+r
                and secrets.compare_digest((session.password or '').encode(),keys[r].encode()))
    async def on_broker_client_connected(self,client_id,client_session):
        events.put(('join',client_session.username,client_session.remote_address))
    async def on_broker_client_disconnected(self,client_id,client_session):
        events.put(('left',client_session.username))
    async def on_mqtt_packet_sent(self,*,packet,session=None):
        if isinstance(packet,PublishPacket): events.put(('out',))
    async def on_mqtt_packet_received(self,*,packet,session=None):
        if isinstance(packet,PublishPacket) and session and session.username=='B': events.put(('in',))

class Service:
    def __init__(self,host,port):
        self.host=host; self.port=port
        self.stop=threading.Event()
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()
    def run(self):
        try: asyncio.run(self.serve())
        except Exception as exc: events.put(('fail',str(exc)))
    async def serve(self):
        broker=Broker({'listeners':{'default':{'type':'tcp','bind':f'{self.host}:{self.port}'}},
            'plugins':{'network.Gate':{},
            'amqtt.plugins.topic_checking.TopicAccessControlListPlugin':{'acl':{'C':channels,'D':channels},'publish_acl':{'B':channels}}}})
        await broker.start()
        events.put(('ready',))
        while not self.stop.is_set(): await asyncio.sleep(.1)
        await broker.shutdown()
    def close(self):
        self.stop.set(); self.thread.join(3)

def connect(role,host,port,key,flags):
    c=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='QingChuan-'+role,protocol=mqtt.MQTTv311)
    c.username_pw_set(role,key)
    if role=="B":c.will_set(STATUS,"offline",qos=1,retain=True)
    def connected(c,u,f,rc,props):
        if rc.is_failure: events.put(('denied',)); return
        if role!='B':
            subs=[(topic,1) for i,topic in enumerate(topics) if flags[i]]
            c.subscribe(subs+[(INFO,1),(STATUS,1)])
        events.put(('up',))
    c.on_connect=connected
    c.on_connect_fail=lambda *_:events.put(('down',))
    c.on_disconnect=lambda *_:events.put(('down',))
    c.on_message=lambda c,u,m:events.put(('data',m.topic,m.payload))
    c.reconnect_delay_set(1,6)
    c.connect_async(host,int(port),keepalive=12);c.loop_start()
    return c
