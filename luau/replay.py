for path, size in [('data/interval216.txt', 638), ('data/observed.txt', 795)]:
 rows=collect(path)
 assert len(rows)==size
 for folder,meta in [('base',False),('work',False),('work',True),('base','moving'),('work','moving')]:
  source = luau("lrp_sync_diag/traffic") if folder == "work" else Path("base/lrp_sync_diag/traffic.luau").read_text(encoding="utf-8")
  sim=shared+'''
local who,by,types=0,{},{}
local function object(id)
 if not HAS_META then return nil end
 return {id=id,owner=by[id],first_owner=by[id],model="abcdef0123456789",zone=0,kind=types[id],ambient=true,parked=true,driving=true,world=false,riders=0,occupants={},pos={x=10+mockVelocity*(T%10),y=0,z=1},quiet=0.1}
end
local density,edits=0.3,0
local world={get=function() return {traffic=density} end,set_traffic=function(n) density=n edits+=1 return true end}
do
'''.replace('HAS_META',str(bool(meta)).lower()).replace('mockVelocity','10' if meta=='moving' else '0')+source+'''
end
local w=0.25
local function replay(at,id,msg)
 while w<at do
  T=w
  if timers[250] then timers[250]() end
  if w%5==0 and timers[5000] then timers[5000]() end
  if w%20==0 then timers[20000]() end
  w+=0.25
 end
 if not id then return end
 T=at
 local car=tonumber(msg:match(" car=(%d+)") or msg:match(" id=(%d+)"))
 if car and msg:find("src=",1,true) then
  by[car]=3-id types[car]=msg:find("src=ambient_shared",1,true) and "vehicle" or "ped"
 end
 cb["sixm:stats"](id,msg)
end
'''+'\n'.join(f'replay({at},{u},"{msg}")' for at,u,msg in rows)+f'''
replay({max(x[0] for x in rows)+220})
assert(density==0.30 and edits%2==0)
stdout("events",{len(rows)},"changes",edits,"early",count("reason=early_verified"),"persistent",count("reason=persistent_motion"),"restored",count("reason=clear"))
'''
  verify('build 216 '+path.split('/')[-1]+' '+folder+(' simulated movement' if meta=='moving' else ' simulated stationary' if meta else ' no metadata'),sim)
