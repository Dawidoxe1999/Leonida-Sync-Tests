observing=v5.replace('local obj,density','local pending={}\nlocal obj,density').replace('assert(k=="lrp:sync:footHold")','if k=="lrp:sync:view" then pending[id]=p return true end\n assert(k=="lrp:sync:footHold")')
verify("216 match by ticket: reject stale, impossible, duplicate, handoff and missing object",observing+'''
local seen=cb["lrp:sync:seen"]
local function near(k)
 T+=1.1 create(k,4,"car") interval(0.45)
 return pending[2]
end
local key=near(100) assert(key)
seen(1,key,2,1,145,10,10,0) seen(2,key+1,2,1,145,10,10,0)
seen(2,key,2,1,145,10,10,0) seen(2,key,2,1,145,10,10,0)
key=near(101) hooks.car_owner_changed(101,2,1) seen(2,key,2,1,145,10,10,0)
key=near(102) T+=0.7 seen(2,key,2,1,145,10,10,0)
key=near(103) seen(2,key,2,1,0/0,0,10,1)
key=near(104) obj[104].riders=1 seen(2,key,2,1,145,10,10,0)
key=near(105) seen(2,key,2,1,145,10,61,0)
key=near(106) seen(2,key,1,1)
key=near(107) hooks.object_removed(107) seen(2,key,2,1,145,10,10,0)
key=near(108) hooks.player_left({id=1}) seen(2,key,2,1,145,10,10,0)
summary()
assert(count("timeout=1 invalid=2 unavailable=0 unbound=1 shared=2 driver=0 near=1 frame=1")==1)
assert(count("same=1 level=1 far=0")==1 and edits==0)
timers[15000]() timers[15000]() assert(count("period=15 density=30 asked=0")==1)
''')
verify("216 visible divergence requires independent motion, two IDs and persistent correction",observing+'''
local function observe(i,why,z,visible)
 local car=make(i,40,"driver")
 stall(i,why)
 T+=0.25 car.pos={x=54,y=1,z=1} timers[250]()
 assert(pending[2])
 cb["lrp:sync:seen"](2,pending[2],2,visible,130,10,z,1)
 T+=2.1 timers[250]()
end
observe(31,"persistent",10,1) assert(edits==0)
cb["lrp:sync:seen"](2,pending[2],2,1,130,10,10,1) assert(edits==0)
observe(32,nil,10,1)
assert(edits==1 and count("reason=visible_stalls")==1)
summary() assert(count("far=2 stuck=2")==1)
hooks.resource_stopping() assert(density==0.30)
''')
verify("216 no carry-over to other road, handoff or caught-up report",observing+'''
local car=make(5,20,"driver") car.pos.z=8 stall(5,"persistent") T+=0.25 timers[250]()
assert(not pending[2])
for i=10,12 do
 local o=make(i,20,"driver")
 stall(i,"persistent") T+=0.25 o.pos={x=34,y=1,z=1} timers[250]()
 hooks.car_owner_changed(i,2,1)
 cb["lrp:sync:seen"](2,pending[2],2,1,120,10,10,0)
 T+=2.1
end
summary() assert(edits==0 and count("stuck=0")==1)
''')
verify("216 short-lived aim pairs: same floor, cooldown, disconnection, missing and unreadable",server+'''
local key,calls=0,0
net.emit=function(id,k,t,src) assert(id==2 and k=="lrp:sync:aimCheck" and src==1) key=t calls+=1 end
for id=1,2 do cb["lrp:sync:ready"](id,170,1,31) end
local report=cb["lrp:sync:steady"]
local aim=cb["lrp:sync:aimSeen"]
report(1) report(1) assert(key>0 and calls==1)
aim(1,key,1) aim(2,key,0) aim(2,key,0)
T+=3 report(1) aim(2,key,-1)
T+=3 report(1) T+=1 aim(2,key,0)
T+=3 people[2].zone=1 report(1) assert(calls==3)
people[2].zone=0 T+=3 report(1) aim(2,key,1)
T+=3 report(1) hooks.player_left({id=1}) aim(2,key,0)
timers[15000]() assert(count("aim=2 missing=1 unknown=1")==1)
''')
verify("216 window mask mismatch needs two valid seat pairs, stale owner cleared",server+'''
people[1].car={driver=true,object=44} people[2].car={driver=false,object=44}
local function pair(x)
 T+=1
 cb["lrp:sync:parts"](1,44,0,100,0)
 cb["lrp:sync:parts"](2,44,0,100,x)
end
pair(2) pair(2) hooks.car_owner_changed(44,2,1) pair(2) pair(-1)
timers[15000]() assert(count("pairs=4 glass=3 bits=1 doors=0 body=0 settled=0 handoffs=1")==1)
''')
client216=shared+'''
local results={}
net.emit=function(name,...) table.insert(results,{name,...}) end
local ex={}
local function exports(k,fn) ex[k]=fn end
local function call(res,fn,id) assert(res=="lrp_sync_pose") return ex[fn](id) end
local function NetworkGetEntityFromNetworkId(id) return id==10 and 40 or 0 end
local function DoesEntityExist(h) return h==40 end
local function GetEntityCoords(h) return {x=22.3,y=-1.2,z=9.9} end
local function GetEntitySpeed(h) return 7.5 end
local camera={visible=function(x,y,z,r) return x>0 end,state=function() return {aiming=true} end}
local ped={aiming=function() return true end,vehicle=function() return 10 end}
local traffic={nearby=function(radius)
 assert(radius==150)
 return {{id=21,owner=2,owned=false,stopped=false,x=-9,y=3,z=1,speed=0}}
end}
local car={windows=function()return {0,3,7} end,health=function()return {parts=5,body=0.9} end,seats=function()return {[-1]=1,[0]=2} end}
do
'''+Path('work/lrp_sync_pose/client.lua').read_text(encoding="utf-8")+'''
end
do
'''+luau("lrp_sync_diag/client")+'''
end
'''
verify("216 actual client and pose export: read-only vehicle handles, capped API, camera and damage",client216+'''
hooks.resource_started() assert(results[1][4]==31)
local f=cb["lrp:sync:view"]
f(1,10,1,2,10,10,10) assert(table.concat(results[2],",")=="lrp:sync:seen,1,2,1,223,-12,99,75")
T+=1 f(2,11,1,2,10,10,10) assert(results[3][3]==1)
T+=1 f(3,21,2,2,10,10,10) assert(results[4][3]==2 and results[4][4]==0)
T+=1 f(4,21,2,3,10,10,10) assert(results[5][3]==1)
T+=1 f(5,10,0,2,10,10,10) assert(results[6][3]==0 and results[6][4]==1)
T+=1 traffic=nil f(6,10,2,2,10,10,10) assert(results[7][3]==-1)
timers[1000]() assert(results[8][5]==137)
timers[500]() T+=0.5 timers[500]() assert(results[9][1]=="lrp:sync:steady")
cb["lrp:sync:aimCheck"](1,1) assert(results[10][3]==1)
''')
