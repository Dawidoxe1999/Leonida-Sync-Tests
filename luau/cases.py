v5=shared+'''
local obj,density,edits,reads,sends,client,peer={},0.30,0,0,0,nil,nil
local world={get=function() return {traffic=density} end,
 set_traffic=function(n) density=n edits+=1 return true end}
net.emit=function(id,k,p)
 assert(k=="lrp:sync:footHold")
 sends+=1 client=id peer=p
end
local function object(id) reads+=1 return obj[id] end
do
'''+luau("lrp_sync_diag/traffic")+'''
end
T=6
local function make(id,d,kind)
 local o={id=id,model="1234567890abcdef",pos={x=10+d,y=1,z=1},owner=1,first_owner=1,world=false,zone=0,
  quiet=0.1,kind=kind=="car" and "vehicle" or "ped",driving=kind=="driver",ambient=true,
  parked=kind=="car",riders=0,occupants={}}
 obj[id]=o
 return o
end
local function create(id,d,kind)
 local o=make(id,d,kind)
 hooks.object_created(o)
 return o
end
local function interval(t) T+=t timers[400]() end
local function summary() commands.synctraffic(0,{}) end
local function stall(k,why)
 cb["sixm:stats"](2,(why and "ev=vehicle_recover" or "ev=traffic_stall").." src=npc_copy car="..k..
 (why and " why="..why.." err_m=39.3" or " gap_m=8.5 owner_mps=12.3"))
end
local function travel(k,why,dx)
 local o=make(k,20,"driver")
 stall(k,why)
 T+=0.25 o.pos={x=30+(dx or 3),y=1,z=1} timers[250]()
 T+=1.75 timers[250]()
end
'''
verify('pedestrian arrivals: dedup, floor, owner scope, rate limit, driver classification, off',v5+'''
T=2 create(77,1) T=6 interval(0.5) assert(reads==0)
create(1,7) interval(0.45) assert(sends==0)
create(1,3) interval(0.45) assert(sends==0)
create(2,8) interval(0.45) assert(sends==1 and client==1 and peer==2)
cb["lrp:sync:footHeld"](2) cb["lrp:sync:footHeld"](1) cb["lrp:sync:footHeld"](1)
create(3,3) interval(0.45) assert(sends==1)
summary() assert(count("foot10=3 foot4=1 cars18=0 drivers=0 held=1/1")==1)
T+=10
local car=create(4,1) car.driving=true interval(0.45)
create(5,1,"car") interval(0.45)
summary() assert(count("cars18=2 drivers=1")==1 and sends==1 and edits==0)
create(6,2) interval(0.45) assert(sends==2)
T+=11 commands.synctraffic(0,{"off"}) create(7,1) interval(0.45) assert(sends==2)
commands.synctraffic(0,{"on"}) create(8,3) interval(0.4) assert(sends==3)
''')
verify('exclusions: scripts, occupied and purchased, different levels, stale and late events',v5+'''
for i,key in {"ambient","first_owner","world","riders","fuel","occupants","unparked","zone","model"} do
 local v=make(i,1)
 v[key]=({false,2,true,1,0,{{player=1}},true,5,"bad"})[i]
 hooks.object_created(v)
end
local a=make(10,1) a.pos.z=9 hooks.object_created(a)
create(11,25) interval(0.5) assert(reads==0)
local b=create(12,1) b.owner=2
local c=create(13,1) c.quiet=nil
local d=create(14,1) d.riders=1
local e=create(15,1) e.model="aaaaaaaaaaaaaaaa"
create(16,1) hooks.object_removed(16)
interval(0.5) interval(2) assert(sends==0)
create(17,1) people[1].zone=1 interval(0.5) people[1].zone=0
create(18,1) hooks.player_left({id=1}) interval(0.5)
create(19,1) people[2].pos.x=120 interval(0.5) people[2].pos.x=10
local j=create(20,1) j.pos={x=23,y=1,z=1} interval(0.5)
summary() assert(count("footJumps=1/1")==1 and sends==0 and edits==0)
''')
verify('native pause: only one true request per peer cooldown, respects unsupported API and level',shared+'''
local held,acks=0,0
local function me() return people[1] end
local peds={hold_area=function(on) assert(on==true) held+=1 return true end}
net.emit=function(k) assert(k=="lrp:sync:footHeld") acks+=1 end
do
'''+luau('lrp_sync_diag/client')+'''
end
local f=cb["lrp:sync:footHold"]
f(nil) f(1) f(5) f("2")
people[2].pos.z=8 f(2) people[2].pos.z=1
people[2].pos.x=100 f(2) people[2].pos.x=10 assert(held==0)
f(2) T+=2 f(2) assert(held==1 and acks==1)
T+=9 f(2) assert(held==2 and acks==2)
T+=9 peds.hold_area=nil f(2) peds=nil f(2) assert(held==2 and acks==2)
''')
verify('one receiver: multiple independent motions and a persistent correction, bounded restoration',v5+'''
travel(1) travel(2) travel(3) assert(edits==0)
stall(1,"persistent") assert(edits==1 and density==0.24 and count("reason=persistent_motion")==1)
for i=1,6 do T+=20 timers[20000]() end
assert(density==0.30 and edits==2)
''')
verify('a close cluster alone or a single report cannot reduce density, verified nearby motion can',v5+'''
create(1,9,"car") create(2,7,"driver") create(3,12,"driver") interval(0.5)
assert(edits==0)
travel(7,nil,0) assert(edits==0)
travel(8) assert(edits==1 and count("reason=near_traffic")==1)
hooks.resource_stopping() assert(edits==2 and density==0.3)
''')
verify('no relief on stale/caught-up/inconsistent movement, busy cars, player exit or external override',v5+'''
for i=1,8 do travel(i,"persistent",i%2==0 and 0 or 120) end
assert(edits==0)
T+=80 timers[20000]()
travel(31) travel(32) travel(33)
for i=31,33 do cb["sixm:stats"](2,"ev=traffic_burst_end car="..i.." pulses=2 gap_after_m=1.2") end
stall(33,"persistent") assert(edits==0)
hooks.player_left({id=1})
travel(36) travel(37) travel(38,"flight") assert(edits==0)
density=0.36 travel(40,"persistent") timers[20000]() hooks.resource_stopping() assert(edits==0 and density==0.36)
''')
verify('32 player crowd, capped object lookups and no extra work on idle timers',v5+'''
for i=3,32 do people[i]={id=i,zone=0,pos={x=i,y=1,z=1}} end
for i=1,300 do create(i,3,"car") end
interval(0.4) assert(reads==8)
interval(0.4) interval(0.4) assert(reads==24)
summary() assert(count("dropped=276")==1)
for i=1,40 do interval(0.4) end assert(reads==24 and edits==0 and sends==0)
''')
verify('carry after distant stall starts fresh motion check only',v5+'''
local o=make(11,190,"driver") stall(11)
o.pos.x=86
cb["sixm:stats"](2,"ev=vehicle_carry src=npc_copy car=11 err_m=5.0 away_m=76 held=1")
T+=0.25 o.pos={x=90,y=1,z=1} timers[250]() summary()
assert(count("moving=1")==1 and edits==0)
''')
