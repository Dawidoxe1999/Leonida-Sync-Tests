-- Client measurements for the two actors and optional observer of a bounded admin test.
-- Only derived angles, distances and flags. No aim override or synthetic hits.
local run=nil
local function read(f,...)
    if type(f)~="function" then return nil end
    local ok,v=pcall(f,...)
    if ok then return v end
    return nil
end
local function flag(b)
    if b==true then return 1 elseif b==false then return 0 end
    return -1
end
local function num(v)
    if type(v)=="number" and v==v and math.abs(v)<1e7 then return v end
    return nil
end
local function angle(x)
    return if num(x) then math.round(x)%360 else -1
end
local function valid(p)
    return type(p)=="table" and num(p.x) and num(p.y) and num(p.z)
end
local function heading(a,b)
    if not valid(a) or not valid(b) then return -1 end
    local x,y=b.x-a.x,b.y-a.y
    if x*x+y*y<0.003 then return -1 end
    return angle(math.deg(math.atan2(-x,y)))
end
local function cm(a,b)
    if not valid(a) or not valid(b) then return -1 end
    local dx,dy,dz=a.x-b.x,a.y-b.y,a.z-b.z
    return math.min(10000,math.round(100*math.sqrt(dx*dx+dy*dy+dz*dz)))
end
local function bone(n,id)
    if not ped then return nil end
    if id then return read(ped.bone,n,id) end
    return read(ped.bone,n)
end
local function bit(f) return type(f)=="function" and 1 or 0 end
local retriedViews=false
local function hello()
    local cap=bit(camera and camera.get)+2*bit(ped and ped.bone)+4*bit(ped and ped.aiming)+
        8*bit(IsPedInMeleeCombat)+16*bit(input and input.action_pressed)+32*bit(ped and ped.shooting)+
        64*bit(PlayerPedId)+128*bit(input and input.overlay_busy)+256*bit(weapon and weapon.current)
    local bridge=read(call,"lrp_sync_pose","readSharedCar",0)
    local views=bit(camera and camera.visible)+2*bit(traffic and traffic.nearby)+
        4*bit(camera and camera.state)+8*bit(car and car.windows)+
        (type(bridge)=="table" and bridge.supported==true and 16 or 0)
    net.emit("lrp:sync:ready",170,cap,views)
    -- The compatibility export may finish loading after the first hello.
    -- Check capability once more without reading any vehicle or starting a trace.
    if views<31 and not retriedViews and type(set_timeout)=="function" then
        retriedViews=true
        set_timeout(7000,hello)
    end
end
local function sample(r,t)
    local self=read(me)
    if not self or self.id~=r.self then run=nil return end
    local a,b=read(player,self.id),read(player,r.other)
    if not a then return end
    local cam=read(camera and camera.get)
    local h=read(PlayerPedId)
    local aiming=read(ped and ped.aiming)
    local melee=if h and h~=0 then read(IsPedInMeleeCombat,h) else nil
    local rag=if h and h~=0 then read(IsPedRagdoll,h) else nil
    local state=read(call,"lrp_sync_pose","readPose",true)
    if type(state)=="table" then
        if melee==nil then melee=state.melee end
        if rag==nil then rag=state.rag end
    else
        state={}
    end
    local w=read(weapon and weapon.current)
    local gaze=type(cam)=="table" and cam.heading or nil
    local pitch=type(cam)=="table" and num(cam.pitch) or nil
    local chest=bone("chest")
    local right,left=bone("right_hand"),bone("left_hand")
    local theirs,hand,peerLeft=nil,nil,nil
    if b and cm(a.pos,b.pos)>=0 and cm(a.pos,b.pos)<2400 then
        theirs=bone("chest",r.other)
        hand=bone("right_hand",r.other)
        peerLeft=bone("left_hand",r.other)
    end
    local nearHand=cm(right,theirs)
    local other=cm(left,theirs)
    if nearHand<0 or other>=0 and other<nearHand then nearHand=other end
    local aimDir=if b then heading(b.pos,b.aim) else -1
    -- 0 no peer, 1 no aim field, 2 unreadable position, 3 no useful horizontal direction, 4 valid.
    local aimCode=if not b then 0 elseif b.aim==nil then 1 elseif not valid(b.pos) or not valid(b.aim) then 2 elseif aimDir<0 then 3 else 4
    local bits=r.buttons
    r.buttons=0
    r.seq+=1
    local armed=if type(w)=="string" then (if string.lower(w)=="5595784f" then 0 else 1) else -1
    local values={r.seq,math.round((t-r.start)*1000),angle(a.heading),angle(gaze),
        if pitch then math.clamp(math.round(pitch),-90,90) else -999,
        flag(aiming),flag(melee),flag(rag),bits,flag(read(input and input.overlay_busy)),
        armed,angle(b and b.heading),aimDir,heading(chest,right),heading(theirs,hand),
        cm(a.pos,b and b.pos),nearHand,cm(hand,chest),cm(chest,theirs),
        heading(a.pos,b and b.pos),heading(b and b.pos,a.pos),flag(state.free),flag(state.reload),
        aimCode,cm(right,theirs),cm(left,theirs),cm(peerLeft,chest)}
    local data=table.concat(values,",")
    if r.check then
        -- No pose, combat state or buttons leave the game in this self-test.
        return #values==27 and #data>=53 and #data<=153 and values[3]>=0 and values[4]>=0,
            values[7]>=0 and values[8]>=0, values[22]>=0, values[23]>=0
    end
    net.emit("lrp:sync:frame",r.key,data)
end
net.on("lrp:sync:begin",function(key,self,other)
    if type(key)~="string" or type(self)~="number" or type(other)~="number" or self==other then return end
    local t=now()
    run={key=key,self=self,other=other,start=t,next=t,seq=0,buttons=0}
    hello()
end)
net.on("lrp:sync:end",function(key) if run and run.key==key then run=nil end end)
net.on("lrp:sync:probe",function(challenge)
    hello()
    if type(challenge)~="number" then return end
    local t=now()
    local p=read(me)
    if not p then return end
    local ok,result,pose,free,reload=pcall(sample,{check=true,start=t,self=p.id,other=0,seq=0,buttons=0},t)
    net.emit("lrp:sync:checked",challenge,ok and result==true,ok and pose==true,ok and free==true,ok and reload==true)
end)
on("resource_started",hello)
-- The server VM can restart while FasterMP keeps the unchanged client VM.
-- Re-register the protocol version and API availability only.
net.on("lrp:sync:version",hello)
-- The server selects a nearby street object. Sample at most once per ticket.
-- Never send player positions, license plates or unfiltered pool contents.
do
    local last=-1e6
    net.on("lrp:sync:view",function(ticket,id,kind,owner,x,y,z)
        if type(ticket)~="number" or type(id)~="number" or not num(x) or not num(y) or not num(z)
            or now()-last<0.35 then return end
        last=now()
        local function reply(code,v)
            local place=v or {x=x,y=y,z=z}
            local frame=flag(read(camera and camera.visible,place.x,place.y,place.z,kind==0 and 1 or 2))
            if not v then net.emit("lrp:sync:seen",ticket,code,frame) return end
            net.emit("lrp:sync:seen",ticket,code,frame,math.round(v.x*10),math.round(v.y*10),math.round(v.z*10),math.round(v.speed*10))
        end
        if kind==0 then return reply(0) end
        local v=nil
        if kind==1 then
            v=read(call,"lrp_sync_pose","readSharedCar",id)
            if type(v)~="table" then return reply(-1) end
            if not v.bound then return reply(1) end
        elseif kind==2 then
            local rows=read(traffic and traffic.nearby,150)
            if type(rows)~="table" then return reply(-1) end
            for _,r in rows do
                if r.id==id and r.owner==owner and r.owned==false and r.stopped==false then v=r break end
            end
            if not v then return reply(1) end -- includes API filtering and the 16-entry limit
        else return end
        if not valid(v) or not num(v.speed) or v.speed<0 or v.speed>150 or
            (v.x==0 and v.y==0 and v.z==0) then return reply(-1) end
        reply(2,v)
    end)
end
-- The two peers have to independently resolve the same active traffic driver.
-- A missing field, a busy camera, an occupied car or either position in the
-- picture vetoes retirement. No car deletion, task or ownership call here.
do
    local last=-1e6
    net.on("lrp:sync:outside",function(key,id,owner,model,x,y,z,cx,cy,cz)
        if type(key)~="number" or type(id)~="number" or type(owner)~="number" or type(model)~="string"
            or not num(x) or not num(y) or not num(z) or not num(cx) or not num(cy) or not num(cz)
            or now()-last<1 then return end
        last=now()
        local p=read(me)
        local cam=read(camera and camera.state)
        if not p or type(p.id)~="number" or not cam or cam.gameplay~=true or cam.cinematic~=false
            or cam.aiming~=false or read(input and input.overlay_busy)~=false
            or not ped or type(ped.vehicle)~="function" or ped.vehicle()~=nil
            or read(ped.aiming)~=false or read(ped.shooting)~=false then return end
        if read(camera.visible,x,y,z,12)~=false or read(camera.visible,cx,cy,cz,10)~=false then return end
        local rows=read(traffic and traffic.nearby,150)
        if type(rows)~="table" then return end
        local owns=p.id==owner
        for _,v in rows do
            if v.id~=id then continue end
            if v.owner~=owner or v.owned~=owns or v.stopped~=false or not valid(v) or not num(v.speed)
                or type(v.driver_model)~="string" or v.driver_model:lower()~=model:lower()
                or read(camera.visible,v.x,v.y,v.z,10)~=false then return end
            if owns then
                if v.speed<4 or v.speed>35 or cm(v,{x=x,y=y,z=z})>600 then return end
            elseif v.speed<0 or v.speed>=1 or cm(v,{x=cx,y=cy,z=cz})>140 then return end
            net.emit("lrp:sync:outsideSeen",key,true)
            return
        end
    end)
end
-- Steady aim only. No button or camera vectors leave the game in this path.
do
    local since,last=nil,-1e6
    if camera and camera.state and ped and ped.aiming then
        set_interval(500,function()
            if read(ped.aiming)~=true then since=nil return end
            local c=read(camera.state)
            if type(c)~="table" or c.aiming~=true or c.cinematic==true then since=nil return end
            local t=now()
            if not since or t-since>0.85 then since=t return end
            since=t
            if t-last>=3 then last=t net.emit("lrp:sync:steady") end
        end)
    end
    local generation=0
    local function pointOf(b)
        if not b or not valid(b.pos) then return -1 end
        if not b.aim then return 0 end
        return if valid(b.aim) and heading(b.pos,b.aim)>=0 then 1 else -1
    end
    net.on("lrp:sync:aimCheck",function(ticket,peer)
        generation+=1
        local epoch=generation
        local b=read(player,peer)
        local first=pointOf(b)
        net.emit("lrp:sync:aimSeen",ticket,first)
        if type(set_timeout)~="function" or first<0 then return end
        -- Re-read the same instance after the next few state updates. Only
        -- a classification is sent. No look-at task or synthetic weapon flag.
        local start=now()
        local origin,zone={x=b.pos.x,y=b.pos.y,z=b.pos.z},b.zone
        local from=first==1 and heading(b.pos,b.aim) or -1
        set_timeout(170,function()
            if epoch~=generation or now()-start>0.38 then return end
            local nextB=read(player,peer)
            local code=pointOf(nextB)
            if code<0 or cm(origin,nextB.pos)>250 or zone~=nextB.zone then return end
            local swing=0
            if from>=0 and code==1 then
                swing=math.abs((heading(nextB.pos,nextB.aim)-from+180)%360-180)
            end
            net.emit("lrp:sync:aimAgain",ticket,code,swing)
        end)
    end)
end
-- One short native generation pause on the source game only. Never release
-- another resource's hold, clear a pedestrian or affect any existing copy.
local lastHold=-1e6
net.on("lrp:sync:footHold",function(peer)
    if type(peer)~="number" or peer<=0 or peer%1~=0 or now()-lastHold<8 then return end
    local who=read(me)
    if not who or who.id==peer or type(peds)~="table" then return end
    local a,b=read(player,who.id),read(player,peer)
    if not a or not b or not valid(a.pos) or not valid(b.pos)
        or math.abs(a.pos.z-b.pos.z)>5 or cm(a.pos,b.pos)>7000 then return end
    if read(peds.hold_area,true)==true then
        lastHold=now()
        net.emit("lrp:sync:footHeld")
    end
end)
-- Passive consistency check for two real occupants. No polling of nearby cars,
-- key presses or other players' bones, and no instructions to modify a vehicle.
do
    local lastId,lastBits,lastBody,lastAt
    local function parts()
        local id=ped.vehicle()
        if type(id)~="number" or id<=0 then lastId=nil return end
        local seats=car.seats()
        if not seats or type(seats[-1])~="number" then lastId=nil return end
        local passenger=false
        for seat,occupant in seats do
            if seat~=-1 and type(occupant)=="number" and occupant~=seats[-1] then passenger=true break end
        end
        if not passenger then lastId=nil return end
        local v=car.health()
        if type(v)~="table" or not num(v.body) or not num(v.parts) then return end
        local body=math.round(math.clamp(v.body,0,1)*100)
        local t=now()
        if id==lastId and v.parts==lastBits and body==lastBody and t-lastAt<3 then return end
        lastId,lastBits,lastBody,lastAt=id,v.parts,body,t
        local rows=read(car.windows,id)
        local mask=-1
        if type(rows)=="table" then
            mask=0
            for _,i in rows do
                if not num(i) or i%1~=0 or i<0 or i>7 then mask=-1 break end
                mask=bit32.bor(mask,2^i)
            end
        end
        net.emit("lrp:sync:parts",id,v.parts,body,mask)
    end
    if car and car.health and car.seats and ped and ped.vehicle then
        set_interval(1000,parts)
    end
end
on("resource_stopping",function() run=nil end)
-- One debounced unarmed action, a separate native combat reading, and
-- independent hit processing on the server. Never transmit a suggested target.
local attackAt=-1e6
local function unarmed(t)
    if not input or not input.action_pressed or t-attackAt<0.24 or type(set_timeout)~="function"
        or not (input.action_pressed("attack") or input.action_pressed("punch"))
        or read(input.overlay_busy)~=false or read(weapon and weapon.current)~="5595784f"
        or not ped or type(ped.vehicle)~="function" or ped.vehicle()~=nil or read(ped.is_cuffed)==true then return end
    local p=read(me)
    if not p or not p.id then return end
    attackAt=t
    local a=read(call,"lrp_sync_pose","readPose",false)
    if type(a)=="table" and a.rag==true then return end
    set_timeout(110,function()
        if attackAt~=t or now()-t>0.28 then return end
        local b=read(me)
        if not b or b.id~=p.id or p.zone~=b.zone or ped.vehicle()~=nil
            or read(weapon and weapon.current)~="5595784f" then return end
        local c=read(call,"lrp_sync_pose","readPose",false)
        local before=type(a)=="table" and a.melee
        local after=type(c)=="table" and c.melee
        local known=(type(a)=="table" and a.melee==false) or (type(c)=="table" and c.melee==false)
        net.emit("lrp:sync:unarmed",if before==true or after==true then 1 elseif known then 0 else -1)
    end)
end
on("tick",function()
    unarmed(now())
    local r=run
    if not r then return end
    local t=now()
    if t<r.start or t-r.start>45 or r.seq>=460 then run=nil return end
    if input and not read(input.overlay_busy) then
        if read(input.action_pressed,"attack") then r.buttons=bit32.bor(r.buttons,1) end
        if read(input.action_pressed,"punch") then r.buttons=bit32.bor(r.buttons,2) end
        if read(input.down,"mouse1") then r.buttons=bit32.bor(r.buttons,4) end
        if read(input.down,"mouse2") then r.buttons=bit32.bor(r.buttons,8) end
    end
    if read(ped and ped.shooting) then r.buttons=bit32.bor(r.buttons,16) end
    if t>=r.next then
        r.next=t+0.099
        local ok=pcall(sample,r,t)
        if not ok then
            net.emit("lrp:sync:fault",r.key)
            run=nil
        end
    end
end)
