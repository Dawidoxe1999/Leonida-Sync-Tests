"""Offline: connect the shipped clients, server and actual collector with synthetic game APIs."""
from pathlib import Path
import tempfile,sys,subprocess,re
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent/'monitor'))
from probe import new_bucket,add,finish
from harness import tool
if not __debug__:
 raise SystemExit("Use Python without -O")
base=(root/"shared.luau").read_text(encoding="utf-8")
base=base.replace("timers[ms]=f return ms","local prev=timers[ms] timers[ms]=function() if prev then prev() end f() end return ms")
read=lambda f:(root/"work"/f).read_text(encoding="utf-8")
script=base+'''
local obj,clients={},{}
local function object(id) return obj[id] end
local function objects() return {} end
local world={get=function() return {traffic=0.3} end}
net.emit=function(target,ev,...)
 local fn=clients[target].cb[ev]
 if fn then fn(...) end
 return true
end
do
'''+read("lrp_sync_diag/server.luau")+'''
end
do
'''+read("lrp_sync_diag/traffic.luau")+'''
end
for n=1,32 do
 if n>2 then people[n]={id=n,pos={x=n*500,y=1,z=1},health=150,zone=0} end
 local c={cb={},events={},tick={}} clients[n]=c
 local net={on=function(k,f)c.cb[k]=f end,emit=function(k,...) cb[k](n,...) end}
 local function on(k,f)c.events[k]=f end
 local function set_interval(k,f)c.tick[k]=f end
 local function me() return people[n] end
 local camera={state=function() return {aiming=true} end,visible=function(...) return true end}
 local ped={aiming=function()return n==1 end,vehicle=function()return 55 end}
 local car={seats=function()return {[-1]=1,[0]=2} end,health=function()return {parts=0,body=1} end,
  windows=function(id)return if n==1 then {} else {3} end}
 local traffic={nearby=function(radius)return {{id=47,owner=1,owned=false,stopped=false,x=12,y=1,z=1,speed=0}} end}
 local function NetworkGetEntityFromNetworkId(id) return id==46 and 441 or 0 end
 local function GetEntityCoords(h)return {x=11,y=1,z=1}end
 local function GetEntitySpeed(h)return 1 end
 local function DoesEntityExist(h)return h==441 end
 local ex={}
 local function exports(k,fn) ex[k]=fn end
 local function call(r,k,...)return ex[k](...) end
 do
'''+read("lrp_sync_pose/client.lua")+'''
 end
 do
'''+read("lrp_sync_diag/client.luau")+'''
 end
 c.events.resource_started()
end
assert(count("version=170")==32 and count("views=31")==32)
T=7
for i=46,48 do
 local o={id=i,owner=1,first_owner=1,model="1234567890abcdef",pos={x=24,y=1,z=1},
  quiet=0.01,zone=0,world=false,ambient=true,kind=if i==46 then "vehicle" else "ped",
  parked=i==46,driving=i==47,riders=0,occupants={}}
 if i==48 then o.pos.x=17 end
 obj[i]=o hooks.object_created(o)
 T+=0.45 timers[400]() T+=1.1
end
people[1].aim=nil
clients[1].tick[500]() T+=0.5 clients[1].tick[500]()
people[1].car={driver=true,object=55} people[2].car={driver=false,object=55}
for n=1,2 do clients[1].tick[1000]() clients[2].tick[1000]() T+=3.1 end
timers[15000]()
for _,s in records do if s:find("period=15",1,true) then stdout(s) end end
'''
with tempfile.TemporaryDirectory() as tmp:
 path=Path(tmp)/'demo.luau'
 path.write_text(script,encoding='utf-8')
 proc=subprocess.run([tool("luau"),path.name],cwd=tmp,capture_output=True,text=True,timeout=60)
 if proc.returncode:
  print(proc.stderr)
  for n in re.findall(r'luau:(\d+)',proc.stderr):print(script.splitlines()[int(n)-1])
  sys.exit(1)
 b=new_bucket()
 for line in proc.stdout.splitlines():
  print(line)
  add(b,"[lrp_sync_diag] "+line)
 m=finish(b)
 for name,value in dict(asked=3,driver=1,shared=1,near=2,frame=2,footframe=1,same=2,peak_m=13.0,aim=1,missing=1,pairs=2,glass=2,bits=1).items():
  assert m.get('sync_'+name)==value,(name,value,m.get('sync_'+name))
 print('PASS 32 simulated clients -> 2 server scripts -> local monitor. No live events.')
b=new_bucket()
for line in (root/'data/observed.txt').read_text().splitlines():
 if not line:continue
 stamp,p,msg=line.split(' ',2)
 add(b,'[stats] STATS from='+p+' '+msg)
m=finish(b)
print('Archive totals',[(k,v) for k,v in m.items() if k.startswith('sync_')])
assert (m['sync_stall_npc_copy'],m['sync_stall_ambient_shared'],m['sync_recovery_m'],m['sync_persistent'])==(83,134,173.8,12)
print('PASS independent archived event counters')
