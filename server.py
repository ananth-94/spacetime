import json, random, secrets, socket, threading, argparse, string, os, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
TURN_SECONDS = 30

def deadline(r):
    seconds = r['timer']
    return time.monotonic()+seconds if seconds else None

lock=threading.RLock()
rooms={}
join_urls=[]
def lan_addresses():
    """Find local IPv4 addresses; UDP connect selects a route without sending data."""
    addresses=[]
    def add(ip):
        if ip and not ip.startswith(('127.', '169.254.', '0.')) and ip not in addresses:
            addresses.append(ip)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(('192.0.2.1', 80))
            add(sock.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass
    return addresses


def xy(i,n): return i%n,i//n

def legal(g,i,p):
    if i in g['open'] or not 0<=i<g['n']**2: return False
    x,y=xy(i,g['n']); a,b=xy(g['players'][p],g['n'])
    return abs(y-b)<=abs(x-a)

def team(r,p): return p%2 if r['mode']=='team' else p

def target(r): return 8 if r['mode']=='team' else {2:6,3:5,4:4}[r['count']]

def start(r):
    n=15 if r['mode']=='team' else {2:11,3:13,4:15}[r['count']]
    cells=list(range(n*n)); random.shuffle(cells)
    players=cells[:r['count']]; gems=cells[r['count']:r['count']+n]
    r['game']=dict(n=n,players=players,gems=gems,edges=list(zip(gems,gems[1:]+gems[:1])),open=set(players),scores=[0]*(2 if r['mode']=='team' else r['count']),turn=0,done=False,winner=None,deadline=deadline(r),arrow=None,serial=0)

def finish(r):
    g=r['game']; g['done']=True
    best=max(g['scores']); leaders=[i for i,v in enumerate(g['scores']) if v==best]
    g['winner']=leaders[0] if len(leaders)==1 else None

def advance(r):
    g=r['game']; n=g['n']
    g['turn']=(g['turn']+1)%r['count']; g['deadline']=deadline(r)
    if not any(legal(g,j,g['turn']) for j in range(n*n)): finish(r)

def tick(r):
    g=r['game']
    if g and not g['done'] and g['deadline'] is not None and time.monotonic()>=g['deadline']:
        g['arrow']=None
        advance(r)

def move(r,i):
    g=r['game']; p=g['turn']; n=g['n']
    if not legal(g,i,p): raise ValueError('Illegal move')
    origin=g['players'][p]; g['players'][p]=i; g['open'].add(i)
    g['serial']+=1; g['arrow']=[origin,i,p,g['serial']]; g['arrow_until']=time.monotonic()+2
    if i in g['gems']: g['scores'][team(r,p)]+=1
    if g['scores'][team(r,p)]>=target(r): finish(r)
    else: advance(r)

def visible_segments(g):
    n=g['n']; result=[]
    for a,b in g['edges']:
        x,y=xy(a,n); u,v=xy(b,n); x+=.5; y+=.5; u+=.5; v+=.5
        dx=u-x; dy=v-y
        for cell in g['open']:
            cx,cy=xy(cell,n); lo,hi=0.,1.
            for origin,delta,low,high in ((x,dx,cx,cx+1),(y,dy,cy,cy+1)):
                if delta==0:
                    if not low<=origin<=high: hi=-1; break
                else:
                    t1,t2=(low-origin)/delta,(high-origin)/delta
                    lo=max(lo,min(t1,t2)); hi=min(hi,max(t1,t2))
            if hi-lo>1e-8: result.append([x+lo*dx,y+lo*dy,x+hi*dx,y+hi*dy])
    return result

def state(r,token):
    tick(r)
    seat=r['seats'].get(token)
    if seat is None: raise ValueError('Invalid session; join again')
    g=r['game']; base=dict(room=r['id'],mode=r['mode'],count=r['count'],seat=seat,host=seat==0,joined=len(r['seats']),names=r['names'],lobby=g is None,chat=r['chat'],timer=r['timer'])
    if seat==0: base['join_urls']=join_urls
    if g is not None:
        opened=set(range(g['n']**2)) if g['done'] else g['open']
        base.update(target=target(r),remaining=None if g['deadline'] is None else (0 if g['done'] else max(0,g['deadline']-time.monotonic())),arrow=g.get('arrow') if g.get('arrow_until',0)>time.monotonic() else None,n=g['n'],players=g['players'],open=list(opened),gems=[i for i in g['gems'] if i in opened],segments=visible_segments(dict(g,open=opened)),scores=g['scores'],turn=g['turn'],done=g['done'],winner=g['winner'],legal=[i for i in range(g['n']**2) if not g['done'] and legal(g,i,g['turn'])])
    return base

def name_of(value):
    if not isinstance(value,str): raise ValueError('Enter a name')
    value=' '.join(value.split())
    if not 1<=len(value)<=24: raise ValueError('Name must be 1–24 characters')
    return value

def new_id():
    while True:
        code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(6))
        if code not in rooms: return code

class Handler(BaseHTTPRequestHandler):
    def reply(self,code,obj):
        data=json.dumps(obj).encode(); self.send_response(code); self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        path=urlparse(self.path)
        if path.path=='/':
            data=Path(__file__).with_name('index.html').read_bytes(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data); return
        if path.path=='/state':
            q=parse_qs(path.query)
            try:
                with lock: self.reply(200,state(rooms[q.get('room',[''])[0]],q.get('token',[''])[0]))
            except (KeyError,ValueError): self.reply(400,{'error':'Room or session expired'})
        else: self.reply(404,{'error':'Not found'})
    def do_POST(self):
        try:
            if self.path!='/action': raise ValueError('Not found')
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<4096: raise ValueError('Invalid request')
            d=json.loads(self.rfile.read(size)); action=d.get('action'); token=d.get('token','')
            with lock:
                if action=='create':
                    name=name_of(d.get('name')); code=new_id(); token=secrets.token_urlsafe(24)
                    r=dict(id=code,mode='individual',count=2,timer=30,seats={token:0},names=[name],game=None,chat=[]); rooms[code]=r
                elif action=='join':
                    code=str(d.get('room','')).strip().upper(); r=rooms.get(code)
                    if not r: raise ValueError('Room not found')
                    name=name_of(d.get('name'))
                    if r['game'] is not None or len(r['seats'])>=r['count']: raise ValueError('Room is full or game already started')
                    if name.casefold() in [x.casefold() for x in r['names']]: raise ValueError('Name already in use')
                    token=secrets.token_urlsafe(24); r['seats'][token]=len(r['names']); r['names'].append(name)
                else:
                    code=d.get('room',''); r=rooms.get(code)
                    if not r or token not in r['seats']: raise ValueError('Join a room first')
                    p=r['seats'][token]; tick(r); g=r['game']
                    if action=='config':
                        v=int(d['count']); mode=d.get('mode')
                        if p!=0 or g is not None or mode not in ('individual','team') or v not in ((2,3,4) if mode=='individual' else (4,6)) or v<len(r['names']): raise ValueError('Invalid configuration')
                        r['count']=v; r['mode']=mode
                    elif action=='timer':
                        v=d.get('seconds')
                        if p!=0 or g is not None or type(v) is not int or v not in (0,45,30,15): raise ValueError('Invalid timer setting')
                        r['timer']=v
                    elif action=='start':
                        if p!=0 or g is not None or len(r['names'])!=r['count']: raise ValueError('Wait for all players to join')
                        start(r)
                    elif action=='move':
                        if g is None or g['done'] or p!=g['turn']: raise ValueError('Not your turn')
                        move(r,int(d['cell']))
                    elif action=='reset':
                        if p!=0: raise ValueError('Host only')
                        r['game']=None
                    elif action=='chat':
                        msg=d.get('message','')
                        if not isinstance(msg,str) or not 1<=len(msg.strip())<=300: raise ValueError('Message must be 1–300 characters')
                        r['chat'].append(dict(name=r['names'][p],message=msg.strip())); r['chat']=r['chat'][-100:]
                    else: raise ValueError('Unknown action')
                self.reply(200,dict(token=token,state=state(r,token)))
        except (ValueError,KeyError,TypeError,IndexError) as e: self.reply(400,{'error':str(e)})
    def log_message(self,*args): pass

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--port',type=int,default=int(os.environ.get('PORT', '8000'))); args=ap.parse_args()
    server=ThreadingHTTPServer(('0.0.0.0',args.port),Handler)
    join_urls=[] if os.environ.get('RENDER') else [f'http://{ip}:{server.server_address[1]}' for ip in lan_addresses()]
    print('Spacetime listening on 0.0.0.0:' + str(server.server_address[1]), flush=True)
    print('Other players: open a link below and enter the room ID:')
    for url in join_urls: print('  '+url)
    if not join_urls: print('No LAN address detected. Check network and restart.')
    print('Keep this window open. Ctrl+C to stop.',flush=True)
    def clock():
        while True:
            time.sleep(.1)
            with lock:
                for r in rooms.values(): tick(r)
    threading.Thread(target=clock,daemon=True).start()
    try: server.serve_forever()
    except KeyboardInterrupt: server.server_close()
