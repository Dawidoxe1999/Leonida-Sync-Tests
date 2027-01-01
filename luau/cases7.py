verify("distance buckets: 60/150 m, duplicate, zone, user input, reset",observing+'''
local function post(other,got,gap)
 cb["sixm:stats"](1,"peer="..other.." frames=405 frame_max_ms=45 got="..got.." lost="..gap.." wait_max_ms=142 late=8")
end
people[2].pos.y=0 people[2].pos.x=70 post(2,200,0) post(2,200,0)
T+=6 people[2].pos.x=160 post(2,106,94)
T+=6 people[2].pos.x=161 post(2,70,130)
T+=6 people[2].zone=1 post(2,106,90) post(1,111,12)
people[2].zone=0 post(2,90000,123)
timers[15000]()
assert(count("nearN=1 nearGot=200 nearGap=0 midN=1 midGot=106 midGap=94 farN=1 farGot=70 farGap=130 capped=1")==1)
timers[15000]() assert(count("period=15 nearN=0 nearGot=0")==1)
assert(edits==0)
''')
verify("strict traffic_pop: real flight format, malformed values, cap, duplicate and reset",observing+'''
local msg="ev=traffic_pop show=1,1,0,0,0 wait=1,1,0,0 why=0,0,1,1,0,0 lost=1,1,0,0,0 age=0,0,0,2 end=2,0,0 snap=0,0,3,0 cap=0"
local f=cb["sixm:stats"]
f(1,msg) f(1,msg) f(2,msg.." name=someone")
T+=9
f(1,(msg:gsub("wait=1,1,0,0","wait=9,9,0,0")))
f(1,(msg:gsub("end=2","end=99999")))
f(1,(msg:gsub("show=1,1","show=1,,1")))
f(1,(msg:gsub("snap=0,0","snap=,0")))
f(1,"ev=traffic_pop show=0,0,0,0,0 wait=0,0,0,0 why=0,0,0,0,0,0 lost=0,0,0,2,0 age=0,0,0,2 end=2,0,0 snap=0,0,1,0 cap=0 skipped=1")
timers[15000]() timers[15000]()
assert(count("[syncPop]")==1 and count("samples=2 close=1 shown=2 waitTwo=0 lostNear=1 gone=4 offTarget=0 scored=4 capped=0")==1)
assert(edits==0)
''')
verify("sampling when reduced stays passive, no repeated relief",observing+'''
travel(1) travel(2) travel(3) stall(1,"persistent")
assert(density==0.24 and edits==1)
timers[15000]() table.clear(records)
T+=3 make(4,30,"driver") stall(4)
local latest=pending[2] assert(latest)
cb["lrp:sync:seen"](2,latest,2,1,120,0,10,1)
timers[15000]() assert(count("during=1")==1 and count("stuck=0")==1)
assert(density==0.24 and edits==1)
hooks.resource_stopping() assert(density==0.3)
''')
verify("capability retry after export loading, only once, no capture",client216.replace("local results={}","local results={} local later local function set_timeout(ms,f) assert(ms==7000 and not later) later=f end")+'''
local save=ex.readSharedCar
ex.readSharedCar=nil
hooks.resource_started()
assert(results[1][4]==15 and later)
ex.readSharedCar=save T+=7 later()
assert(results[2][4]==31 and #results==2)
''')
verify("available capabilities are current gauges even after the player leaves", server+'''
cb["lrp:sync:ready"](1,170,439,31) cb["lrp:sync:ready"](2,170,439,15)
timers[15000]()
assert(count("clients=2 bridge=1 nearby=2 camera=2")==1)
T+=7 cb["lrp:sync:ready"](2,170,439,31) timers[15000]()
assert(count("clients=2 bridge=2 nearby=2 camera=2")==1)
hooks.player_left({id=2}) timers[15000]()
assert(count("clients=1 bridge=1 nearby=1 camera=1")==1)
''')
