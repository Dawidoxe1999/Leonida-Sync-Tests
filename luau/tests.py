verify("early verified traffic pressure / catch-up / relocation / return to admin density",traffic2+'''
local function post(u,i)
 cb["sixm:stats"](u,"ev=traffic_stall src=npc_copy car="..i.." gap_m=20.0")
end
local function jump(u,i)
 cb["sixm:stats"](u,"ev=gap src=npc_copy id="..i.." secs=0.46 leap_m=19 skipped=1")
end
local function resolved(u,i)
 cb["sixm:stats"](u,"ev=traffic_burst_end car="..i.." pulses=2 gap_after_m=0.7 skipped=2")
end
jump(2,7) T=5 timers[5000]() assert(edits==0)
T=6 burst(1,1) post(1,2) post(1,3)
T=10 jump(2,5) post(2,5) post(2,6) jump(2,6) post(2,7)
mode="busy" timers[5000]() assert(edits==0)
mode="ok" resolved(2,5) timers[5000]() assert(edits==0)
post(2,5) timers[5000]() assert(edits==1 and density==0.24 and count("reason=early_verified")==1)
for i=1,7 do window() end
assert(density==0.30 and edits==2)
''')
verify("split window requires second live reporter and different verified vehicles",traffic2+'''
local function split(other,leave)
 if other then burst(1,3) end
 for i=5,7 do burst(2,i) end
 window()
 if leave then hooks.player_left({id=1}) end
 for i=8,12 do burst(2,i) end
 window()
end
split(false,false) assert(edits==0)
split(true,true) assert(edits==0)
split(true,false) assert(edits==1 and count("reason=verified_split")==1)
density=0.36 window() hooks.resource_stopping() assert(density==0.36)
''')
verify("pairing two seats: invalid sources, mismatches, convergence and changing seats",server+'''
local f=cb["lrp:sync:parts"]
people[1].car={driver=true,object=44} people[2].car={driver=false,object=44}
local function pair(a,b)
 T+=1 f(1,44,a,88) f(2,44,b,100)
end
f(1,50,5,85) f(2,44,65536,0) f(3,44,0,100) T+=1
pair(305,48) pair(305,48)
commands.sync(0,{"status"})
assert(count("pairs=2 windows=1 doors=1 body=1 converged=0")==1)
T+=1 f(1,44,48,100) f(2,44,48,100)
commands.sync(0,{"status"}) assert(count("pairs=3 windows=1 doors=1 body=1 converged=1")==1)
hooks.player_car(people[2]) people[2].car.object=45 pair(1,0) pair(1,0)
commands.sync(0,{"status"}) assert(count("pairs=3 windows=1 doors=1 body=1 converged=1")==2)
''')
verify("parts client no traffic alone, changed-only, heartbeat after 3s",shared+'''
local event,seen,hp,id=0,false,0.89,60
local car={seats=function() return {[-1]=1,[0]=seen and 2 or false} end,
 health=function() return {body=hp,parts=48} end}
local ped={vehicle=function() return id end}
net.emit=function(name,carid,bits,body)
 assert(name=="lrp:sync:parts" and carid==60 and bits==48 and body==math.round(hp*100))
 event+=1
end
do
'''+luau("lrp_sync_diag/client")+'''
end
timers[1000]() assert(event==0)
seen=true T+=1 timers[1000]() T+=1 timers[1000]() assert(event==1)
hp=0.80 T+=1 timers[1000]() assert(event==2)
T+=3 timers[1000]() assert(event==3)
id=false T+=4 timers[1000]() assert(event==3)
''')
verify("melee: early HP/armour loss followed by regeneration",server+'''
people[2].armour=20
hooks.impact(1,{kind="melee",target={player=2},weapon=0x5595784f,damage=11})
people[2].health=141 people[2].armour=18 T+=0.21 timers[200]()
people[2].health=143 T+=0.45 timers[200]()
assert(count("lowestHp=141 lowestArmour=18")==1 and count("hpAfter=143")==1)
''')
verify("aim beyond free aim: exclude shots, shake-out, stale and reloading frames",server+'''
commands.sync(0,{"start","1","2"})
local k
for _,l in records do k=k or l:match("run=([^ ]+)") end
for i=1,8 do
 T+=0.1
 for j=1,2 do
  local a={i,i*100,3,2,0,j==1 and 1 or 0,0,0,i==6 and 16 or 0,0,1,1,-1,1,1,100,50,50,50,0,0,0,i==7 and 1 or 0,1,50,50,50}
  cb["lrp:sync:frame"](j,k,table.concat(a,","))
 end
end
commands.sync(0,{"stop"})
assert(count("nonFreePairs=2 nonFreeMissing=2")==1)
''')
verify("emotes: no late clip over free aim/melee/reload, surrender preserved",shared+'''
local pose,played,stops,ended={},0,0,{}
local function call(res,fn,aim) assert(aim) return pose end
local input={overlay_busy=function() return false end,action_pressed=function() return false end,has_key=function() return false end}
local XEL={isLoaded=function() return true end}
local anim={playing=function() return true end,play=function() played+=1 end,stop=function() stops+=1 return true end}
net.emit=function(k,tok) if k=="xel_emotes:ended" then table.insert(ended,tok) end end
do
'''+luau("xel_emotes/client")+'''
end
local play=cb["xel_emotes:play"]
pose.free=true play("wave","a",false,1)
pose={reload=true} play("wave","b",false,2)
pose={melee=true} play("wave","c",false,3)
assert(played==0 and #ended==3 and ended[3]==3)
play("gameplay@interaction_ped@surrender@idle","idle",false,4)
cb["xel_emotes:stop"](3) hooks.tick() assert(played==1 and stops==0)
cb["xel_emotes:stop"](4) assert(stops==1)
''')
em=luau('xel_emotes/server')
verify("late emote acknowledgement cannot cancel newer one",shared+'''
local platform_player=player
local function remember() end
local function emit() end
local function provide() end
local tok
net.emit=function(src,k,d,c,ms,t) tok=t end
'''+em[em.index('local function hindered'):em.index('local function browse')]+'''
local p={source=1,metadata={}}
local e={name="a",dict="wave",clip="idle"}
play(p,e) local old=tok e.name="b" play(p,e)
cb["xel_emotes:ended"](1,old) assert(doing[1]=="b")
cb["xel_emotes:ended"](1,tok) assert(not doing[1])
p.metadata.cuffed=true p.notify=function() end
local function ignore() end
''')
verify("repair: driver, object, same-model swap, unshared, passenger, delayed glass",shared+'''
local id,driver,delay,done,fixed,glass=7,1,nil,nil,0,{}
local ped={vehicle=function() return id end}
local function me() return people[1] end
local car={health=function() return {parts=16,body=0.8} end,model=function() return "same" end,
seats=function() return {[-1]=driver} end,repair=function() fixed+=1 return true end}
local function set_timeout(ms,fn) assert(ms==1500) delay=fn end
net.emit=function(k,a,b)
 if k=="xel_repair:done" then done=b elseif k=="xel_repair:glass" then table.insert(glass,b) end
end
do
'''+luau("xel_repair/client")+'''
end
local request=cb["xel_repair:do"]
timers[2000]() timers[2000]() assert(#glass==1 and glass[1]==7)
request(1,"repair",7) assert(done=="ok" and fixed==1)
id=8 delay() assert(#glass==1)
timers[2000]() assert(#glass==2 and glass[2]==8)
request(2,"repair",7) assert(done=="noCar" and fixed==1)
driver=2 request(3,"repair",8) assert(done=="noCar" and fixed==1)
driver=1 request(4,"repair",8) delay() assert(done=="ok" and fixed==2 and #glass==3)
id=false request(5,"repair",0) assert(fixed==3 and done=="ok")
''')
rep=luau('xel_repair/server')
verify("repair server: prevent cross-car glass learning and stale inspection",shared+'''
local Config={text={en={}}}
local writes,answer=0,nil
local XEL={int=function(x) return x end,await=function(f) f(function(v) answer=v end) return answer end}
local store={get=function() return nil end,set=function() writes+=1 end}
local function car_model(id) return "car"..id end
local function set_timeout() end
'''+rep[:rep.index('-- For other scripts')]+'''
local p=people[1] p.car={object=55,driver=true}
local glass=cb["xel_repair:glass"]
glass(1,0,56) glass(1,-1,55) glass(1,65536,55) glass(1,"0",55) glass(1,1)
assert(writes==0)
glass(1,48,55) assert(writes==1)
p.car.driver=false glass(1,0,55) assert(writes==1)
p.car.driver=true
net.emit=function(src,k,id,action,obj)
 assert(obj==55)
 p.car.object=56 cb["xel_repair:done"](src,id,"ok",1,0)
end
assert(their_game({source=1},"look")=="noCar" and writes==1)
''')
verify("nonplayer XEL veto reasons separate from PVP",server+"""
local deny=hooks["lrp:syncDeny"]
deny(1,nil,"xel_unknown") deny(1,nil,"xel_inventory") deny(2,nil,"xel_inventory")
deny(2,nil,"passive_target") deny(1,nil,"junk") deny(false,nil,"xel_state")
deny(1,2,"xel_state")
commands.sync(0,{"status"})
assert(count("[syncObject] state=0 unknownWeapon=1 inventory=2")==1)
timers[60000]() timers[60000]()
assert(count("[syncReject]")==3 and count("reason=object_xel_inventory count=2")==1)
assert(count("reason=xel_state count=1")==1 and count("reason=object_xel_unknown count=1")==1)
""")
motion=traffic2.replace('local looked,mode','local quiet,x,model=0.1,10,"model"\nlocal looked,mode').replace('quiet=0.1,occupants={},pos={x=10,','model=model,quiet=quiet,occupants={},pos={x=x,')
verify("owner stream: repeated real gaps, same ID dedup, early restore and external control",motion+'''
local function step(q,px)
 T+=0.25 quiet=q x=px timers[250]()
end
local function gap(id)
 quiet=0.02 x=10 burst(2,id)
 step(0.27,10) step(0.03,24)
end
gap(7) gap(7) assert(edits==0)
gap(8) assert(edits==1 and density==0.24 and count("reason=owner_gaps")==1)
for i=1,6 do window() end
assert(edits==2 and density==0.30)
''')
verify("owner stream: no unilateral control, smooth motion, stale, switched and occupied cars",motion+'''
local function step(q,px)
 T+=0.25 quiet=q x=px timers[250]()
end
for id=5,9 do quiet=0.02 x=10 burst(2,id) step(0.02,16) step(0.02,23) end
quiet=0.02 x=10 burst(2,12) step(0.27,10) step(0.02,26)
quiet=0.02 x=10 burst(2,13) step(0.27,10) mode="busy" step(0.02,26) mode="ok"
quiet=0.02 x=10 burst(2,14) step(0.27,10) model="other" step(0.02,26)
quiet=0.02 x=10 burst(2,15) step(0.27,10) step(0.02,120)
quiet=0.02 x=10 burst(2,16) step(0.27,10) hooks.player_left({id=1}) step(0.02,25)
assert(edits==0)
commands.synctraffic(0,{}) assert(count("ownerGaps=1")==1)
''')
