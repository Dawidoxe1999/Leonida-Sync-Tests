
local T,cb,commands,timers,hooks,records,admin=0,{},{},{},{},{},false
local stdout=print
local print=function(s) table.insert(records,s) end
local function count(s)
 local n=0 for _,v in records do if v:find(s,1,true) then n+=1 end end return n
end
local people={{id=1,zone=0,pos={x=10,y=0,z=1},aim={x=10,y=10,z=1},heading=0,health=150,car=false},
 {id=2,zone=0,pos={x=10,y=1,z=1},heading=180,health=150,car=false}}
local function player(id) return people[id] end
local function players() return people end
local function notice(id,v) end
local function register_command(k,f) commands[k]=f end
local function on(k,f)
 local prev=hooks[k]
 if prev then hooks[k]=function(...) prev(...) return f(...) end else hooks[k]=f end
end
local function is_admin(id) return admin end
local function now() return T end
local function clear_timer(id) timers[id]=nil end
local function set_interval(ms,f) timers[ms]=f return ms end
local net={on=function(k,f) cb[k]=f end}
