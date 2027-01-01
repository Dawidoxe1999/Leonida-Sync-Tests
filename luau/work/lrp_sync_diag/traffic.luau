-- Count real-time engine reports, one vote per observer, car and interval.
-- No pose writes or ownership changes. Only a verified, unseen disposable
-- ambient driver can be retired. World cars and vehicle objects are excluded.
local baseline, relief = 0.30, 0.24
local reports, bursts, high, quiet, windows, active, enabled = {},{},0,0,0,false,true
local lastChange = -1e6
-- One previous 20 s window only. No raw object or player IDs in summaries.
local previous,wasJoint,lookups,skipped={},false,0,0
local gaps,leaps,cleared,fast={},0,0,0
local watched,confirmed={},{}
local sampled,links=0,0
local resetNear,dropNear,clearViews
local function read()
    if type(world)~="table" or type(world.get)~="function" then return nil end
    local ok,w=pcall(world.get)
    return ok and type(w)=="table" and tonumber(w.traffic) or nil
end
local function near(v,w) return v and math.abs(v-w)<0.001 end
local function reset()
    reports={} bursts={} high=0 quiet=0
    previous={} wasJoint=false lookups=0 skipped=0 gaps={} leaps=0 cleared=0
    watched={} confirmed={} sampled=0
    if resetNear then resetNear() end
    if clearViews then clearViews() end
end
local function apply(lower,why)
    if active==lower then return true end
    local current=read()
    if not near(current,active and relief or baseline) then
        if active then enabled=false active=false print("[syncTraffic] external change, yielding") end
        return false
    end
    local target=lower and relief or baseline
    local ok,out=pcall(world.set_traffic,target)
    if not ok or out==false then
        print("[syncTraffic] refused "..why)
        return false
    end
    active=lower
    lastChange=now()
    print("[syncTraffic] density="..target.." reason="..why)
    return true
end
local function eligible(id)
    local p=player(id)
    if p and p.zone==0 and p.pos and p.pos.x and p.pos.y then return p end
end
local function verify(id,p,car,src)
    if type(object)~="function" or lookups>=384 then skipped+=1 return nil end
    lookups+=1
    local ok,o=pcall(object,tonumber(car))
    if not ok or type(o)~="table" or o.id~=tonumber(car) or o.zone~=0 or o.ambient~=true
        or o.world~=false or o.riders~=0 or type(o.occupants)~="table" or next(o.occupants)
        or type(o.owner)~="number" or o.owner<=0 or o.owner==id or not eligible(o.owner)
        or type(o.quiet)~="number" or not (o.quiet>=0 and o.quiet<=2) then return nil end
    -- ambient_shared can be tagged parked even as its replica moves. Never touch the vehicle.
    if src=="ambient_shared" then
        if o.kind~="vehicle" or o.parked~=true then return nil end
    elseif o.kind~="ped" or o.driving~=true then return nil end
    local a,b=o.pos,p.pos
    if not a or type(a.x)~="number" or type(a.y)~="number" or type(a.z)~="number"
        or type(b.x)~="number" or type(b.y)~="number" or type(b.z)~="number" then return nil end
    local x,y,z=a.x-b.x,a.y-b.y,a.z-b.z
    -- An overpass can be within a few horizontal metres. Don't use another
    -- deck's traffic for this observer's pressure calculation.
    if x*x+y*y+z*z<=160*160 and math.abs(z)<6 then return o.owner,o end
end
-- Registration is a relay observation, not an on-screen spawn. Only inspect new
-- shared street objects close to another player. Skip startup, interiors on
-- another level, reactivation, handoffs, unclassified drivers and occupied cars.
local pending,pendingN,peers,peersAt={},0,{},-1e6
local recent,signals,holds={},{},{}
local nearCounts={foot=0,close=0,car=0,driver=0,steps=0,sent=0,ack=0,drop=0,pressure=0,footSteps=0,footJumps=0}
local readyAt=now()+5
local function closeTo(a,b,r,z)
    if not a or not b or type(a.x)~="number" or type(a.y)~="number" or type(a.z)~="number"
        or type(b.x)~="number" or type(b.y)~="number" or type(b.z)~="number" then return false end
    local x,y=a.x-b.x,a.y-b.y
    return x*x+y*y<=r*r and math.abs(a.z-b.z)<=z
end
local function streetObject(o)
    return type(o)=="table" and type(o.id)=="number" and o.id>0 and o.zone==0
        and type(o.owner)=="number" and o.owner>0 and o.owner==o.first_owner
        and o.ambient==true and o.world==false and not o.unparked and o.fuel==nil
        and (o.kind=="ped" or (o.kind=="vehicle" and o.parked==true))
        and o.riders==0 and type(o.occupants)=="table" and not next(o.occupants)
        and type(o.model)=="string" and #o.model==16
end
local function livePeer(p)
    return p and p.zone==0 and p.pos and (not p.health or p.health>0)
end
local function sameStreet(owner,id)
    local a,b=player(owner),player(id)
    return owner~=id and livePeer(a) and livePeer(b) and closeTo(a.pos,b.pos,65,4)
end
local function discard(id)
    if pending[id] then pending[id]=nil pendingN-=1 end
end
resetNear=function()
    pending={} pendingN=0 peers={} peersAt=-1e6 recent={} signals={} holds={}
end
dropNear=function(id)
    holds[id]=nil peersAt=-1e6
    for k,q in pending do if q.owner==id or q.peer==id then discard(k) end end
    for _,rows in {recent,signals} do
        for k,r in rows do if r.owner==id or r.peer==id then rows[k]=nil end end
    end
end
on("object_removed",function(id)
    discard(id)
    watched[tostring(id)]=nil confirmed[tostring(id)]=nil
end)
on("object_created",function(o)
    if not enabled or not streetObject(o) or pending[o.id] or recent[o.id] then return end
    local t=now()
    if t<readyAt then return end
    if pendingN>=24 then nearCounts.drop+=1 return end
    if t-peersAt>=0.25 then peers=players() peersAt=t end
    local peer,dist=nil,18*18
    for _,p in peers do
        if p.id~=o.owner and livePeer(p) and closeTo(o.pos,p.pos,18,3) then
            local d=(o.pos.x-p.pos.x)^2+(o.pos.y-p.pos.y)^2
            if d<=dist then peer,dist=p.id,d end
        end
    end
    if not peer then return end
    pendingN+=1
    pending[o.id]={at=t,owner=o.owner,peer=peer,kind=o.kind,model=o.model,pos=o.pos,dist=dist,
        stamp=if o.driving==false and type(o.quiet)=="number" and o.quiet>=0 and o.quiet<=0.4 then t-o.quiet else nil}
end)
net.on("lrp:sync:footHeld",function(id)
    local h=holds[id]
    if h and not h.ack and now()-h.at<=3 then h.ack=true nearCounts.ack+=1 end
end)
local function prune(rows,t,age,cap)
    local n,first,index=0,t+1,nil
    for k,r in rows do
        if t-r.at>age then rows[k]=nil
        else
            n+=1
            if r.at<first then first,index=r.at,k end
        end
    end
    if n>=cap and index then rows[index]=nil end
end
-- This does not rely on two clients reporting the same stalled replica.
-- Require independent motion from its owner, several different cars, and
-- either persistent corrections or a cluster of close relay admissions.
local function pressure(t,owner,peer)
    if active or t-lastChange<120 or not sameStreet(owner,peer) then return end
    local moving,bad,admitted,first,last,visible=0,0,0,t,0,0
    for _,s in signals do
        if s.owner==owner and s.peer==peer and t-s.at<=60 then
            if s.motion then moving+=1 end
            if s.motion and s.visible and t-s.visible<=15 then visible+=1 end
            if s.persistent then bad+=1 end
            first=math.min(first,s.at) last=math.max(last,s.at)
        end
    end
    for _,s in recent do
        if s.road and s.owner==owner and s.peer==peer and t-s.at<=12 then admitted+=1 end
    end
    local repeated=last-first>=3 and ((moving>=3 and bad>=1) or (moving>=2 and bad>=2))
    local cluster=admitted>=3 and moving>=1 and t-last<=8
    local inView=visible>=2 and bad>=1 and last-first>=2
    if (repeated or cluster or inView) and apply(true,if cluster then "near_traffic" elseif inView then "visible_stalls" else "persistent_motion") then
        quiet=0 nearCounts.pressure+=1 signals={}
    end
end
local function signal(car,owner,id,motion,persistent)
    if active then return end
    local t=now()
    local row=signals[car]
    if not row or row.owner~=owner or row.peer~=id or t-row.at>60 then
        prune(signals,t,60,64)
        row={at=t,owner=owner,peer=id}
        signals[car]=row
    end
    row.motion=row.motion or motion
    row.persistent=row.persistent or persistent
    pressure(t,owner,id)
end
-- Per-interval counters, never player or vehicle labels in the monitor.
local roadKeys={"asked","timeout","invalid","unavailable","unbound","shared","driver","near","frame","foot","footFrame","same","level","far","stuck","maxDm","relief","holds","skipped"}
local road={}
for _,k in roadKeys do road[k]=0 end
local function roadStatus(period)
    local s="[syncRoad] period="..period.." density="..math.round(100*(read() or 0))
    for _,k in roadKeys do
        s..=" "..k.."="..road[k]
        if period>0 then road[k]=0 end
    end
    return s
end
local tickets,serial,budget={},0,0
local replica,checks={},{}
local lifecycle,lastSweep={},-1e6
local function knownDriver(o)
    local q=lifecycle[o.id]
    return q and q.owner==o.owner and q.model==o.model and now()-q.at>=3 and now()-q.at<=100
end
on("object_created",function(o)
    if not o or not o.id then return end
    lifecycle[o.id]=nil
    if not enabled or not streetObject(o) or o.kind~="ped" then return end
    local t=now()
    if t-lastSweep>=15 then
        lastSweep=t
        for id,q in lifecycle do if t-q.at>100 then lifecycle[id]=nil end end
    end
    lifecycle[o.id]={at=t,model=o.model,owner=o.owner}
end)
local rep={retry=0,repeatGap=0,clear=0,checks=0,confirmed=0,retired=0,refused=0}
local function replicaStatus()
    local s="[syncReplica]"
    for _,k in {"retry","repeatGap","clear","checks","confirmed","retired","refused"} do s..=" "..k.."="..rep[k] end
    return s
end
clearViews=function() tickets={} replica={} checks={} lifecycle={} end
local function cancel(k)
    local car=tostring(k)
    lifecycle[k]=nil
    replica[k]=nil
    for peer,q in checks do if q.id==k then checks[peer]=nil end end
    signals[car]=nil watched[car]=nil confirmed[car]=nil
    discard(k) recent[k]=nil
    for peer,q in tickets do if q.id==k then tickets[peer]=nil end end
    for _,set in {reports,previous} do
        for _,r in set do
            r.ids[car]=nil r.owners[car]=nil r.jumps[car]=nil r.resolved[car]=nil
            r.seen[car]=nil r.sources[car]=nil
        end
    end
end
on("car_owner_changed",cancel)
on("object_removed",function(k)
    cancel(k)
    for peer,q in tickets do if q.id==k then tickets[peer]=nil end end
end)
on("player_left",function(p)
    tickets[p.id]=nil
    for k,q in lifecycle do if q.owner==p.id then lifecycle[k]=nil end end
    for k,q in replica do if q.owner==p.id or q.peer==p.id then replica[k]=nil end end
    for id,q in checks do if q.owner==p.id or q.peer==p.id then checks[id]=nil end end
    for peer,q in tickets do if q.owner==p.id then tickets[peer]=nil end end
end)
local function requestView(o,peer,kind,near,moving,retry)
    if not enabled or not sameStreet(o.owner,peer) or type(o.quiet)~="number" or o.quiet>0.5
        or not streetObject(o) then return end
    local t=now()
    local old=tickets[peer]
    if budget>=48 or (old and t-old.at<1) then road.skipped+=1 return end
    if old and not old.used then road.timeout+=1 end
    budget+=1 serial+=1
    local q={at=t,id=o.id,key=serial,peer=peer,owner=o.owner,model=o.model,pos=o.pos,kind=kind,near=near,moving=moving,retry=retry}
    tickets[peer]=q
    local ok,res=pcall(net.emit,peer,"lrp:sync:view",serial,o.id,kind,o.owner,o.pos.x,o.pos.y,o.pos.z)
    if ok and res~=false then road.asked+=1 else tickets[peer]=nil road.invalid+=1 end
end
local function validInt(x,bound)
    return type(x)=="number" and x%1==0 and math.abs(x)<=bound
end
-- One observer gets a short lease on a second look, never on control of the
-- object. Only motion independently measured on the server can start it.
local lastRetire,lateCount=-1e6,0
local function liveDriver(r)
    local ok,o=pcall(object,r.id)
    if not ok or not streetObject(o) or not knownDriver(o) or o.kind~="ped" or o.driving~=true or o.id~=r.id
        or o.owner~=r.owner or o.model~=r.model or not sameStreet(r.owner,r.peer)
        or type(o.quiet)~="number" or not (o.quiet>=0 and o.quiet<=0.30) then return nil end
    return o
end
-- Retire only a disposable street driver, after both peers checked both
-- positions outside their picture. Never pass a vehicle id to remove_object.
local function isolated(r,o)
    if type(players)~="function" or not closeTo(o.pos,r.pos,12,2) then return false end
    local found=0
    for _,p in players() do
        if p.zone~=0 then continue end
        if not p.pos or not closeTo(p.pos,p.pos,1,1) then return false end
        local involved=p.id==r.peer or p.id==r.owner
        local radius=if involved then 34 else 180
        if closeTo(p.pos,o.pos,radius,10000) or closeTo(p.pos,r.copy,radius,10000) then return false end
        if involved then
            if p.car~=false or not p.health or p.health<=0 then return false end
            found+=1
        end
    end
    return found==2
end
local function confirmDriver(r,t)
    if r.kind~=2 or t-lastRetire<45 or lateCount>=4 or type(remove_object)~="function"
        or checks[r.peer] or checks[r.owner] then return end
    local o=liveDriver(r)
    if not o or not isolated(r,o) then return end
    serial+=1 lateCount+=1
    r.key=serial r.sent=t
    checks[r.peer]=r checks[r.owner]=r
    rep.checks+=1
    for _,pid in {r.peer,r.owner} do
        pcall(net.emit,pid,"lrp:sync:outside",r.key,r.id,r.owner,r.model,r.pos.x,r.pos.y,r.pos.z,r.copy.x,r.copy.y,r.copy.z)
    end
end
local function closeCheck(r)
    if checks[r.peer]==r then checks[r.peer]=nil end
    if checks[r.owner]==r then checks[r.owner]=nil end
end
net.on("lrp:sync:outsideSeen",function(src,key,ok)
    local r=checks[src]
    if not r or key~=r.key or not enabled or (src~=r.owner and src~=r.peer) then return end
    local t=now()
    if ok~=true or t-r.sent>0.28 then closeCheck(r) return end
    if src==r.owner then r.a=true else r.b=true end
    if not (r.a and r.b) then return end
    closeCheck(r)
    if t-lastRetire<45 then return end
    local o=liveDriver(r)
    if not o or not isolated(r,o) or not closeTo(o.pos,r.pos,6,1.8)
        or not near(read(),active and relief or baseline) then return end
    lastRetire=t rep.confirmed+=1
    local called,removed=pcall(remove_object,r.id)
    if called and removed==true then rep.retired+=1 cancel(r.id) else rep.refused+=1 end
    print(replicaStatus())
end)
local function assess(q,o,pos,speed,gap,t)
    if q.kind==0 or not (q.moving or q.retry) then return end
    local r=replica[o.id]
    if q.retry and r~=q.retry then return end
    if not q.retry and r then return end
    local p=player(q.peer)
    if gap<12 or speed>=10 or not p or not closeTo(pos,p.pos,80,4) then
        if q.retry then replica[o.id]=nil rep.clear+=1 end
        return
    end
    if not q.retry then
        local n=0 for _ in replica do n+=1 end
        if n>=8 then return end
        replica[o.id]={at=t,id=o.id,owner=o.owner,model=o.model,kind=q.kind,peer=q.peer,pos=o.pos,copy=pos}
        return
    end
    replica[o.id]=nil
    if t-r.at<0.9 or t-r.at>3.5 or r.peer~=q.peer or r.owner~=o.owner or r.model~=o.model
        or not closeTo(pos,r.copy,1.25,1.2) or not closeTo(o.pos,r.pos,55*(t-r.at),3)
        or closeTo(o.pos,r.pos,6,4) then return end
    rep.repeatGap+=1
    -- Two separate cars with independent moving sources may relieve new traffic.
    -- A single client's repeat cannot lower the density on its own.
    if not active and t-lastChange>=120 then
        for key,s in signals do
            if key~=tostring(o.id) and s.owner==q.owner and s.peer==q.peer and s.motion and s.verifiedAt
                and t-s.verifiedAt<=25 and t-s.verifiedAt>=1 and apply(true,"confirmed_copies") then
                quiet=0 nearCounts.pressure+=1 signals={} break
            end
        end
    end
    local s=signals[tostring(o.id)]
    if s and s.peer==q.peer and s.owner==q.owner and s.motion then s.verifiedAt=t end
    if q.kind==2 and gap>=24 and r.again and t-r.again<=3 then
        r.copy=pos r.pos=o.pos
        confirmDriver(r,t)
    end
end
local function repeatViews(t)
    for _,r in checks do if t-r.sent>0.28 then closeCheck(r) end end
    for id,r in replica do
        if not enabled or t-r.at>(r.sentAt and 2.6 or 1.95) then replica[id]=nil continue end
        if r.sentAt or t-r.at<1.10 or (tickets[r.peer] and t-tickets[r.peer].at<1) then continue end
        local ok,o=pcall(object,id)
        if not ok or not streetObject(o) or o.id~=id or o.owner~=r.owner or o.model~=r.model
            or not sameStreet(r.owner,r.peer) or (r.kind==2 and o.driving~=true)
            or (r.kind==1 and o.kind~="vehicle") then replica[id]=nil continue end
        if type(o.quiet)~="number" or o.quiet>0.35 or budget>=48 then continue end
        r.sentAt=t rep.retry+=1
        requestView(o,r.peer,r.kind,false,false,r)
    end
end
net.on("lrp:sync:seen",function(peer,key,code,frame,x,y,z,speed)
    local q=tickets[peer]
    if not enabled or not q or q.used or q.key~=key then return end
    local t=now()
    q.used=true
    if t-q.at>0.6 then road.timeout+=1 return end
    if not validInt(code,2) or code< -1 or not validInt(frame,1) or not sameStreet(q.owner,peer)
        or (q.kind==0)~=(code==0) then road.invalid+=1 return end
    local ok,o=pcall(object,q.id)
    if not ok or not streetObject(o) or o.id~=q.id or o.model~=q.model or o.owner~=q.owner
        or type(o.quiet)~="number" or not (o.quiet>=0 and o.quiet<=0.6)
        or not closeTo(q.pos,o.pos,40,4) or (q.kind==1 and o.kind~="vehicle")
        or (q.kind~=1 and (o.kind~="ped" or o.driving~=(q.kind==2))) then road.invalid+=1 return end
    if code==-1 then road.unavailable+=1 return end
    if code==1 then road.unbound+=1 return end
    if code==0 then
        road.foot+=1
        if frame==1 then road.footFrame+=1 end
        return
    end
    if not validInt(x,1000000) or not validInt(y,1000000) or not validInt(z,1000000)
        or not validInt(speed,1500) or speed<0 then road.invalid+=1 return end
    local a,b=q.pos,o.pos
    x/=10 y/=10 z/=10
    local dx,dy=b.x-a.x,b.y-a.y
    local u=math.clamp(((x-a.x)*dx+(y-a.y)*dy)/math.max(0.001,dx*dx+dy*dy),0,1)
    local gap=math.sqrt((x-a.x-u*dx)^2+(y-a.y-u*dy)^2)
    if gap>250 or math.abs(z-a.z)>45 then road.invalid+=1 return end
    if q.kind==1 then road.shared+=1 else road.driver+=1 end
    if math.abs(z-a.z-u*(b.z-a.z))>=4 then road.level+=1 return end
    road.same+=1
    road.maxDm=math.max(road.maxDm,math.round(gap*10))
    if gap>=12 then road.far+=1 end
    local p=player(peer)
    local localPos={x=x,y=y,z=z}
    assess(q,o,localPos,speed,gap,t)
    if q.near and closeTo(localPos,p.pos,18,3) then
        road.near+=1
        if frame==1 then road.frame+=1 end
    end
    -- A single claim cannot trigger relief. Confirm the source's motion on the
    -- server, require two distinct visible stalls and a large recovery.
    if q.moving and gap>=12 and speed<10 and frame==1 and closeTo(localPos,p.pos,80,4) then
        local row=signals[tostring(q.id)]
        if not row or not row.motion or row.owner~=q.owner or row.peer~=peer or t-row.at>15 then return end
        row.visible=t road.stuck+=1
        pressure(t,q.owner,peer)
    end
end)
-- Passive diagnostics only. A gap in sequence numbers may be intentional
-- thinning. Sample the sender/peer separation at receipt, not a radio path.
local rangeKeys={"nearN","nearGot","nearGap","midN","midGot","midGap","farN","farGot","farGap","capped","during"}
local ranges,seenRange,popLast,pop={}, {}, {}, {}
local popKeys={"samples","close","shown","waitTwo","lostNear","gone","offTarget","scored","capped"}
for _,k in rangeKeys do ranges[k]=0 end
for _,k in popKeys do pop[k]=0 end
local function intervalLine(tag,period,keys,b)
    local l=tag.." period="..period
    for _,k in keys do
        l..=" "..k.."="..b[k]
        if period>0 then b[k]=0 end
    end
    return l
end
local function distanceReport(id,line)
    local other,got,lost=line:match("^peer=(%d+) frames=%d+ frame_max_ms=%d+ got=(%d+) lost=(%d+) ")
    if not other then return end
    other,got,lost=tonumber(other),tonumber(got),tonumber(lost)
    if other==id or other<1 or other>4294967295 or got>1000 or lost>1000 then return end
    local src=seenRange[id]
    if not src then src={n=0} seenRange[id]=src end
    if src.n>=64 or (src[other] and now()-src[other]<5) then ranges.capped+=1 return end
    src.n+=1 src[other]=now()
    local a,b=player(id),player(other)
    if not livePeer(a) or not livePeer(b) or not closeTo(a.pos,b.pos,100000,100000) then return end
    local d=(a.pos.x-b.pos.x)^2+(a.pos.y-b.pos.y)^2+(a.pos.z-b.pos.z)^2
    local band=if d<=60^2 then "near" elseif d<=150^2 then "mid" else "far"
    ranges[band.."N"]+=1 ranges[band.."Got"]+=got ranges[band.."Gap"]+=lost
end
-- The standard STATS logger filters commas. Decode only the fixed shape
-- used by the engine's traffic_pop event. No raw fields or client IDs.
local function bins(s,n)
    if not s or #s>n*4 then return nil end
    local a=string.split(s,",")
    if #a~=n then return nil end
    local sum=0
    for i,x in a do
        if not x:match("^%d%d?%d?$") then return nil end
        a[i]=tonumber(x) sum+=a[i]
    end
    if sum>512 then return nil end
    return a,sum
end
local function populationReport(id,line)
    if popLast[id] and now()-popLast[id]<8 then return end
    local show,wait,why,lost,age,ends,snap,cap=line:gsub(" skipped=%d+$",""):match(
        "^ev=traffic_pop show=([%d,]+) wait=([%d,]+) why=([%d,]+) lost=([%d,]+) age=([%d,]+) end=([%d,]+) snap=([%d,]+) cap=([01])$")
    if not show then return end
    local s,shown=bins(show,5)
    local w,wSum=bins(wait,4)
    local _,causes=bins(why,6)
    local l,gone=bins(lost,5)
    local _,ages=bins(age,4)
    local _,reasons=bins(ends,3)
    local a=bins(snap,4)
    if not s or not l or not a or wSum~=shown or causes~=shown or ages~=gone or reasons~=gone then return end
    popLast[id]=now()
    pop.samples+=1 pop.close+=s[1] pop.shown+=shown pop.waitTwo+=w[3]+w[4]
    pop.lostNear+=l[1] pop.gone+=gone pop.offTarget+=a[2] pop.scored+=a[2]+a[3]
    pop.capped+=tonumber(cap)
end
on("player_left",function(p)
    popLast[p.id]=nil seenRange[p.id]=nil
    for _,r in seenRange do r[p.id]=nil end
end)
local lastPressure,lastHold,lastDrop=0,0,0
local previousRep=""
set_interval(15000,function()
    local status=replicaStatus()
    if status~=previousRep then print(status) previousRep=status end
    lateCount=0
    print(intervalLine("[syncRange]",15,rangeKeys,ranges))
    if pop.samples>0 then print(intervalLine("[syncPop]",15,popKeys,pop)) end
    seenRange={}
    for peer,q in tickets do
        if now()-q.at>1 then
            if not q.used then road.timeout+=1 end
            tickets[peer]=nil
        end
    end
    budget=0
    road.relief=nearCounts.pressure-lastPressure road.holds=nearCounts.ack-lastHold
    road.skipped+=nearCounts.drop-lastDrop
    lastPressure,lastHold,lastDrop=nearCounts.pressure,nearCounts.ack,nearCounts.drop
    print(roadStatus(15))
end)
local function admit(k,q,o,t)
    local road=o.kind=="vehicle" or o.driving==true
    if not sameStreet(q.owner,q.peer) then return end
    local peer=player(q.peer)
    if not peer or not closeTo(q.pos,peer.pos,road and 26 or 14,3) then return end
    if not road then
        if o.driving~=false or q.dist>10^2 or not closeTo(q.pos,o.pos,70,2) then return end
        -- Owner samples only. A discontinuity here is not a measured screen snap.
        local dt=q.stamp and t-o.quiet-q.stamp
        if dt and dt>=0.1 and dt<=0.75 then
            nearCounts.footSteps+=1
            if not closeTo(q.pos,o.pos,math.max(7,14*dt),2) then nearCounts.footJumps+=1 end
        end
        if not closeTo(q.pos,o.pos,5,2) then return end
    end
    prune(recent,t,12,96)
    recent[k]={at=t,owner=q.owner,peer=q.peer,road=road}
    if road then
        nearCounts.car+=1
        if o.driving then nearCounts.driver+=1 end
        requestView(o,q.peer,o.driving and 2 or 1,true,false)
        pressure(t,q.owner,q.peer)
        return
    end
    nearCounts.foot+=1
    requestView(o,q.peer,0,true,false)
    if q.dist<=4^2 then nearCounts.close+=1 end
    local last=holds[q.owner]
    if last and t-last.at<10 then return end
    local group=0
    for _,r in recent do
        if not r.road and r.owner==q.owner and r.peer==q.peer and t-r.at<=6 then group+=1 end
    end
    if q.dist>4^2 and group<2 then return end
    local ok,v=pcall(net.emit,q.owner,"lrp:sync:footHold",q.peer)
    if ok and v~=false then
        holds[q.owner]={at=t} nearCounts.sent+=1
    end
end
-- Let the first driver state arrive before classifying a ped. Never scan
-- objects(). Bounded work even at the 32-player limit.
local admissions=0
set_interval(400,function()
    if not enabled or pendingN==0 then return end
    local t=now()
    local left=8
    for k,q in pending do
        local age=t-q.at
        if age>1.8 or admissions>=160 then discard(k) nearCounts.drop+=1 continue end
        if age<0.35 or left==0 then continue end
        left-=1 admissions+=1
        local ok,o=pcall(object,k)
        if not ok or not streetObject(o) or o.id~=k or o.owner~=q.owner or o.model~=q.model
            or o.kind~=q.kind then discard(k) continue end
        if type(o.quiet)~="number" or not (o.quiet>=0 and o.quiet<=0.75) then continue end
        discard(k)
        admit(k,q,o,t)
    end
end)
local function nearState()
    local n=nearCounts
    return "[syncNear] foot10="..n.foot.." foot4="..n.close.." cars18="..n.car.." drivers="..n.driver..
        " held="..n.ack.."/"..n.sent.." moving="..n.steps.." reductions="..n.pressure.." dropped="..n.drop..
        " footJumps="..n.footJumps.."/"..n.footSteps
end
-- If only a replica sees stalls, verify the OTHER peer's actual stream at
-- the server. A single client never supplies both the report and the motion.
-- Server observation timestamps come from object.quiet, not the stats line.
local function watch(id,car,src,o,severe)
    if not o then return end
    -- Keep observing while the density controller is resting. No gameplay
    -- vote, pressure signal or ownership request from these observations.
    if active then
        local before=road.asked
        requestView(o,id,o.kind=="vehicle" and 1 or 2,false,false)
        if road.asked>before then ranges.during+=1 end
        return
    end
    if confirmed[car] then return end
    local q=watched[car]
    if q then
        if q.reporter==id and q.owner==o.owner and severe then q.severe=true end
        return
    end
    if sampled>=16 or type(o.model)~="string" then return end
    local n=0
    for _ in watched do n+=1 end
    if n>=8 then return end
    sampled+=1
    local t=now()
    watched[car]={reporter=id,owner=o.owner,src=src,model=o.model,at=t,
        pos=o.pos,stamp=t-o.quiet,quiet=o.quiet,severe=severe}
end
local function forgetMotion(id)
    for _,rows in {watched,confirmed} do
        for car,s in rows do
            if s.owner==id or s.reporter==id then rows[car]=nil end
        end
    end
end
set_interval(250,function()
    if next(replica) or next(checks) then repeatViews(now()) end
    if not enabled or active then watched={} confirmed={} return end
    if not next(watched) and not next(confirmed) then return end
    local t=now()
    for car,s in confirmed do if t-s.at>60 then confirmed[car]=nil end end
    for car,q in watched do
        local p=eligible(q.reporter)
        if not p or t-q.at>2 then watched[car]=nil continue end
        local owner,o=verify(q.reporter,p,car,q.src)
        if owner~=q.owner or o.model~=q.model then watched[car]=nil continue end
        local stamp=t-o.quiet
        local dt=stamp-q.stamp
        if not q.moved and dt>=0.10 and dt<0.45 and o.quiet<=0.35 and o.fuel==nil
            and o.first_owner==owner and math.abs(o.pos.z-q.pos.z)<=1.8 then
            local d=(o.pos.x-q.pos.x)^2+(o.pos.y-q.pos.y)^2
            if d>=math.max(1.25,4*dt)^2 and d<=(55*dt)^2 then
                q.moved=true nearCounts.steps+=1
                signal(car,owner,q.reporter,true,false)
                requestView(o,q.reporter,o.kind=="vehicle" and 1 or 2,false,true)
                if active then watched={} confirmed={} return end
            end
        end
        if dt>=0.45 and dt<=1.8 and q.quiet>=0.25 and o.quiet<=0.35 then
            local x,y,z=o.pos.x-q.pos.x,o.pos.y-q.pos.y,o.pos.z-q.pos.z
            local dist=math.sqrt(x*x+y*y)
            if dist>=10 and dist<=75*dt and math.abs(z)<=5 then
                links+=1
                watched[car]=nil
                confirmed[car]={at=t,owner=owner,reporter=q.reporter,severe=q.severe}
                -- Two distinct cars on the same pair, including a large recovery.
                for other,s in confirmed do
                    if other~=car and s.owner==owner and s.reporter==q.reporter and (s.severe or q.severe)
                        and t-lastChange>=120 and apply(true,"owner_gaps") then
                        quiet=0 watched={} confirmed={} return
                    end
                end
                continue
            end
        end
        if dt>0.02 then q.stamp=stamp q.pos=o.pos end
        q.quiet=o.quiet
    end
end)
net.on("sixm:stats",function(id,line)
    if not enabled or type(line)~="string" or #line>399 or type(id)~="number" or id<1 then return end
    if line:sub(1,5)=="peer=" then distanceReport(id,line) return end
    if line:sub(1,15)=="ev=traffic_pop " then populationReport(id,line) return end
    local ev,src,car=line:match("^ev=(%w+_%w+) src=(%w+_%w+) car=(%d+) ")
    local leap=false
    if not ev then
        if line:sub(1,7)~="ev=gap " and line:sub(1,21)~="ev=traffic_burst_end " then return end
        line=line:gsub(" skipped=%d+$","")
        local done,after=line:match("^ev=traffic_burst_end car=(%d+) .- gap_after_m=([%d.]+)$")
        if done then
              if tonumber(after) and tonumber(after)<3 then
                  local r=replica[tonumber(done)]
                  if r and r.peer==id then replica[r.id]=nil end
                  local c=checks[id]
                  if c and c.peer==id and c.id==tonumber(done) then closeCheck(c) end
              end
            local r=reports[id]
            if tonumber(after) and tonumber(after)<3 and signals[done] and signals[done].peer==id then
                signals[done]=nil
                if watched[done] and watched[done].reporter==id then watched[done]=nil end
            end
            if r and r.ids[done] and tonumber(after) and tonumber(after)<3 and not r.resolved[done] then
                r.resolved[done]=true cleared+=1
                if watched[done] and watched[done].reporter==id then watched[done]=nil end
            end
            return
        end
        local duration,jump
        src,car,duration,jump=line:match("^ev=gap src=(%w+_%w+) id=(%d+) secs=([%d.]+) leap_m=(%d+)$")
        local dt,dist=tonumber(duration),tonumber(jump)
        if not dt or dt<0.15 or dt>3 or not dist or dist<10 or dist>400 then return end
        leap=true
    end
    local carry=ev=="vehicle_carry"
    if (not leap and not carry and ev~="traffic_stall" and ev~="vehicle_recover") or (src~="ambient_shared" and src~="npc_copy") then return end
    if #car>10 or not car:match("^[1-9]") or tonumber(car)>4294967295 then return end
    -- Avoid counting aircraft recoveries as road traffic. Unknown older records remain eligible.
    if ev=="vehicle_recover" and (line.." "):find(" why=flight ",1,true) then return end
    -- Some stalls start outside 160 m. Use a later carry only to start a
    -- motion check inside the same window, never as another stall vote.
    if carry then
        local r=reports[id]
        if active or not r or not r.ids[car] or r.resolved[car] or r.sources[car]~=src
            or r.owners[car] or r.checked>=20 or watched[car] then return end
        local away=tonumber((line.." "):match(" away_m=(%d+) "))
        if not away or away>155 then return end
        local p=eligible(id)
        if not p then return end
        r.checked+=1
        local owner,o=verify(id,p,car,src)
        if owner then watch(id,car,src,o,false) end
        return
    end
    if leap then
        local n=gaps[id] or 0
        if n>=16 then return end
        gaps[id]=n+1
        local p=eligible(id)
        if not p then return end
        local owner=verify(id,p,car,src)
        if not owner then return end
        local r=reports[id]
        -- A gap by itself is not a stall. Only associate it with the same
        -- replica at the same observer, and never inflate the original vote.
        if not r then r={ids={},owners={},checked=0,jumps={},resolved={},seen={},sources={}} reports[id]=r end
        if not r.jumps[car] then leaps+=1 end
        r.jumps[car]={owner=owner,at=now()}
        return
    end
    local q=bursts[id] or 0
    if q>=60 then return end
    bursts[id]=q+1
    local value=tonumber((line.." "):match(ev=="traffic_stall" and " gap_m=([%d.]+) " or " err_m=([%d.]+) "))
    if not value or value<6 or value>2000 then return end
    local p=eligible(id)
    if not p then return end
    local r=reports[id] or {ids={},owners={},checked=0,jumps={},resolved={},seen={},sources={}}
    reports[id]=r
    local severe=ev=="vehicle_recover" and value>=15
    local pendingCopy=replica[tonumber(car)]
    if pendingCopy and pendingCopy.peer==id then
        if ev=="vehicle_recover" then replica[pendingCopy.id]=nil
        elseif value>=12 and now()-pendingCopy.at>=0.35 and
            src==(if pendingCopy.kind==1 then "ambient_shared" else "npc_copy") then pendingCopy.again=now() end
    end
    local c=checks[id]
    if ev=="vehicle_recover" and c and c.id==tonumber(car) then closeCheck(c) end
    -- Permit one new source check after a failed or already-finished first
    -- observation. It is not a second vote in the pressure window.
    local again=ev=="traffic_stall" and value>=12 and r.ids[car] and r.seen[car]
        and now()-r.seen[car]>=1.2 and not pendingCopy and not watched[car] and not confirmed[car]
        and not r.resolved[car] and r.sources[car]==src and not (r.retried and r.retried[car])
    if (not r.ids[car] or (severe and r.ids[car]~=2) or again) and r.checked<20 then
        if again then
            if not r.retried then r.retried={} end
            r.retried[car]=true
        end
        r.checked+=1
        local owner,o=verify(id,p,car,src)
        r.owners[car]=owner
        r.sources[car]=src
        if owner then
            if severe and o.first_owner==owner and o.fuel==nil and (line.." "):find(" why=persistent ",1,true) then
                signal(car,owner,id,false,true)
            end
            watch(id,car,src,o,severe)
        end
    end
    r.ids[car]=if ev=="vehicle_recover" and value>=15 then 2 else (r.ids[car] or 1)
    r.resolved[car]=nil
    if not r.seen[car] then r.seen[car]=now() end
end)
on("player_left",function(p)
    dropNear(p.id)
    forgetMotion(p.id)
    reports[p.id]=nil bursts[p.id]=nil previous[p.id]=nil gaps[p.id]=nil
    for _,rows in {reports,previous} do
        for _,r in rows do
            for car,owner in r.owners do if owner==p.id then r.owners[car]=nil end end
        end
    end
end)
local function state()
    return "[syncTraffic] enabled="..tostring(enabled).." reduced="..tostring(active)..
        " current="..tostring(read()).." high="..high.." quiet="..quiet.." early="..fast.." ownerGaps="..links
end
-- Accelerate only the existing relief step. Require independent receivers,
-- a spread in time, nearby server objects and several unresolved corrections.
set_interval(5000,function()
    local t=now()
    if not enabled or active or t-lastChange<120 or not next(reports) then return end
    local sources,n,bad,jumps,first,last=0,0,0,0,t,0
    local unique={}
    local possible=0
    for _,r in reports do if next(r.owners) then possible+=1 end end
    if possible<2 then return end
    local limit=32
    for id,r in reports do
        local p=eligible(id)
        if not next(r.owners) or not p then continue end
        local votes=0
        for car,owner in r.owners do
            local at=r.seen[car]
            if r.resolved[car] or t-at>15 then continue end
            if limit==0 then break end
            limit-=1
            if verify(id,p,car,r.sources[car])~=owner then continue end
            votes+=1
            first=math.min(first,at) last=math.max(last,at)
            local gap=r.jumps[car]
            local linked=gap and gap.owner==owner and math.abs(gap.at-at)<=4
            local old=unique[car]
            if not old then old={} unique[car]=old n+=1 end
            if linked and not old.jump then old.jump=true jumps+=1 end
            if r.ids[car]==2 and not old.bad then old.bad=true bad+=1 end
        end
        if votes>0 then sources+=1 end
    end
    if sources>=2 and n>=6 and (bad>=2 or (bad>=1 and jumps>=2))
        and last-first>=3 and t-last<=5 and apply(true,"early_verified") then
        quiet=0 fast+=1
        print("[syncTraffic] earlySources="..sources.." cars="..n.." nearRecoveries="..bad.." matchedGaps="..jumps)
    end
end)
set_interval(20000,function()
    admissions=0
    if not enabled then return end
    local current=read()
    if not near(current,active and relief or baseline) then
        if active then active=false enabled=false print("[syncTraffic] external change, yielding") end
        reset()
        return
    end
    -- Each object ID counts once in the entire window, even with 32 observers.
    local n,cars,large=0,0,0
    local unique,verified={},{}
    local observers,nearby,repeatCars,handoffs,strong,verifiedLarge=0,0,0,0,0,0
    for id,r in reports do
        if next(r.ids) and eligible(id) then
            n+=1
            local valid,recovered=0,0
            for car,weight in r.ids do
                local previous=unique[car] or 0
                if previous==0 then cars+=1 end
                if previous<2 and weight==2 then large+=1 end
                unique[car]=math.max(previous,weight)
            end
            for car,owner in r.owners do
                valid+=1
                if r.ids[car]==2 then recovered+=1 end
                if not verified[car] then verified[car]=true nearby+=1 end
                local old=previous[id] and previous[id].owners[car]
                if old then
                    if old==owner then repeatCars+=1 else handoffs+=1 end
                end
            end
            if valid>0 then observers+=1 end
            if valid>=5 and recovered>=2 then strong=id verifiedLarge+=recovered end
        else
            reports[id]=nil
        end
    end
    windows+=1
    if windows%3==0 then print(nearState()) end
    local joint=n>=2 and cars>=5 and (large>=1 or cars>=9)
    -- Extend a joint episode ONCE when one of the same peers keeps seeing bad replicas.
    -- This window-based path still requires evidence from a second reporter.
    local follow=false
    if n==1 and strong>0 and wasJoint and previous[strong] and next(previous[strong].owners) then
        for id,row in previous do
            if id~=strong and next(row.owners) and eligible(id) then follow=true break end
        end
    end
    -- Across a window boundary one peer often owns almost every moving car.
    -- A severe second window needs an independent report from that owner,
    -- plus three verified cars including one large recovery in the first.
    local rolling=false
    if not follow and n==1 and strong>0 and previous[strong] then
        local first=previous[strong]
        local second=reports[strong]
        local earlier,severe,other=0,0,false
        for car in first.owners do
            if not second.owners[car] then
                earlier+=1
                if first.ids[car]==2 then severe+=1 end
            end
        end
        for _,owner in second.owners do
            local witness=previous[owner]
            if witness and next(witness.ids) and eligible(owner) then other=true break end
        end
        rolling=other and earlier>=3 and severe>=1
    end
    local pressure=joint or follow or rolling
    high=pressure and math.min(high+1,2) or 0
    quiet=pressure and 0 or math.min(quiet+1,6)
    if not active and (high>=2 or rolling) and now()-lastChange>=120 then
        apply(true,if rolling then "verified_split" elseif follow then "confirmed_followup" else "repeated_stalls")
    elseif active and quiet>=6 then apply(false,"clear") end
    if windows%3==0 or n>0 or leaps>0 then
        print(state().." reporters="..n.." distinct_ids="..cars.." recoveries="..large..
            " verified="..nearby.." sources="..observers.." repeated="..repeatCars.." ownerChanged="..handoffs..
            " singleHeavy="..tostring(n==1 and verifiedLarge>=2).." follow="..tostring(follow)..
            " checks="..lookups.." checkLimit="..skipped.." verifiedLeaps="..leaps.." caughtUp="..cleared.." split="..tostring(rolling))
    end
    wasJoint=joint and observers>=2
    previous=reports lookups=0 skipped=0 gaps={} leaps=0 cleared=0 sampled=0
    reports={} bursts={}
end)
register_command("synctraffic",function(src,args)
    if src~=0 and not is_admin(src) then return end
    if args[1]=="off" then
        if active then apply(false,"off") end
        if not active then enabled=false reset() end
    elseif args[1]=="on" and not active then
        reset() enabled=true
    end
    if src==0 then
        print(state()) print(nearState()) print(roadStatus(0)) print(replicaStatus())
        print(intervalLine("[syncRange]",0,rangeKeys,ranges))
    else notice(src,state()) notice(src,nearState()) end
end)
on("resource_stopping",function() if active then apply(false,"stop") end end)
print("[syncTraffic] adaptive ready")
