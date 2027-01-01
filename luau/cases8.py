replica8=observing.replace("local pending={}","""local pending,keys,removed={}, {},{}
local function remove_object(id)
 assert(obj[id].kind=="ped" and obj[id].driving and obj[id].riders==0 and not obj[id].world)
 table.insert(removed,id)
 return true
end""").replace("local function remove_object(id)","local obj={} local function remove_object(id)").replace("local obj,density,edits,reads,sends,client,peer={},","local density,edits,reads,sends,client,peer=").replace(' if k=="lrp:sync:view"', ' if k=="lrp:sync:outside" then keys[id]=p return true end if k=="lrp:sync:view"')+'''
local ack=cb["lrp:sync:outsideSeen"]
local seen=cb["lrp:sync:seen"]
local function trigger(id,kind,mode)
 local car=create(id,61,kind)
 T+=3.1
 local source=kind=="car" and "ambient_shared" or "npc_copy"
 local function post()
   cb["sixm:stats"](2,"ev=traffic_stall src="..source.." car="..id.." gap_m=35.1")
 end
 post()
 T+=0.25 car.pos={x=75,y=1,z=1} timers[250]()
 local first=pending[2] assert(first)
 seen(2,first,2,0,490,10,10,0)
 T+=0.65
 if mode~="single" then post() end
 T+=0.55
 if mode=="handoff" then hooks.car_owner_changed(id,2,1)
 elseif mode=="busy" then car.riders=1
 elseif mode=="caught" then cb["sixm:stats"](2,"ev=traffic_burst_end car="..id.." pulses=2 gap_after_m=0.1") end
 car.pos={x=87,y=1,z=1}
 timers[250]()
 if mode=="handoff" or mode=="busy" or mode=="caught" then assert(first==pending[2]) return car end
 assert(first~=pending[2])
 seen(2,pending[2],2,0,mode=="near" and 350 or mode=="fixed" and 870 or 491,10,10,0)
 return car
end
'''
verify("unseen disposable driver only, same ID, two current and independent votes, one retirement",replica8+'''
local car=trigger(51,"driver")
assert(keys[1] and keys[1]==keys[2])
ack(2,keys[2],true) ack(2,keys[2],true) ack(1,keys[1]+1,true)
assert(#removed==0)
T+=0.09 ack(1,keys[1],true)
ack(1,keys[1],true) ack(2,keys[2],true)
assert(#removed==1 and removed[1]==51)
keys={}
trigger(52,"driver")
assert(not next(keys) and #removed==1)
''')
for mode in ('handoff','busy','caught','fixed','near','single','vehicle'):
 verify('abandon recovery '+mode,replica8+'''
 trigger(51,"'''+('car' if mode=='vehicle' else 'driver')+'''","'''+mode+'''")
 assert(not next(keys) and #removed==0)
 ''')
for name,op in {
 'passenger':'car.occupants={{player=2,seat=0}}','fuel':'car.fuel=0.1','world':'car.world=true',
 'user':'car.ambient=false','distance':'people[1].pos.x=55','new sightline':'people[3]={pos={x=122,y=1,z=2},zone=0,id=3}',
 'gone':'hooks.object_removed(51)','different object':'car.model="ffffffffffffffff"',
 'late':'T+=0.3','driver':'car.driving=false','stale':'car.quiet=1.5','zone':'people[1].zone=2',
 'off':'commands.synctraffic(0,{"off"})','owner':'car.owner=2','changed density':'density=0.45',
 'retaken':'hooks.car_owner_changed(51,2,1)','lost client':'hooks.player_left({id=1})',
 'accounted':'cb["sixm:stats"](2,"ev=vehicle_recover src=npc_copy car=51 why=persistent err_m=45.0")',
 'nonboolean':'ack(1,keys[1],1)'}.items():
 verify('final recheck '+name,replica8+'''
 local car=trigger(51,"driver")
 assert(keys[1] and keys[1]==keys[2])
 ack(2,keys[2],true)
 '''+op+'''
 ack(1,keys[1],true)
 assert(#removed==0)
 ''')
verify("independent per-car confirmation reduces new traffic once and restores",replica8+'''
 trigger(51,"car")
 assert(edits==0)
 trigger(52,"car")
 assert(#removed==0 and edits==1 and density==0.24 and count("reason=confirmed_copies")==1)
 for i=1,7 do T+=20 timers[20000]() end
 assert(edits==2 and density==0.30)
''')
verify("time-bounded unarmed actions, reversed receipt, overlap, disconnect, life and seat reset",server+'''
local key=cb["lrp:sync:unarmed"]
local function hit()
 assert(hooks.impact(1,{kind="melee",weapon=0x5595784f,damage=170,target={player=2}})==nil)
end
key(1,1)
cb["lrp:sync:ready"](1,170,439,31)
T=1 key(1,1) key(1,1) T+=0.1 hit()
T=2 hit() T+=0.12 key(1,0)
T=3 key(1,-1) T+=1 timers[1000]()
key(1,1) hooks.player_died(people[1]) T=5 hit() hooks.player_car(people[1])
T=6 key(1,1) hooks.player_left(people[1])
T=7 key(1,1)
commands.sync(0,{"status"})
assert(count("attempt=5 native=3 unknown=1 paired=2 noImpact=1 large=3")==1)
assert(people[2].health==150)
''')
verify("delayed aim falls into late, missing, turned and stale without pose writes",server+'''
local key
net.emit=function(id,k,t,src) if k=="lrp:sync:aimCheck" then key=t end end
for id=1,2 do cb["lrp:sync:ready"](id,170,439,31) end
local function aim(a,b,turn,wait)
 T+=3 cb["lrp:sync:steady"](1)
 cb["lrp:sync:aimSeen"](2,key,a)
 T+=wait or 0.18
 cb["lrp:sync:aimAgain"](2,key,b,turn)
 cb["lrp:sync:aimAgain"](2,key,b,turn)
end
aim(0,0,0) aim(0,1,0) aim(1,1,130) aim(1,0,0) aim(1,1,160,1)
commands.sync(0,{"status"})
assert(count("aimLate=1 aimStillMissing=1 aimEnded=1 aimTurn=1")==1)
''')
local8=client216.replace("local results={}","""local results,delay,combat={}, {}, false
local function set_timeout(ms,f) delay[ms]=f end
local actor=1
local function me() return people[actor] end
local busy,pressed,vehicle=false,false,nil
local input={action_pressed=function(k) return pressed and k=="punch" end,overlay_busy=function() return busy end}
local weapon={current=function()return "5595784f" end}
""")
verify("client scoped driver acknowledgements, both views, FOV, stopped, occupancy and driver ID",local8+'''
local v={id=51,owner=1,driver_model="1234567890abcdef",stopped=false,owned=true,speed=11,x=87,y=1,z=1}
traffic.nearby=function() return {v} end
camera.state=function()return {gameplay=true,cinematic=false,aiming=false} end
local visible=0
camera.visible=function(x) return x==visible end
ped.aiming=function()return false end
ped.shooting=function()return false end
ped.vehicle=function()return vehicle end
local function ask()
 T+=1.1 cb["lrp:sync:outside"](3,51,1,"1234567890abcdef",87,1,1,49,1,1)
end
ask() assert(#results==1 and results[1][1]=="lrp:sync:outsideSeen")
visible=49 ask() visible=87 ask()
visible=0 v.stopped=true ask() v.stopped=false
actor=2 ask() v.owned=false ask()
v.x=49 v.speed=0 vehicle=false ask() vehicle=nil
busy=true ask() busy=false v.driver_model="other" ask()
assert(#results==1)
v.driver_model="1234567890abcdef" ask()
assert(#results==2)
''')
verify("local attack correlation reads native state, expiry, overlay and vehicle",local8+'''
ped.vehicle=function()return vehicle end
ex.readPose=function() return {melee=combat} end
pressed=true busy=true hooks.tick() assert(not delay[110])
busy=false vehicle=42 hooks.tick() assert(not delay[110])
vehicle=nil hooks.tick() combat=true T+=0.11 delay[110]()
assert(results[1][1]=="lrp:sync:unarmed" and results[1][2]==1)
T+=0.5 hooks.tick() T+=0.5 delay[110]() assert(#results==1)
''')
verify("local aim wrap round 360, late and interrupted observations",local8+'''
local check=cb["lrp:sync:aimCheck"]
local b=people[2]
b.aim={x=10.12,y=10,z=1} check(1,2)
b.aim={x=9.88,y=10,z=1} T+=0.17 delay[170]()
assert(results[2][1]=="lrp:sync:aimAgain" and results[2][4]<=2)
b.aim=nil check(2,2) b.aim={x=10,y=10,z=1} T+=0.17 delay[170]()
assert(results[3][3]==0 and results[4][3]==1)
check(3,2) T+=0.17 b.pos={x=50,y=0,z=1} delay[170]() assert(#results==5)
''')
verify("XEL clip cannot replace released aim, punch or health reaction, surrender preserved",shared+'''
local clicks,active,stop,hp=0,0,0,200
local XEL={isLoaded=function()return true end}
local input={overlay_busy=function()return false end,action_pressed=function(a)return clicks==a end,has_key=function()return false end}
local ped={health=function()return hp end,aiming=function()return false end}
local anim={play=function()active+=1 end,playing=function()return true end,
 stop=function(t,d)assert(t==1 and d=="clip") stop+=1 return true end}
net.emit=function()end
do
'''+luau("xel_emotes/client")+'''
end
local function play(k) cb["xel_emotes:play"]("clip","once",500,k) end
clicks="aim" hooks.tick() clicks=0 T+=0.2 play(1) assert(active==0)
T+=0.6 play(2) assert(active==1)
T+=0.1 hp=186 hooks.tick() assert(stop==1)
T+=0.3 play(3) assert(active==1)
T+=1 clicks="punch" hooks.tick() clicks=0 T+=0.25 play(4) assert(active==1)
cb["xel_emotes:play"]("gameplay@interaction_ped@surrender@idle","idle",false,5)
clicks="punch" hooks.tick() assert(active==2 and stop==1)
''')
