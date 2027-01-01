-- XEL framework (https://github.com/xel-framework/xel). Copyright (c) the XEL authors. LGPL-3.0-or-later: see LICENSE.
-- The only one who can repair a car is the game of its driver. The server asks, this does
-- it and says how it went. The answer is a word the server knows.

local able = type(car) == "table" and type(car.repair) == "function" and type(car.health) == "function"

-- Bind delayed observations and work requests to this seat and network ID.
-- A zero ID denotes an unshared vehicle and is never used for model learning.
local function driving()
    if not ped or type(ped.vehicle)~="function" or type(car.seats)~="function" then return nil end
    local who=me()
    local seats=car.seats()
    if not who or not seats or seats[-1]~=who.id then return nil end
    local v=ped.vehicle()
    if v==false then return 0 end
    if type(v)=="number" and v>0 then return v end
end
local function glass(object,model)
    if not object or object<=0 or type(model)~="string" or driving()~=object or car.model()~=model then return false end
    local state=car.health()
    if not state or type(state.parts)~="number" then return false end
    net.emit("xel_repair:glass",state.parts,object)
    return true
end
net.on("xel_repair:do", function(id, action, expected)
	local said = "cant"
	if not able then
		said = "old"
	elseif expected==nil or driving()~=expected then
		said = "noCar"
	else
		local state = car.health()
		if not state then
			said = "noCar" -- on foot, or it is a wreck
		elseif action == "look" then
			said = if state.body >= 0.999 and state.parts == 0 then "whole" else "ok"
		elseif action == "repair" then
			local ok, why = car.repair()
			if ok then
				said = "ok"
			elseif type(why) == "string" and why:find("not damaged", 1, true) then
				said = "whole"
			elseif type(why) == "string" and why:find("Stop the car", 1, true) then
				said = "moving"
			end
		end
	end
	local state = able and expected~=nil and driving()==expected and car.health() or nil
	net.emit("xel_repair:done", id, said, state and state.body, state and state.parts)
	if said == "ok" and action == "repair" and expected>0 and type(car.model)=="function" then
        local model=car.model()
		set_timeout(1500, function()
            glass(expected,model)
		end)
	end
end)

-- Some models have no glass where others do, and the game says it is broken from the start. Told once for each vehicle
-- one gets into, the server knows which windows of a model were ever seen whole.
local told,toldModel=nil,nil
if able and type(car.model) == "function" then
	set_interval(2000, function()
        local id=driving()
        if not id or id==0 then told,toldModel=nil,nil return end
        local model=car.model()
        if (id~=told or model~=toldModel) and glass(id,model) then told,toldModel=id,model end
	end)
end
