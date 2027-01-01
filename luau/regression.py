shared = Path("shared.luau").read_text(encoding="utf-8")

verify("gesture guards",shared+'''
local aiming,hit,overlay,swing,click,stops,ended=false,false,false,false,false,0,0
local anim={play=function() end,playing=function() return true end,stop=function(t,d,c)
 assert(t==1 and d=="ordinary" and c=="wave")
 stops+=1 return true end}
net.emit=function(e) if e=="xel_emotes:ended" then ended+=1 end end
local input={overlay_busy=function() return overlay end,has_key=function(k) return true end,
 action_pressed=function(k) return k=="punch" and swing end,pressed=function(k) return k=="mouse1" and click end}
local ped={aiming=function() return aiming end}
local function IsPedInMeleeCombat(x) return hit end
local function call(res,fn,withAim)
 assert(res=="lrp_sync_pose" and fn=="readPose") return {melee=hit} end
local weapon={current=function() return "5595784f" end}
local XEL={isLoaded=function() return true end}
do
'''+luau("xel_emotes/client")+'''
end
local function play() cb["xel_emotes:play"]("ordinary","wave",500) end
play() hooks.tick() assert(stops==0)
aiming=true overlay=true hooks.tick() assert(stops==0)
overlay=false hooks.tick() hooks.tick() timers[250]() assert(stops==1 and ended==1)
T+=1 aiming=false play() hit=true hooks.tick() assert(stops==2)
hit=false T+=1 play() swing=true hooks.tick() assert(stops==3)
swing=false T+=1 play() click=true hooks.tick() assert(stops==4)
cb["xel_emotes:play"]("gameplay@interaction_ped@surrender@idle","idle")
aiming=true hit=true hooks.tick() assert(stops==4 and ended==4)
''')
logs = collect("data/stats212.txt")
assert len(logs) == 1139
traffic=shared+'''
local density,edits=0.3,0
local world={get=function() return {traffic=density} end,set_traffic=function(n) density=n edits+=1 return true end}
do
'''+luau("lrp_sync_diag/traffic")+'''
end
local function window() T+=20 timers[20000]() end
local function burst(id,car)
 cb["sixm:stats"](id,"ev=vehicle_recover src=npc_copy car="..car.." err_m=23.5 other=1")
end
local function high()
 for i=1,4 do burst(1,i) burst(2,i+4) end
 window()
end
'''
verify("traffic guards",traffic+'''
commands.synctraffic(1,{"off"})
-- 32 observers, same IDs and repeated aircraft events cannot vote for relief.
for u=3,32 do people[u]={id=u,zone=0,pos={x=u,y=u}} end
for win=1,3 do
 for u=1,32 do
  for i=1,4 do burst(u,i) end
  cb["sixm:stats"](u,"ev=vehicle_recover src=ambient_shared car="..(u+100).." why=flight err_m=30.0")
  cb["sixm:stats"](u,"ev=traffic_stall src=ambient_shared car="..(u+500).." gap_m=30oops")
 end
 window()
end
assert(density==0.30 and edits==0)
for u=3,32 do people[u]=nil end
for j=1,3 do
 for i=1,70 do burst(1,i) end
 cb["sixm:stats"](2,{}) cb["sixm:stats"](2,"ev=vehicle_recover src=npc_copy car=222 err_m=bad") window()
end
for j=1,2 do
 for i=1,20 do burst(1,1) burst(2,2) end window()
end
people[2].zone=1 high() high() people[2].zone=0 assert(edits==0)
high() assert(edits==0) high() assert(edits==1 and density==0.24)
for i=1,5 do window() end assert(edits==1)
window() assert(edits==2 and density==0.3)
for j=1,6 do high() end
assert(density==0.24) hooks.resource_stopping() assert(density==0.3)
for j=1,6 do high() end
density=0.42 window() hooks.resource_stopping() assert(density==0.42)
commands.synctraffic(0,{"off"}) density=0.3 high() high() assert(density==0.3)
''')
verify("VPS replay",traffic+'''
local start=T
local function replay(at,id,msg)
 while T+20<=at do window() end
 cb["sixm:stats"](id,msg)
end
'''+'\n'.join(f'replay({at-logs[0][0]},{p},"{msg}")' for at,p,msg in logs)+f'''
for i=1,7 do window() end
assert(density==0.3)
stdout("events",{len(logs)},"reductions",count("reason=repeated_stalls"),"restored",count("reason=clear"))
assert(edits>0 and edits%2==0)
''')
verify("client-server pair",shared+'''
local endpoints={}
local function connect(id,supported)
 local actions,events={},{}
 endpoints[id]={actions=actions,events=events}
 local function on(name,f) actions[name]=f end
 local net={on=function(name,f) events[name]=f end,emit=function(name,...) cb[name](id,...) end}
 local function me() return people[id] end
 local function PlayerPedId() return id end
 local function IsPedInMeleeCombat(h) return h==1 end
 local function IsPedRagdoll(h) return false end
 local readPose
 local function exports(name,fn) assert(name=="readPose") readPose=fn end
 do
local function PlayerId() return id end
 local function IsPlayerFreeAiming(self) return self==2 end
 local function IsPedReloading(self) return false end
-- Client-local query only. No timer, input changes, server events or damage.
local function query(fn, h)
    if type(fn) ~= "function" then return nil end
    local ok, v = pcall(fn, h)
    if ok and type(v) == "boolean" then return v end
    return nil
end
exports("readPose", function(withAim)
    if type(PlayerPedId) ~= "function" then return nil end
    local h = PlayerPedId()
    if not h or h == 0 then return nil end
    local result = {
        melee = query(IsPedInMeleeCombat, h),
        rag = query(IsPedRagdoll, h)
    }
    if withAim and type(PlayerId) == "function" then
        result.free = query(IsPlayerFreeAiming, PlayerId())
        result.reload = query(IsPedReloading, h)
    end
    return result
end)

 end
 local function call(res,fn,withAim)
  assert(res=="lrp_sync_pose" and fn=="readPose")
  if supported then return readPose(withAim) end
  return nil,"stopped"
 end
 local PlayerPedId,IsPedInMeleeCombat,IsPedRagdoll=nil,nil,nil
 local camera={get=function() return {heading=359.6,pitch=-25} end}
 local ped={aiming=function() return id==1 end,shooting=function() return false end,
  bone=function(n,p) return {x=n=="chest" and 10 or 9.8,y=(p or id)-1,z=2} end}
 local input={action_pressed=function(n) return n=="punch" end,overlay_busy=function() return false end,down=function() return false end}
 local weapon={current=function() return "5595784f" end}
 if not supported then ped=nil camera=nil input=nil weapon=nil end
'''+luau('lrp_sync_diag/client')+'''
end
net.emit=function(id,k,...) if endpoints[id] then endpoints[id].events[k](...) end end
do
'''+luau('lrp_sync_diag/server')+'''
end
local cmd=commands.sync
for i=1,2 do connect(i,true) end
-- Cached client scripts: no client-side resource_started event.
hooks.resource_started()
assert(count("[syncClient] version=170 cap=")==2 and count("source=client")==0 and count("dryRun=")==0)
hooks.resource_started()
for i=1,2 do endpoints[i].actions.resource_started() end
assert(count("[syncClient] version=170 cap=")==2)
cmd(0,{"status"}) assert(count("ready=2 online=2 capturing=false")==1)
cmd(1,{"probe"}) assert(count("dryRun=")==0)
cmd(0,{"probe"}) cb["lrp:sync:checked"](1,1,true)
assert(count("dryRun=true poseReadable=true freeReadable=true reloadReadable=true")==2 and count("source=client")==0)
local function ticks(n)
 for i=1,n do
  T+=0.101
  for _,e in endpoints do e.actions.tick() end
  if timers[100] then timers[100]() end
 end
end
cmd(1,{"watch","1","2"}) cmd(0,{"watch","1","1"}) cmd(0,{"watch","1","9"}) ticks(2)
assert(not timers[100])
cmd(0,{"watch","1","2"})
ticks(1)
local key,sample
for _,v in records do
 if v:find("source=client role=P1") then key=v:match("run=([^ ]+)") sample=v:match("data=(.+)") end
end
assert(key and sample and #string.split(sample,",")==27)
local frame=cb["lrp:sync:frame"]
local s=sample:gsub("^1,101,","2,102,")
frame(9,key,s) frame(2,"wrong",s) frame(1,key,sample) frame(1,key,s..",1") frame(1,key,s.."A")
frame(2,key,(s:gsub("^2,102,","2,45000,"))) frame(2,key,(s:gsub("^2,102,","999,102,")))
assert(count("source=client")==2)
assert(hooks.impact(1,{target={player=2},kind="melee",weapon=0})==nil)
hooks["lrp:syncDeny"](1,2,"passive_sender")
ticks(300)
assert(not timers[100] and count("event=impact")==1 and count("event=deny")==1 and count("fault=false")==2)
assert(count("end=captured")==1 and count("source=client")==596 and count("source=server")==298)
assert(count("aimWithoutFree=298")==1 and count("free=298")==1 and count("meleeRead=298")==2 and count("pairedBones=298")==2 and count("remoteAim=298")==1 and count("melee=298")==1)
assert(people[2].health==150)
assert(count("weaponUnknown=true reportedDamage=-")==1 and count("noAimField=298")==1)
hooks["lrp:syncDeny"](1,2,"xel_inventory")
hooks["lrp:syncDeny"](1,2,"garbage")
timers[60000]() timers[60000]()
assert(count("[syncReject] reason=xel_inventory count=1")==1 and count("[syncReject]")==2)
people[2].aim=people[2].pos
cmd(0,{"start","1","2"}) ticks(2) cmd(0,{"stop"})
assert(count("invalidAim=2")==1)
people[2].aim=nil
connect(2,false)
cmd(0,{"start","1","2"}) ticks(135) cmd(0,{"mark"}) ticks(51)
assert(count("meleeRead=0")==1 and count("end=captured")==2 and count("fault=false")==6 and count("saved=184")==1)
cmd(0,{"watch40","1","2"}) ticks(311) assert(timers[100]) ticks(90) assert(not timers[100])
cmd(0,{"start","1","2"}) ticks(450) assert(count("end=limit")==1)
admin=true cmd(1,{"watch","1","2"}) ticks(2) admin=false ticks(1)
assert(count("end=permission")==1)
cmd(0,{"start","1","2"}) ticks(1) people[2]=nil hooks.player_left({id=2})
assert(count("end=left")==1 and count("client_fault")==0 and not timers[100])
''')
models='''
local looked,mode=0,"ok"
local function object(id)
 looked+=1
 if mode=="none" then return nil end
 if mode=="error" then error("missing") end
 local owner=if id<=4 then 2 else 1
 local v={id=id,owner=owner,zone=0,kind="ped",driving=true,ambient=true,parked=false,world=false,riders=0,quiet=0.1,occupants={},pos={x=10,y=0,z=1}}
 if mode=="taken" then v.occupants={{seat=0,player=1}} end
 if mode=="busy" then v.riders=1 end
 if mode=="private" then v.ambient=false end
 if mode=="world" then v.world=true end
 if mode=="own" then v.owner=2 end
 if mode=="zone" then v.zone=1 end
 if mode=="stale" then v.quiet=3 end
 if mode=="far" then v.pos.x=210 end
 if mode=="floor" then v.pos.z=30 end
 if mode=="walking" then v.driving=false end
 if mode=="parked" then v.kind="vehicle" v.parked=true v.driving=false end
 return v
end
'''
traffic2=traffic.replace('local density,edits',models+'local density,edits')
verify("one source, stale refs, occupancy, ownership, two-window confirmation and restore",traffic2+'''
local function heavy()
 for j=5,12 do burst(2,j) end
 window()
end
for j=1,6 do heavy() end
assert(count("singleHeavy=true")==6 and count("repeated=8")>=5 and edits==0)
for _,what in {"none","error","taken","busy","private","world","own","zone","stale","far","floor","walking","parked"} do
 mode="ok" high() mode=what heavy()
 assert(edits==0,what)
end
mode="ok" high() hooks.player_left({id=1}) heavy() assert(edits==0)
high() people[1].zone=1 heavy() people[1].zone=0 assert(edits==0)
high() heavy()
assert(edits==1 and density==0.24 and count("reason=confirmed_followup")==1)
for j=1,6 do heavy() end
assert(edits==2 and density==0.3)
mode="parked"
for j=1,6 do
 for u=1,2 do
  for i=1,4 do cb["sixm:stats"](u,"ev=traffic_stall src=ambient_shared car="..(i+4*(u-1)).." gap_m=10.0") end
 end
 window()
end
assert(density==0.30 and count("verified=8 sources=2")>=6)
looked=0
for u=3,32 do people[u]={id=u,zone=0,pos={x=u,y=u,z=1}} end
for u=1,32 do for i=1,200 do burst(u,i) end end
assert(looked<=384 and looked>0)
window()
assert(count("checks=384")==1)
''')
server=shared+'''
net.emit=function(...) end
do
'''+luau("lrp_sync_diag/server")+'''
end
'''
verify("melee: zero gameplay writes, PvP only, armour, veto timing, overlap, disconnect and limits",server+'''
local function hit(amt,kind)
 assert(hooks.impact(1,{kind=kind or "melee",target={player=2},weapon=0x5595784f,damage=amt,ragdoll=true})==nil)
end
people[2].armour=50
hit(191)
assert(people[2].health==150 and people[2].armour==50)
T+=0.4 timers[200]() assert(count("[syncFight]")==0)
people[2].health=9 people[2].armour=0 T+=0.3 timers[200]()
assert(count("weapon=bare reported=191 hpBefore=150 hpAfter=9 armourBefore=50 armourAfter=0")==1)
hooks["lrp:syncDeny"](1,2,"passive_target") hit(9) hit(16) hit(23,"bullet")
T+=0.75 timers[200]() assert(count("overlap=true nearDeny=passive_target")==1)
hit(3) hooks["lrp:syncDeny"](1,2,"xel_state")
T+=0.75 timers[200]() assert(count("overlap=false nearDeny=xel_state")==1)
hit(15) hooks.player_left({id=1}) T+=0.75 timers[200]()
hit(25,"bullet") hooks.impact(1,{target={object=2},kind="melee"}) hooks.impact(1,nil)
T+=0.7 timers[200]() assert(count("[syncFight]")==3)
for i=1,80 do hit(i) T+=0.65 timers[200]() end
assert(count("[syncFight]")==60)
timers[60000]() assert(count("disconnected=1 limited=23")==1 and count("[syncReject]")==2)
assert(count("source=client")==0 and count("event=impact")==0 and people[2].health==9)
''')
verify("aim: stable pairs, stale, wrap 359 to 1, missing, invalid, observer and reload",server+'''
commands.sync(0,{"start","1","2"})
local key
for _,row in records do key=key or row:match("run=([^ ]+)") end
assert(key)
local function send(id,i,code,heading,hand,rel)
 local v={i,math.round(T*1000),359,0,0,1,0,0,0,0,1,heading,code==4 and 0 or -1,0,hand,100,90,90,100,0,0,1,rel,code,90,90,90}
 cb["lrp:sync:frame"](id,key,table.concat(v,","))
end
for i=1,6 do
 T+=0.101 send(1,i,4,0,0,0) send(2,i,i==5 and 3 or 1,i==6 and 180 or 1,90,1)
end
T+=0.3 send(2,7,1,0,0,0)
T+=0.1 send(1,8,4,0,0,1) send(2,8,1,0,0,1)
commands.sync(0,{"stop"})
assert(count("observer=P2 stableFreePairs=3 missingPoint=2 invalidPoint=1 bodyPairs=3 bodyGap70=1 handPairs=3 handGap70=3")==1)
assert(count("observer=P1 stableFreePairs=0")==1)
''')
for file in Path('work').rglob("*.luau"):
 code=file.read_text(encoding="utf-8")
 assert 'sync212' not in code.lower() and 'lrp212:' not in code
verify("slash command names, role checks and status",server+'''
assert(commands.sync and not commands.sync212)
local before=#records
commands.sync(1,{"start","1","2"})
commands.sync(1,{"status"})
assert(#records==before and not timers[100])
commands.sync(0,{})
assert(count("/sync start")==1 and count("/synctraffic [on|off]")==1)
commands.sync(0,{"status"})
assert(count("[syncClient] v=170 ready=0 online=2 capturing=false")==1)
''')
verify("traffic command name and console/admin only",traffic+'''
assert(commands.synctraffic and not commands.sync212traffic)
commands.synctraffic(1,{"off"}) commands.synctraffic(0,{})
assert(count("enabled=false")==0)
commands.synctraffic(0,{"off"}) assert(count("enabled=false")==1)
commands.synctraffic(0,{"on"}) assert(count("enabled=true")==2)
''')
plate=shared.replace('local function on(k,f) hooks[k]=f end','''local function on(k,f)
 local prev=hooks[k]
 if prev then hooks[k]=function(...) prev(...) return f(...) end else hooks[k]=f end
end''')+'''
local obj,bag,writes,reads={},{},0,0
local function street(id)
 obj[id]={id=id,owner=1,kind="vehicle",zone=0,model="1234567890abcdef",world=false,ambient=true,
 parked=true,driving=false,riders=0,occupants={}}
 bag[id]={locked=true,trunk_locked=true}
end
local function objects() reads+=1 return obj end
local function object(id) return obj[id] end
local entity_data={get=function(id,k)
 if k==nil then return bag[id] end return bag[id][k] end,
 set=function(id,k,v)
 assert(k=="plate")
 if id==90 then return false elseif id==91 then error("premature removal") end
 bag[id][k]=v writes+=1 return true end}
net.emit=function(...) error("unsolicited network message") end
do
'''+luau("lrp_sync_diag/server")+'''
end
local function step()
 T+=0.5 timers[500]()
end
'''
verify("street plates: exclusions, revalidation, retention, cleanup, no owner PRNG",plate+'''
for id=1,19 do street(id) end
bag[2].plate="ABC 123"
obj[3].kind="ped" obj[4].zone=1 obj[5].parked=false obj[6].world=true obj[7].ambient=false
obj[8].driving=true obj[9].riders=1 obj[10].occupants={{seat=0,player=2}}
obj[11].fuel=0.5 bag[12].owner=2 bag[13].locked=false bag[14].trunk_locked=false
step() obj[15].riders=1 obj[16]=nil obj[17].model="changed"
hooks.object_removed(18) bag[19].plate="ABC 999"
for i=1,6 do step() end
assert(writes==0)
for i=1,5 do step() end
assert(writes==1 and bag[1].plate:match("^%d%u%w  %w%w%w$") and reads==1)
local first=bag[1].plate
hooks.object_created(obj[1]) hooks.object_created(obj[1])
street(20) hooks.object_created(obj[20])
street(90) hooks.object_created(obj[90]) street(91) hooks.object_created(obj[91])
for i=1,9 do step() end
assert(writes==2 and bag[20].plate~=first and bag[1].plate==first)
commands.sync(0,{"status"}) assert(count("errors=2 capped=0")==1)
hooks.object_removed(1) street(1) hooks.object_created(obj[1])
for i=1,8 do step() end
assert(bag[1].plate==first)
bag[20].plate="OWN 567" hooks.resource_stopping()
assert(bag[1].plate==nil and bag[20].plate=="OWN 567" and bag[2].plate=="ABC 123")
''')
verify("street plates: workload limit, collision and duplicate handling",plate+'''
for i=1,540 do street(i) hooks.object_created(obj[i]) end
for i=1,80 do local prev=writes step() assert(writes-prev<=8) end
assert(writes==510 and reads==1)
local seen={}
for i,row in bag do if row.plate then assert(not seen[row.plate]) seen[row.plate]=i end end
street(436700161) hooks.object_created(obj[436700161])
for i=1,8 do step() end
assert(bag[436700161].plate and bag[436700161].plate~=bag[1].plate)
''')
menu=shared+'''
local focus,held,action,driver,id,access,session=false,{},nil,1,77,true,nil
local actions,parts={},{}
local function me() return people[1] end
local ped={vehicle=function() return id end}
local entity_data={get=function(obj,key) assert(obj==id and key=="trunk_locked") return access end}
local car={seats=function() return {[-1]=driver} end,doors=function() return parts end,
 door=function(name,open) table.insert(actions,{name,open,id}) return true end}
local input={block=function(key,b) held[key]=b end,pressed=function(k) return k=="o" end,overlay_busy=function() return false end}
local function SetNuiFocus(b) focus=b return true end
local function SetNuiFocusKeepInput(b) end
local function IsNuiFocused() return focus end
local function SendNUIMessage(msg) if msg.kind=="state" then session=msg.session end return true end
local function RegisterNUICallback(k,f) action=f end
do
'''+Path("work/lrp_vehicle_menu/client.luau").read_text(encoding="utf-8")+'''
end
local function tick(n)
 for i=1,n do T+=0.101 timers[100]() end
end
local function click(name,s)
 local result=nil
 action({name=name,session=s or session},function(v) result=v.ok end)
 return result
end
hooks.tick()
assert(focus)
'''
verify("doors: no spontaneous reopening, reverse in flight, stop retry on confirmation",menu+'''
assert(click("front_left"))
parts={"front_left"} tick(10) parts={} tick(35)
assert(#actions==1 and actions[1][2])
assert(click("front_left") and click("front_left"))
parts={"front_left"} tick(6) assert(#actions==4 and not actions[4][2])
parts={} tick(1) parts={"front_left"} tick(20) assert(#actions==4)
assert(click("front_left")) tick(30)
assert(#actions==7 and not actions[7][2])
hooks.resource_stopping() assert(not focus)
for k,b in held do assert(not b) end
''')
verify("doors: trunk belongs to XEL, stale panel, switching seats and cars",menu+'''
access=false parts={"front_left","boot","hood"}
assert(not click("boot") and not click("hood",222) and #actions==0)
assert(click("all") and #actions==2)
id=88 tick(10) assert(#actions==2 and not focus)
hooks.tick() access=true assert(click("boot"))
access=false tick(20) assert(#actions==3)
assert(click("hood")) driver=2 tick(20) assert(#actions==4 and not focus)
driver=1 id=false hooks.tick() assert(click("hood")) tick(20) assert(#actions==5)
''')
