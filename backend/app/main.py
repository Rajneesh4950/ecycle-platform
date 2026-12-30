import os, sqlite3, uuid, json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
import jwt
from passlib.context import CryptContext
from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field

BASE=Path(__file__).resolve().parents[1]; DB=Path(os.getenv('DATABASE_PATH',str(BASE/'ecycle.db')))
UPLOADS=BASE/'uploads'; UPLOADS.mkdir(exist_ok=True)
SECRET=os.getenv('JWT_SECRET','local-development-only-change-this-secret')
pwd=CryptContext(schemes=['bcrypt'],deprecated='auto'); bearer=HTTPBearer(); app=FastAPI(title='ReCircle E-waste API',version='0.1.0')
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('CORS_ORIGINS','http://localhost:5173').split(','),allow_credentials=True,allow_methods=['*'],allow_headers=['*'])
connections={}
def db():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def now(): return datetime.now(timezone.utc).isoformat()
def init():
 c=db(); c.executescript('''CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE,name TEXT,password_hash TEXT,role TEXT DEFAULT 'user',created_at TEXT); CREATE TABLE IF NOT EXISTS categories(id TEXT PRIMARY KEY,name TEXT UNIQUE,notes TEXT DEFAULT ''); CREATE TABLE IF NOT EXISTS recyclers(id TEXT PRIMARY KEY,name TEXT,verified INTEGER DEFAULT 0,demo INTEGER DEFAULT 1,categories TEXT,areas TEXT); CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY,owner TEXT,status TEXT,mode TEXT,address TEXT,preferred TEXT,recycler_id TEXT,created_at TEXT); CREATE TABLE IF NOT EXISTS items(id TEXT PRIMARY KEY,request_id TEXT,category TEXT,description TEXT,condition TEXT,quantity INTEGER,image_key TEXT); CREATE TABLE IF NOT EXISTS agent_logs(id TEXT PRIMARY KEY,request_id TEXT,agent TEXT,action TEXT,result TEXT,created_at TEXT); CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,request_id TEXT,status TEXT,detail TEXT,simulated INTEGER,created_at TEXT); CREATE TABLE IF NOT EXISTS audit(id TEXT PRIMARY KEY,actor TEXT,action TEXT,resource TEXT,created_at TEXT);''')
 for x in ['Laptops & desktops','Smartphones & tablets','Monitors & televisions','Printers & scanners','Batteries & power banks','Chargers, adapters & cables','Keyboards, mice & accessories','Circuit boards & components','Routers & networking','Speakers, headphones & cameras','UPS & selected appliances','Other eligible equipment']: c.execute('INSERT OR IGNORE INTO categories VALUES(?,?,?)',(str(uuid.uuid4()),x,''))
 if c.execute('SELECT count(*) FROM recyclers').fetchone()[0]==0:
  for name,cats,areas in [('DEMO Circular Works','Laptops & desktops,Smartphones & tablets,Monitors & televisions,Printers & scanners,Circuit boards & components','Central,North'),('DEMO Battery Loop','Batteries & power banks,Chargers, adapters & cables,UPS & selected appliances','Central,South')]: c.execute('INSERT INTO recyclers VALUES(?,?,0,1,?,?)',(str(uuid.uuid4()),name,cats,areas))
 c.commit(); c.close()
init()
def audit(actor,action,resource):
 c=db(); c.execute('INSERT INTO audit VALUES(?,?,?,?,?)',(str(uuid.uuid4()),actor,action,resource,now())); c.commit(); c.close()
def current(creds:HTTPAuthorizationCredentials=Depends(bearer)):
 try: return jwt.decode(creds.credentials,SECRET,algorithms=['HS256'])
 except Exception: raise HTTPException(401,'Invalid or expired token')
def token(uid,email,role): return {'access_token':jwt.encode({'sub':uid,'email':email,'role':role,'exp':datetime.now(timezone.utc)+timedelta(hours=12)},SECRET,algorithm='HS256'),'user':{'id':uid,'email':email,'role':role}}
class Auth(BaseModel): email:EmailStr; password:str=Field(min_length=8); name:Optional[str]=None
class Item(BaseModel): category:str; description:str=''; condition:str; quantity:int=Field(ge=1,le=500); image_key:Optional[str]=None
class Submit(BaseModel): items:list[Item]=Field(min_length=1,max_length=50); address:str=Field(min_length=4,max_length=300); preferred_time:str='Flexible'
@app.post('/api/auth/register')
def register(body:Auth):
 c=db(); uid=str(uuid.uuid4())
 try: c.execute('INSERT INTO users VALUES(?,?,?,?,?,?)',(uid,body.email.lower(),body.name or body.email.split('@')[0],pwd.hash(body.password),'user',now())); c.commit()
 except sqlite3.IntegrityError: c.close(); raise HTTPException(409,'Email already registered')
 c.close(); audit(uid,'register','user'); return token(uid,body.email.lower(),'user')
@app.post('/api/auth/login')
def login(body:Auth):
 c=db(); u=c.execute('SELECT * FROM users WHERE email=?',(body.email.lower(),)).fetchone(); c.close()
 if not u or not pwd.verify(body.password,u['password_hash']): raise HTTPException(401,'Email or password is incorrect')
 return token(u['id'],u['email'],u['role'])
@app.get('/api/categories')
def categories():
 c=db(); rows=[dict(r) for r in c.execute('SELECT id,name,notes FROM categories ORDER BY name')]; c.close(); return rows
@app.post('/api/upload')
async def upload(file:UploadFile=File(...),u=Depends(current)):
 if file.content_type not in ('image/jpeg','image/png','image/webp'): raise HTTPException(415,'Upload JPEG, PNG, or WebP images only')
 data=await file.read(5*1024*1024+1)
 if len(data)>5*1024*1024: raise HTTPException(413,'Maximum image size is 5 MB')
 ext={'image/jpeg':'.jpg','image/png':'.png','image/webp':'.webp'}[file.content_type]; key=f'{uuid.uuid4()}{ext}'; (UPLOADS/key).write_bytes(data); audit(u['sub'],'upload_image',key); return {'image_key':key}
def agent(c,rid,name,action,result): c.execute('INSERT INTO agent_logs VALUES(?,?,?,?,?,?)',(str(uuid.uuid4()),rid,name,action,json.dumps(result),now()))
@app.post('/api/requests')
def submit(body:Submit,u=Depends(current)):
 c=db(); categories={r['name'] for r in c.execute('SELECT name FROM categories')}
 if any(i.category not in categories for i in body.items): c.close(); raise HTTPException(422,'Unknown product category')
 rid=str(uuid.uuid4()); ts=now(); c.execute('INSERT INTO requests VALUES(?,?,?,?,?,?,?,?)',(rid,u['sub'],'Assessment','SIMULATED',body.address,body.preferred_time,None,ts)); hazards=[]
 for item in body.items:
  c.execute('INSERT INTO items VALUES(?,?,?,?,?,?,?,?)',(str(uuid.uuid4()),rid,item.category,item.description,item.condition,item.quantity,item.image_key))
  if 'Batter' in item.category or 'UPS' in item.category: hazards.append('Battery handling required for '+item.category)
 agent(c,rid,'Supervisor','workflow_started',{'mode':'SIMULATED'}); agent(c,rid,'Classification','items_registered',{'count':len(body.items),'categories':[i.category for i in body.items]}); agent(c,rid,'Assessment','condition_and_hazard_assessment',{'condition':[i.condition for i in body.items],'hazards':hazards}); agent(c,rid,'Decision','route_recommendation',{'route':'Reuse assessment then material recovery','human_review_required':True})
 candidates=[]
 for rr in c.execute('SELECT * FROM recyclers'):
  overlap=set(rr['categories'].split(',')).intersection(i.category for i in body.items)
  if overlap: candidates.append((rr,len(overlap)))
 chosen=max(candidates,key=lambda x:x[1])[0] if candidates else None
 agent(c,rid,'RecyclerMatching','compatible_recycler_search',{'candidate_count':len(candidates),'assigned_demo_recycler':chosen['name'] if chosen else None,'real_partner_contacted':False})
 if chosen: c.execute('UPDATE requests SET recycler_id=? WHERE id=?',(chosen['id'],rid))
 c.execute('INSERT INTO events VALUES(?,?,?,?,?,?)',(str(uuid.uuid4()),rid,'Submitted','Request created; physical collection has not occurred.',1,ts)); c.commit(); c.close(); audit(u['sub'],'create_request',rid); return request_detail(rid,u)
@app.get('/api/requests')
def requests(u=Depends(current)):
 c=db(); sql='SELECT id FROM requests WHERE owner=?' if u['role']=='user' else 'SELECT id FROM requests'; args=(u['sub'],) if u['role']=='user' else (); ids=[r['id'] for r in c.execute(sql,args)]; c.close(); return [request_detail(r,u) for r in ids]
def request_detail(rid,u):
 c=db(); r=c.execute('SELECT r.*,x.name recycler_name FROM requests r LEFT JOIN recyclers x ON x.id=r.recycler_id WHERE r.id=?',(rid,)).fetchone()
 if not r or (u['role']=='user' and r['owner']!=u['sub']): c.close(); raise HTTPException(404,'Request not found')
 out=dict(r); out['items']=[dict(x) for x in c.execute('SELECT category,description,condition,quantity FROM items WHERE request_id=?',(rid,))]; out['events']=[dict(x) for x in c.execute('SELECT status,detail,simulated,created_at FROM events WHERE request_id=? ORDER BY created_at',(rid,))]; out['agent_logs']=[dict(x) for x in c.execute('SELECT agent,action,result,created_at FROM agent_logs WHERE request_id=?',(rid,))]; c.close(); return out
STEPS=[('Pickup scheduled','Simulated pickup slot assigned.'),('Collected','SIMULATED collection confirmation.'),('At facility','SIMULATED facility arrival.'),('Inspection','SIMULATED inspection and condition review.'),('Segregation','SIMULATED material segregation.'),('Material recovery','SIMULATED recovery stage recorded.'),('Verification','SIMULATED evidence review pending; no physical recycling claim.')]
@app.post('/api/requests/{rid}/simulate/advance')
async def advance(rid:str,u=Depends(current)):
 c=db(); r=c.execute('SELECT * FROM requests WHERE id=?',(rid,)).fetchone()
 if not r or (u['role']=='user' and r['owner']!=u['sub']): c.close(); raise HTTPException(404,'Request not found')
 count=c.execute('SELECT count(*) FROM events WHERE request_id=?',(rid,)).fetchone()[0]; index=count-1
 if index>=len(STEPS): c.close(); raise HTTPException(409,'Simulation is already complete')
 status,detail=STEPS[index]; c.execute('INSERT INTO events VALUES(?,?,?,?,?,?)',(str(uuid.uuid4()),rid,status,detail,1,now())); c.execute('UPDATE requests SET status=? WHERE id=?',(status,rid)); agent(c,rid,'Tracking','simulated_status_update',{'status':status}); c.commit(); c.close(); audit(u['sub'],'advance_simulation',rid)
 event={'request_id':rid,'status':status,'detail':detail,'simulated':True}
 for ws in connections.get(rid,[])[:]:
  try: await ws.send_json(event)
  except Exception: connections[rid].remove(ws)
 return request_detail(rid,u)
@app.websocket('/api/ws/requests/{rid}')
async def ws(websocket:WebSocket,rid:str,access_token:str=''):
 try:
  actor=jwt.decode(access_token,SECRET,algorithms=['HS256']); c=db(); owner=c.execute('SELECT owner FROM requests WHERE id=?',(rid,)).fetchone(); c.close()
  if not owner or (actor.get('role')=='user' and owner['owner']!=actor.get('sub')): raise ValueError('not allowed')
 except Exception:
  await websocket.close(code=1008); return
 await websocket.accept(); connections.setdefault(rid,[]).append(websocket)
 try:
  while True: await websocket.receive_text()
 except WebSocketDisconnect:
  connections[rid].remove(websocket)
@app.get('/api/analytics')
def analytics(u=Depends(current)):
 c=db(); filt=' WHERE owner=?' if u['role']=='user' else ''; args=(u['sub'],) if filt else (); total=c.execute('SELECT count(*) FROM requests'+filt,args).fetchone()[0]; items=c.execute('SELECT COALESCE(sum(i.quantity),0) FROM items i JOIN requests r ON r.id=i.request_id'+(' WHERE r.owner=?' if filt else ''),args).fetchone()[0]; statuses=[dict(x) for x in c.execute('SELECT status,count(*) count FROM requests'+filt+' GROUP BY status',args)]; weekly=[]
 for offset in range(6,-1,-1):
  day=(datetime.now(timezone.utc).date()-timedelta(days=offset)); start=day.isoformat(); end=(day+timedelta(days=1)).isoformat(); suffix=' AND' if filt else ' WHERE'; q='SELECT COALESCE(sum(i.quantity),0) FROM items i JOIN requests r ON r.id=i.request_id'+filt+suffix+' substr(r.created_at,1,10)>=? AND substr(r.created_at,1,10)<?'; values=(*args,start,end); weekly.append({'name':day.strftime('%a'),'items':c.execute(q,values).fetchone()[0]})
 c.close(); return {'requests':total,'items':items,'status_counts':statuses,'weekly':weekly,'mode':'SIMULATION'}
