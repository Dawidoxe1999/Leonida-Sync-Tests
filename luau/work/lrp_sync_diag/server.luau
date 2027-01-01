-- Bounded, admin-only traces. Never apply client data to gameplay.
local round=nil
local serial=0
local function number(v)
    return if type(v)=="number" and v==v and math.abs(v)<1e10 then tostring(math.round(v*100)/100) else "-"
end
local function xyz(p)
    if type(p)~="table" then return "-" end
    return number(p.x)..","..number(p.y)..","..number(p.z)
end
local function tag(r)
    return "[sync] run="..r.key.." ms="..math.round((now()-r.t)*1000)
end
local function say(id,text)
    if id==0 then print(text) else notice(id,text) end
end
local function finish(r,why)
    if round~=r then return end
    round=nil
    clear_timer(r.timer)
    for i,id in r.ids do
        local u=r.rx[id]
        if player(id) then pcall(net.emit,id,"lrp:sync:end",r.key) end
        print(tag(r).." client=P"..i.." rows="..u.count.." aim="..u.aim.." melee="..u.melee..
            " skipped="..u.skipped.." noAimField="..u.noAim.." invalidAim="..u.badAim.." pairedBones="..u.bones.." remoteAim="..u.remote.." free="..u.free.." aimWithoutFree="..u.otherAim.." meleeRead="..u.readable.." fault="..tostring(u.fault==true))
        print(tag(r).." observer=P"..i.." stableFreePairs="..u.pairs.." missingPoint="..u.missing..
            " invalidPoint="..u.invalid.." bodyPairs="..u.body.." bodyGap70="..u.bodyGap..
            " handPairs="..u.hands.." handGap70="..u.handGap..
            " nonFreePairs="..u.nonFree.." nonFreeMissing="..u.nonFreeMissing)
    end
    print(tag(r).." end="..why.." samples="..r.n.." impacts="..r.hits.." denies="..r.denies.." omitted="..r.omitted)
end
-- Client data is observational only. Roles are derived from the connection, not the payload.
local caps,helloAt,observations={},{},{}
on("resource_started",function()
    for _,p in players() do
        if not caps[p.id] then pcall(net.emit,p.id,"lrp:sync:version") end
    end
end)
local waiting,challenge,untilAt={},0,0
net.on("lrp:sync:checked",function(src,id,passed,pose,free,reload)
    if waiting[src] and id==challenge and now()<=untilAt and type(passed)=="boolean" then
        waiting[src]=nil
        print("[syncClient] dryRun="..tostring(passed).." poseReadable="..tostring(pose==true).." freeReadable="..tostring(free==true).." reloadReadable="..tostring(reload==true))
    end
end)
local function integer(x,min,max)
    return type(x)=="number" and x>=min and x<=max and x%1==0
end
net.on("lrp:sync:ready",function(src,version,mask,views)
    if version~=170 or not integer(mask,0,511) or not player(src) then return end
    local t=now()
    if helloAt[src] and t-helloAt[src]<1 then return end
    caps[src]=mask
    observations[src]=if integer(views,0,31) then views else 0
    helloAt[src]=t
    print("[syncClient] version=170 cap="..mask.." views="..(integer(views,0,31) and views or -1))
end)
local view={aim=0,missing=0,unknown=0,pairs=0,glass=0,bits=0,doors=0,body=0,settled=0,handoffs=0}
local function viewStatus(period)
    local s="[syncView] period="..period
    for _,k in {"aim","missing","unknown","pairs","glass","bits","doors","body","settled","handoffs"} do
        s..=" "..k.."="..view[k]
        if period>0 then view[k]=0 end
    end
    return s
end
local function apiStatus(period)
    local clients,shared,driver,cam=0,0,0,0
    for _,p in players() do
        local v=observations[p.id]
        if v~=nil then
            clients+=1
            if bit32.band(v,16)~=0 then shared+=1 end
            if bit32.band(v,2)~=0 then driver+=1 end
            if bit32.band(v,1)~=0 then cam+=1 end
        end
    end
    return "[syncApi] period="..period.." clients="..clients.." bridge="..shared.." nearby="..driver.." camera="..cam
end
on("player_left",function(p) observations[p.id]=nil end)
local act={aimLate=0,aimStillMissing=0,aimEnded=0,aimTurn=0,attempt=0,native=0,unknown=0,paired=0,noImpact=0,large=0}
local function actionStatus()
    local s="[syncAction]"
    for _,k in {"aimLate","aimStillMissing","aimEnded","aimTurn","attempt","native","unknown","paired","noImpact","large"} do
        s..=" "..k.."="..act[k]
    end
    return s
end
set_interval(15000,function() print(viewStatus(15)) print(apiStatus(15)) end)
do
    local requested,seen,nonce={},{},0
    local function close(a,b)
        if not a or not b or a.zone~=0 or b.zone~=0 or not a.pos or not b.pos
            or not a.pos.z or not b.pos.z or (a.health and a.health<=0) or (b.health and b.health<=0) then return nil end
        local x,y,z=a.pos.x-b.pos.x,a.pos.y-b.pos.y,a.pos.z-b.pos.z
        local d=x*x+y*y+z*z
        if d<=35^2 and math.abs(z)<=4 then return d end
    end
    net.on("lrp:sync:steady",function(id)
        if not caps[id] then return end
        local t=now()
        if requested[id] and t-requested[id]<2.8 then return end
        requested[id]=t
        local p=player(id)
        local best,dist=nil,1e6
        for _,q in players() do
            if q.id==id or not caps[q.id] or (seen[q.id] and t-seen[q.id].at<1) then continue end
            local d=close(p,q)
            if d and d<dist then best,dist=q.id,d end
        end
        if not best then return end
        nonce+=1
        seen[best]={at=t,key=nonce,src=id}
        pcall(net.emit,best,"lrp:sync:aimCheck",nonce,id)
    end)
    net.on("lrp:sync:aimSeen",function(id,key,code)
        local q=seen[id]
        if not q or q.used or q.key~=key or not integer(code,-1,1) then return end
        q.used=true
        if now()-q.at>0.6 or not close(player(q.src),player(id)) then return end
        if code<0 then view.unknown+=1 return end
        q.point=code
        view.aim+=1
        if code==0 then view.missing+=1 end
    end)
    net.on("lrp:sync:aimAgain",function(id,key,code,turn)
        local q=seen[id]
        if not q or q.key~=key or q.done or q.point==nil or not integer(code,0,1)
            or not integer(turn,0,180) or now()-q.at<0.10 or now()-q.at>0.65
            or not close(player(q.src),player(id)) then return end
        q.done=true
        if q.point==0 then
            if code==1 then act.aimLate+=1 else act.aimStillMissing+=1 end
        elseif code==0 then act.aimEnded+=1
        elseif turn>=100 then act.aimTurn+=1 end
    end)
    on("player_left",function(p)
        requested[p.id]=nil seen[p.id]=nil
        for id,q in seen do if q.src==p.id then seen[id]=nil end end
    end)
end
local function session(src,key)
    local r=round
    if not r or key~=r.key or not r.roles[src] or now()-r.t>45 then return nil end
    if r.owner~=0 and not is_admin(r.owner) then finish(r,"permission") return nil end
    return r
end
local limits={{1,460},{0,45100},{-1,359},{-1,359},{-999,90},{-1,1},{-1,1},{-1,1},{0,31},{-1,1},
    {-1,1},{-1,359},{-1,359},{-1,359},{-1,359},{-1,10000},{-1,10000},{-1,10000},{-1,10000},{-1,359},{-1,359},{-1,1},{-1,1},{0,4},{-1,10000},{-1,10000},{-1,10000}}
local function compareYaw(a,b)
    if a<0 or b<0 then return nil end
    return math.abs((a-b+180)%360-180)
end
-- A remote hand is a pose proxy, never proof of a hit or the actual aim vector.
-- Match each recent sender frame at most once per observer. Skip transitions.
local function pair(r,src,u,v,t)
    local other=r.rx[r.ids[if r.roles[src]==1 then 2 else 1]]
    local last=u.last
    local clear=v[11]==1 and v[23]==0 and v[8]==0 and v[10]==0 and bit32.band(v[9],16)==0
    local steady=clear and v[22]==1
    local otherAim=clear and v[22]==0 and v[6]==1
    local consecutive=last and last.seq+1==v[1] and t-last.t<=0.2 and v[2]-last.ms<=200
    u.last={seq=v[1],ms=v[2],t=t,body=v[3],hand=v[14],
        steady=if steady then (if consecutive then last.steady+1 else 1) else 0,
        otherAim=if otherAim then (if consecutive then last.otherAim+1 else 1) else 0}
    local peer=other.last
    if not peer or (peer.steady<4 and peer.otherAim<4) or peer.seq==u.matched or t-peer.t>0.20
        or math.abs(v[2]-peer.ms)>200 or v[16]<0 or v[16]>=2400 or v[24]==0 then return end
    u.matched=peer.seq
    if peer.otherAim>=4 then
        u.nonFree+=1
        if v[24]==1 then u.nonFreeMissing+=1 end
        return
    end
    u.pairs+=1
    if v[24]==1 then u.missing+=1 elseif v[24]~=4 then u.invalid+=1 end
    local body=compareYaw(peer.body,v[12])
    local hand=compareYaw(peer.hand,v[15])
    if body then u.body+=1 if body>=70 then u.bodyGap+=1 end end
    if hand then u.hands+=1 if hand>=70 then u.handGap+=1 end end
end
net.on("lrp:sync:frame",function(src,key,data)
    local r=session(src,key)
    if not r or type(data)~="string" or #data>153 or #data<53 then return end
    local u=r.rx[src]
    local t=now()
    u.credit=math.min(8,u.credit+(t-u.at)*12)
    u.at=t
    if u.credit<1 or u.count>=460 then return end
    u.credit-=1
    if data:find("[^0-9,%-]") then return end
    local parts=string.split(data,",")
    if #parts~=#limits then return end
    local vals={}
    for i,range in limits do
        local x=tonumber(parts[i])
        if not integer(x,range[1],range[2]) then return end
        vals[i]=x
    end
    if vals[1]<=u.seq or vals[2]<=u.ms or vals[2]>(t-r.t)*1000+1200 then return end
    if vals[5]<-90 and vals[5]~=-999 then return end
    if (vals[24]==4)~=(vals[13]>=0) then return end
    pair(r,src,u,vals,t)
    u.skipped+=vals[1]-u.seq-1
    if vals[24]==1 then u.noAim+=1 end
    if vals[24]==2 or vals[24]==3 then u.badAim+=1 end
    u.seq=vals[1]
    u.ms=vals[2]
    u.count+=1
    if vals[6]==1 then u.aim+=1 end
    if vals[22]==1 then u.free+=1 end
    if vals[6]==1 and vals[22]==0 then u.otherAim+=1 end
    if vals[7]==1 then u.melee+=1 end
    if vals[7]>=0 then u.readable+=1 end
    if vals[14]~=-1 and vals[15]~=-1 then u.bones+=1 end
    if vals[13]~=-1 then u.remote+=1 end
    print(tag(r).." source=client role=P"..r.roles[src].." v=170 data="..data)
end)
net.on("lrp:sync:fault",function(src,key)
    local r=session(src,key)
    if r and not r.rx[src].fault then
        r.rx[src].fault=true
        print(tag(r).." client_fault=P"..r.roles[src])
    end
end)

local function sample(r)
    if round~=r then return end
    if r.owner~=0 and not is_admin(r.owner) then finish(r,"permission") return end
    if now()-r.t>=45 then finish(r,"limit") return end
    local record=tag(r).." source=server"
    for i,id in r.ids do
        local p=player(id)
        if not p then finish(r,"left") return end
        local car=if type(p.car)=="table" then p.car else nil
        local vehicle="-"
        if car and car.object then
            if not r.cars[car.object] then r.seq+=1 r.cars[car.object]=r.seq end
            vehicle=tostring(r.cars[car.object])..(if car.driver then "D" else "P")
        elseif p.car==false then vehicle="foot" end
        record..=" P"..i.."="..table.concat({number(p.zone),xyz(p.pos),xyz(p.velocity),
            number(p.ping),number(p.health),number(p.max_health),number(p.armour),vehicle},"/")
    end
    r.n+=1
    if r.full then
        print(record)
        if now()-r.t>=r.duration then
            print(tag(r).." saved="..r.n)
            finish(r,"captured")
        end
        return
    end
    r.head=(r.head%460)+1
    r.rows[r.head]={at=now(),line=record}
    if r.mark and now()>=r.mark+5 then
        local n=0
        for offset=1,460 do
            local row=r.rows[(r.head+offset-1)%460+1]
            if row and row.at>=r.t and row.at<=r.mark+5 then
                print(row.line)
                n+=1
            end
        end
        print(tag(r).." saved="..n)
        finish(r,"captured")
    end
end
local function mark(r)
    if r.mark then return end
    r.mark=now()
    print(tag(r).." mark=1")
end
local kinds={melee=true,push=true,bullet=true,vehicle=true}
-- Short-lived, one-to-one correlation, including impacts arriving before
-- the delayed local animation sample. Nothing here grants or vetoes damage.
local tries,early,pressAt={},{},{}
local function forgetAction(id)
    tries[id]=nil early[id]=nil pressAt[id]=nil
end
local function allowedFoot(p)
    return p and p.zone==0 and p.car==false and type(p.health)=="number" and p.health>0
end
local function expireTry(id,t)
    local a=tries[id]
    if not a then return end
    if not allowedFoot(player(id)) then forgetAction(id) return end
    if t-a.at>0.78 then tries[id]=nil act.noImpact+=1 end
end
net.on("lrp:sync:unarmed",function(id,phase)
    if not caps[id] or not integer(phase,-1,1) then return end
    local t=now()
    if pressAt[id] and t-pressAt[id]<0.21 then return end
    pressAt[id]=t
    if not allowedFoot(player(id)) then return end
    act.attempt+=1
    if phase==1 then act.native+=1 elseif phase<0 then act.unknown+=1 end
    expireTry(id,t)
    if early[id] and t-early[id]<=0.32 then
        early[id]=nil act.paired+=1 return
    end
    -- Never use one hit for multiple clicks. The earlier unpaired click
    -- is closed when the next one is admitted.
    if tries[id] then act.noImpact+=1 end
    tries[id]={at=t}
end)
local function matchAction(id,hit)
    if hit.kind~="melee" or hit.weapon~=0x5595784f or not caps[id] or not allowedFoot(player(id)) then return end
    local t=now()
    expireTry(id,t)
    if tries[id] then tries[id]=nil act.paired+=1 else early[id]=t end
    if integer(hit.damage,100,100000) and hit.target.player then act.large+=1 end
end
on("player_left",function(p) forgetAction(p.id) end)
on("player_died",function(p) forgetAction(p.id) end)
on("player_car",function(p) forgetAction(p.id) end)
set_interval(1000,function()
    local t=now()
    for id in tries do expireTry(id,t) end
    for id,stamp in early do if t-stamp>0.32 then early[id]=nil end end
end)
-- Passive PvP sampling. Snapshot only the recipient of a melee impact. No veto,
-- health write, extra network request, or assumption that the damage was applied.
local pending,recentDeny={},{}
local counts={melee=0,overlap=0,unreadable=0,left=0,limited=0}
local slots,printed=0,0
local function metric(x)
    if integer(x,0,100000) then return tostring(x) end
    return "-"
end
local function observe(from,to,hit)
    if not integer(to,1,4294967295) or from==to then return end
    local old=pending[to]
    if old and hit.kind~="push" then old.overlap=true end
    if hit.kind~="melee" then return end
    counts.melee+=1
    if old then counts.overlap+=1 return end
    if slots>=32 or printed+slots>=60 then counts.limited+=1 return end
    local p=player(to)
    if not p then counts.unreadable+=1 return end
    local t=now()
    local d=recentDeny[to]
    local reason=if d and d.from==from and t-d.at<=0.05 then d.reason else nil
    pending[to]={from=from,t=t,damage=metric(hit.damage),hp=metric(p.health),armour=metric(p.armour),
        weapon=if hit.weapon==0x5595784f then "bare" elseif not hit.weapon or hit.weapon==0 then "unknown" else "other",
        reason=reason,ragdoll=if type(hit.ragdoll)=="boolean" then tostring(hit.ragdoll) else "-"}
    slots+=1
end
set_interval(200,function()
    if slots==0 and not next(recentDeny) then return end
    local t=now()
    for to,d in recentDeny do if t-d.at>0.1 then recentDeny[to]=nil end end
    for to,a in pending do
        local p=player(to)
        if not p then pending[to]=nil slots-=1 counts.left+=1 continue end
        if integer(p.health,0,100000) then a.low=math.min(a.low or p.health,p.health) end
        if integer(p.armour,0,100000) then a.lowArmour=math.min(a.lowArmour or p.armour,p.armour) end
        if t-a.t>=0.60 then
            pending[to]=nil slots-=1
            printed+=1
            print("[syncFight] weapon="..a.weapon.." reported="..a.damage.." hpBefore="..a.hp..
                " hpAfter="..metric(p.health).." armourBefore="..a.armour.." armourAfter="..metric(p.armour)..
                " ragdollReported="..a.ragdoll.." overlap="..tostring(a.overlap==true)..
                " nearDeny="..(a.reason or "-").." afterMs="..math.round(1000*(t-a.t))..
                " lowestHp="..metric(a.low).." lowestArmour="..metric(a.lowArmour))
        end
    end
end)
on("impact",function(from,hit)
    if type(hit)=="table" and type(hit.target)=="table" then
        observe(from,hit.target.player,hit)
        matchAction(from,hit)
    end
    local r=round
    if not r or not r.roles[from] or type(hit)~="table" then return nil end
    local to=type(hit.target)=="table" and hit.target.player
    if not r.roles[to] then return nil end
    r.hits+=1
    if r.hits<=80 then
        print(tag(r).." event=impact from=P"..r.roles[from].." to=P"..r.roles[to].." kind="..
            (if kinds[hit.kind] then hit.kind else "other").." bare="..tostring(hit.weapon==0x5595784f).." weaponUnknown="..tostring(hit.weapon==0 or hit.weapon==nil)..
            " reportedDamage="..(if integer(hit.damage,0,10000) then tostring(hit.damage) else "-"))
    else r.omitted+=1 end
    return nil
end)
local reasons={passive_sender=true,passive_target=true,xel_state=true,xel_unknown=true,xel_inventory=true}
-- Anonymous counters only. No roles, positions or event payloads outside a trace.
local rejected={}
local objectDenials={xel_state=0,xel_unknown=0,xel_inventory=0}
local previousAction=""
local function flushRejected()
    local state=actionStatus()
    if state~=previousAction then print(state) previousAction=state end
    if counts.melee+counts.left+printed>0 then
        print("[syncFight] melee="..counts.melee.." samples="..printed.." overlap="..counts.overlap..
            " unavailable="..counts.unreadable.." disconnected="..counts.left.." limited="..counts.limited.." pending="..slots)
    end
    for k in counts do counts[k]=0 end
    printed=0
    for reason,total in rejected do
        print("[syncReject] reason="..reason.." count="..total)
    end
    rejected={}
end
set_interval(60000,flushRejected)
on("resource_stopping",flushRejected)
on("lrp:syncDeny",function(from,target,reason)
    if type(reason)~="string" or not reasons[reason] or not integer(from,1,4294967295) then return end
    -- XEL passes hit.target.player, which is nil for a shared object. Keep
    -- those denials separate from player hits and never infer the object type.
    if target==nil and objectDenials[reason]~=nil then
        objectDenials[reason]=math.min(1000000000,objectDenials[reason]+1)
        local key="object_"..reason
        rejected[key]=math.min(1000000,(rejected[key] or 0)+1)
        return
    end
    if not integer(target,1,4294967295) or from==target then return end
    rejected[reason]=math.min(1000000,(rejected[reason] or 0)+1)
    if player(target) then
        local t=now()
        recentDeny[target]={from=from,at=t,reason=reason}
        local a=pending[target]
        if a and a.from==from and t-a.t<=0.05 then a.reason=reason end
    end
    local r=round
    if r and r.roles[from] and r.roles[target] and reasons[reason] then
        r.denies+=1
        if r.denies<=80 then
            print(tag(r).." event=deny from=P"..r.roles[from].." to=P"..r.roles[target].." reason="..reason)
        else r.omitted+=1 end
    end
end)
on("player_left",function(p)
    for target,a in pending do
        if target==p.id or a.from==p.id then pending[target]=nil slots-=1 counts.left+=1 end
    end
    for target,d in recentDeny do if target==p.id or d.from==p.id then recentDeny[target]=nil end end
    local r=round
    caps[p.id]=nil helloAt[p.id]=nil waiting[p.id]=nil
    if r and (r.roles[p.id] or r.owner==p.id) then finish(r,"left") end
end)
-- Street plates live on the shared vehicle. No client chooses a plate or an ID.
-- Existing fleet, private, service and world-car data has priority.
local streetStatus
do
    local available=type(object)=="function" and type(objects)=="function"
        and type(entity_data)=="table" and type(entity_data.get)=="function" and type(entity_data.set)=="function"
    local queued,owned,used={},{},{}
    local waitingCount,liveCount,total,errors,capped,checked=0,0,0,0,0,0
    local chars="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    local function glyph(x)
        local i=x%36+1
        return chars:sub(i,i)
    end
    -- Digit, letter and four alphanumeric glyphs, outside XEL's AAA 000 pattern.
    -- Positions 4 and 5 are reserved for the state emblem on the car.
    local function plate(id,offset)
        local span=10*26*36^4
        local n=((id%span)*104729+17341+offset)%span
        local a,b=math.floor(n/36^4),math.floor(n/36^3)
        return tostring(math.floor(a/26))..string.char(65+a%26)..glyph(b).."  "..
            glyph(math.floor(n/1296))..glyph(math.floor(n/36))..glyph(n)
    end
    local function candidate(o)
        return type(o)=="table" and integer(o.id,1,4294967295) and o.zone==0
            and o.kind=="vehicle" and o.ambient==true and o.parked==true and o.world==false
            and o.driving==false and o.riders==0 and o.fuel==nil and type(o.occupants)=="table"
            and next(o.occupants)==nil and type(o.model)=="string" and #o.model==16
    end
    local function forget(id)
        if queued[id] then queued[id]=nil waitingCount-=1 end
        if owned[id] then used[owned[id]]=nil owned[id]=nil liveCount-=1 end
    end
    local function enqueue(o)
        if not candidate(o) or queued[o.id] or owned[o.id] then return end
        if waitingCount>=512 or liveCount>=512 then capped+=1 return end
        queued[o.id]={model=o.model,at=now()+3.5}
        waitingCount+=1
    end
    local function assign(id,model)
        local o=object(id)
        if not candidate(o) or o.id~=id or o.model~=model then return end
        local data=entity_data.get(id)
        -- Wait for the ordinary XEL street lock. Yield to every other resource.
        if type(data)~="table" or data.locked~=true or data.trunk_locked==false then return end
        for key in data do
            if key~="locked" and key~="trunk_locked" then return end
        end
        for offset=0,15 do
            local label=plate(id,offset)
            if used[label] then continue end
            if entity_data.set(id,"plate",label) then
                owned[id]=label used[label]=id liveCount+=1 total+=1
            else errors+=1 end
            return
        end
        capped+=1
    end
    streetStatus=function()
        return "[syncPlates] available="..tostring(available).." pending="..waitingCount..
            " active="..liveCount.." assigned="..total.." checked="..checked.." errors="..errors.." capped="..capped
    end
    if available then
        on("object_created",enqueue)
        on("object_removed",function(id) forget(id) end)
        local initial=true
        set_interval(500,function()
            if initial then
                initial=false
                local ok,list=pcall(objects)
                if ok and type(list)=="table" then
                    for _,o in list do enqueue(o) end
                else errors+=1 end
            end
            if waitingCount==0 then return end
            local t,budget=now(),8
            for id,q in queued do
                if t<q.at then continue end
                queued[id]=nil waitingCount-=1
                if liveCount>=512 then capped+=1 continue end
                checked+=1
                if not pcall(assign,id,q.model) then errors+=1 end
                budget-=1
                if budget==0 then break end
            end
        end)
        on("resource_stopping",function()
            for id,label in owned do
                pcall(function()
                    if entity_data.get(id,"plate")==label then entity_data.set(id,"plate",nil) end
                end)
            end
        end)
    end
    print(streetStatus())
end
-- Paired vehicle observations are diagnostics only. Never trust a client
-- report for payments, ownership, repairs, or damage to a second vehicle.
local partStatus
do
    local bySeat,last,pairsByPassenger={},{},{}
    local total,windows,doors,body,settled=0,0,0,0,0
    partStatus=function()
        return "[syncParts] pairs="..total.." windows="..windows.." doors="..doors..
            " body="..body.." converged="..settled
    end
    local function reset(id)
        bySeat[id]=nil pairsByPassenger[id]=nil
        for passenger,p in pairsByPassenger do
            if p.driver==id then pairsByPassenger[passenger]=nil end
        end
    end
    on("player_left",function(p) reset(p.id) last[p.id]=nil end)
    on("player_car",function(p) reset(p.id) end)
    on("object_removed",function(id,kind)
        if kind and kind~="vehicle" then return end
        if not next(bySeat) then return end
        for src,s in bySeat do if s.id==id then reset(src) end end
    end)
    on("car_owner_changed",function(id)
        view.handoffs+=1
        for src,s in bySeat do if s.id==id then reset(src) end end
    end)
    local function compare(d,r,t)
        if d.id~=r.id or d.zone~=r.zone or math.abs(d.at-r.at)>1.25 then return end
        local prev=pairsByPassenger[r.src]
        if prev and (prev.id~=r.id or prev.driver~=d.src or t-prev.t>5) then prev=nil end
        if prev and (d.at<=prev.d or r.at<=prev.r) then return end
        local bits=bit32.bxor(d.parts,r.parts)
        local low=bit32.band(bits,255)
        local high=bit32.band(bits,65280)
        local delta=math.abs(d.body-r.body)
        total+=1
        view.pairs+=1
        local v={id=r.id,driver=d.src,r=r.at,d=d.at,t=t,low=low,high=high,body=delta>=8}
        if d.glass and r.glass then
            v.glass=bit32.bxor(d.glass,r.glass)
            view.glass+=1
        end
        if prev and t-prev.t>=0.7 then
            -- Only a persistent disagreement on the same bit counts. A missing
            -- window read as broken by both copies cancels out in the XOR.
            if bit32.band(prev.low,low)~=0 then windows+=1 end
            if v.glass and prev.glass and bit32.band(v.glass,prev.glass)~=0 then view.bits+=1 end
            if bit32.band(prev.high,high)~=0 then doors+=1 view.doors+=1 end
            if prev.body and v.body then body+=1 view.body+=1 end
            if (prev.low+prev.high>0 or prev.body) and bits==0 and not v.body then settled+=1 view.settled+=1 end
        end
        pairsByPassenger[r.src]=v
    end
    net.on("lrp:sync:parts",function(src,id,bits,hp,glass)
        if not integer(src,1,4294967295) or not integer(id,1,4294967295)
            or not integer(bits,0,65535) or not integer(hp,0,100) then return end
        local t=now()
        if last[src] and t-last[src]<0.7 then return end
        local p=player(src)
        if not p then return end
        last[src]=t
        local seat=p.car
        if type(seat)~="table" or seat.object~=id or type(seat.driver)~="boolean" then reset(src) return end
        local v={id=id,src=src,driver=seat.driver,zone=p.zone,parts=bits,body=hp,at=t}
        if integer(glass,0,255) then v.glass=glass end
        bySeat[src]=v
        for other,s in bySeat do
            if t-s.at>5 then reset(other) continue end
            if s.id~=id or s.driver==v.driver then continue end
            local peer=player(other)
            if not peer or type(peer.car)~="table" or peer.car.object~=id or peer.car.driver~=s.driver or peer.zone~=v.zone then
                reset(other) continue
            end
            if v.driver then compare(v,s,t) else compare(s,v,t) end
        end
    end)
    local reported=0
    set_interval(30000,function()
        if total~=reported then print(partStatus()) reported=total end
    end)
end
register_command("sync",function(src,args)
    if src~=0 and not is_admin(src) then return end
    local op=args[1]
    local r=round
    if op=="status" then
        local n,online=0,0
        for _,p in players() do
            online+=1
            if caps[p.id]~=nil then n+=1 end
        end
        say(src,"[syncClient] v=170 ready="..n.." online="..online.." capturing="..tostring(r~=nil))
        say(src,streetStatus())
        say(src,viewStatus(0))
        say(src,apiStatus(0))
        say(src,actionStatus())
        say(src,"[syncObject] state="..objectDenials.xel_state.." unknownWeapon="..objectDenials.xel_unknown..
            " inventory="..objectDenials.xel_inventory)
        return say(src,partStatus())
    end
    if op=="probe" and src==0 then
        waiting={}
        challenge+=1
        untilAt=now()+8
        for _,p in players() do
            waiting[p.id]=true
            net.emit(p.id,"lrp:sync:probe",challenge)
        end
        return
    end
    if op=="stop" then
        if r then finish(r,"cancelled") end
        return
    end
    if op=="mark" and r then
        if r.full then return say(src,"Automatic recording lasts "..r.duration.." s.") end
        if now()-r.t>39 then return say(src,"Too late to capture the full window. Start a new test.") end
        mark(r)
        return say(src,"Recording continues for up to 5 seconds after the marker.")
    end
    if (op~="start" and op~="watch" and op~="watch40") or (#args~=3 and #args~=4) then return say(src,"/sync start ID1 ID2 [ID3] | watch or watch40 ID1 ID2 [ID3] | mark | stop | status | /synctraffic [on|off]") end
    if r then return say(src,"A test is already running.") end
    serial+=1
    r={t=now(),rx={},full=op~="start",duration=op=="watch40" and 40 or 30,key=tostring(os.time()).."-"..serial,ids={},roles={},cars={},seq=0,
        rows={},head=0,n=0,hits=0,denies=0,omitted=0,owner=src}
    for i=2,#args do
        local id=tonumber(args[i])
        if not id or not (id>=1 and id<=4294967295) or id%1~=0 or r.roles[id] or not player(id) then
            return say(src,"Enter a different ID for each connected tester.")
        end
        table.insert(r.ids,id)
        r.roles[id]=i-1
    end
    for _,id in r.ids do
        r.rx[id]={at=now(),credit=8,count=0,seq=0,ms=-1,aim=0,melee=0,bones=0,remote=0,readable=0,skipped=0,noAim=0,badAim=0,free=0,otherAim=0,
            pairs=0,missing=0,invalid=0,body=0,bodyGap=0,hands=0,handGap=0,nonFree=0,nonFreeMissing=0}
    end
    round=r
    r.timer=set_interval(100,function() sample(r) end)
    local w=world and world.get and world.get() or {}
    print(tag(r).." start="..#r.ids.." hour="..number(w.hour).." minute="..number(w.minute)..
        " pace="..number(w.minute_ms).." weather="..tostring(w.weather or "-"))
    for i,id in r.ids do
        notice(id,"Sync test "..r.key..(r.full and " · "..r.duration.." s" or " · up to 45 s"))
        net.emit(id,"lrp:sync:begin",r.key,id,r.ids[i==1 and 2 or 1])
    end
    if r.full then return say(src,"Automatic recording started.") end
    say(src,"After 10–39 seconds, use /sync mark to flag the event.")
end)
on("resource_stopping",function() if round then finish(round,"shutdown") end end)
