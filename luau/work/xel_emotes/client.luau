-- XEL framework (https://github.com/xel-framework/xel). Copyright (c) the XEL authors. LGPL-3.0-or-later: see LICENSE.
-- Plays the gesture the server names, on the player's own character. Walking ends it.

local raising=false
local function lower()
    if raising then net.emit("lrp_cuff:arms",false) raising=false end
end
set_interval(450,function()
    if raising then
        if anim.playing() then net.emit("lrp_cuff:arms",true) else lower() end
    end
end)
local keys = { menu = "", stop = "" }
local able = type(anim) == "table" and type(anim.play) == "function"
-- An older platform build has no anim.playing: the end of a clip can't be seen, so it is told over at once (nobody is taken
-- to be doing a gesture that may be over), and the stop key stops whatever plays.
local watching = able and type(anim.playing) == "function"
local playing = false
local activeDict,activeClip=nil,nil
local nextPose,ticket=0,nil
local surrender="gameplay@interaction_ped@surrender@idle"
local function ended()
    local old=ticket
    activeDict,activeClip,ticket=nil,nil,nil
    playing=false
    net.emit("xel_emotes:ended",old)
end
-- Voluntary clips only. Never release restraints, a surrender pose or another resource's animation.
local function combatNow(immediate)
    if not able or (input and input.overlay_busy and input.overlay_busy()) or (IsNuiFocused and IsNuiFocused()) then return false end
    if ped and type(ped.aiming)=="function" then
        local ok,aiming=pcall(ped.aiming)
        if ok and aiming==true then return true end
    end
    if type(IsPedInMeleeCombat)=="function" and type(PlayerPedId)=="function" then
        local ok,hit=pcall(function() return IsPedInMeleeCombat(PlayerPedId()) end)
        if ok and hit==true then return true end
    end
    if ped and type(ped.shooting)=="function" then
        local ok,shot=pcall(ped.shooting)
        if ok and shot==true then return true end
    end
    if type(call)=="function" and (immediate or now()>=nextPose) then
        nextPose=if immediate then now() else now()+0.08
        local ok,state=pcall(call,"lrp_sync_pose","readPose",true)
        if ok and type(state)=="table" and (state.melee==true or state.free==true or state.reload==true or state.rag==true) then return true end
    end
    if not input then return false end
    if type(input.action_pressed)=="function" and (input.action_pressed("attack") or input.action_pressed("punch")) then
        return true
    end
    if type(input.has_key)=="function" and type(input.down)=="function" and input.has_key("mouse2") and input.down("mouse2") then
        return true
    end
    if type(input.has_key)=="function" and input.has_key("mouse1") and type(input.pressed)=="function" and input.pressed("mouse1") and weapon and weapon.current then
        return weapon.current()=="5595784f"
    end
    return false
end

-- A late gesture may arrive between two combat samples. Keep only a local
-- deadline, no replay of a gesture across a life or seat transition.
local holdUntil,lastHP,at=0,nil,-1e6
local function clearCombat()
    holdUntil,lastHP,at,nextPose=0,nil,-1e6,0
end
net.on("xel:client:unload",clearCombat)
net.on("xel:client:again",clearCombat)
local function remember(t)
    if input.action_pressed and (input.action_pressed("attack") or input.action_pressed("punch") or input.action_pressed("aim")) then
        holdUntil=t+0.65
    end
    if t<at then return end
    at=t+0.08
    if ped and type(ped.health)=="function" then
        local hp=ped.health()
        if type(hp)~="number" or hp<=0 then clearCombat() return end
        if lastHP and hp<lastHP then holdUntil=t+0.65 end
        lastHP=hp
    end
    if ped and ((ped.aiming and ped.aiming()) or (ped.shooting and ped.shooting())) then
        holdUntil=math.max(holdUntil,t+0.32)
    end
end
local function combatIntent(immediate)
    local t=now()
    if t<holdUntil then return true end
    if combatNow(immediate) then holdUntil=t+0.45 return true end
    return false
end
local function stopOrdinary()
    if not playing or raising or not activeDict or activeDict==surrender then return false end
    local ok,stopped=pcall(anim.stop,1,activeDict,activeClip)
    if ok and stopped==true then ended() return true end
    return false
end
net.on("xel_emotes:keys", function(k)
	if type(k) == "table" then
		keys = k
	end
end)

-- ms: for what is done one time, such as a wave; without it, again and again until something ends it.
net.on("xel_emotes:play", function(dict, clip, ms, token)
	if not able then
		return net.emit("xel_emotes:hello", false)
	end
	if type(dict) == "string" and type(clip) == "string" then
        -- An ordinary gesture can arrive after an attack has already started.
        -- Do not queue it for even one frame on top of a combat animation.
        if dict~=surrender and combatIntent(true) then
            stopOrdinary()
            net.emit("xel_emotes:ended",token)
            return
        end
        -- Replacing a pending clip used to leave its predecessor running
        -- when the new request was cancelled in combat.
        if playing and not raising and activeDict and activeDict~=surrender
            and (activeDict~=dict or activeClip~=clip) then stopOrdinary() end
        ticket=token
        raising=dict==surrender and clip=="idle"
        local once = type(ms) == "number"
        activeDict,activeClip=dict,clip
		anim.play(dict, clip, { mode = if once then "once" else "loop", duration = if once then ms else nil, cancel_on_move = true })
		playing = true
	end
end)

-- The server hears when it is over, however it ended.
set_interval(250, function()
	if playing and not (watching and anim.playing()) then
        ended()
	end
end)

net.on("xel_emotes:stop", function(token)
    if token~=nil and ticket and token~=ticket then return end
	lower()
    if able and activeDict then pcall(anim.stop,1,activeDict,activeClip) end
    if playing then ended() end
end)

local function struck(key: any): boolean
	return type(key) == "string" and key ~= "" and input.has_key(key) and input.pressed(key)
end

on("tick", function()
	if not XEL.isLoaded() or input.overlay_busy() or (IsNuiFocused and IsNuiFocused()) then
		return
	end
    if not raising then remember(now()) end
    if playing and activeDict and not raising and activeDict~=surrender and combatIntent(false) then
        if stopOrdinary() then return end
    end
    if able and struck("grave") and not (IsNuiFocused and IsNuiFocused()) then
        if raising then
            lower()
            anim.stop()
        else
            execute("e handsup")
        end
        return
    end
    if able and struck(keys.stop) and (not watching or anim.playing()) then
        lower()
		anim.stop()
	elseif struck(keys.menu) then
		net.emit("xel_emotes:menu")
	end
end)

on("resource_started", function()
	net.emit("xel_emotes:hello", true)
end)
