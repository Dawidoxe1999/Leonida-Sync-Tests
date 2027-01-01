local names = {"hood","front_right","rear_right","boot","rear_left","front_left"}
local vehicle, session, previous, last = nil, 0, nil, -1000
local pending, closing = {}, {}
-- When XEL releases the native trunk lock it owns the lid for the interaction.
local function rpBoot(v)
    local id=if type(v)=="table" then v.object else v
    if type(id)~="number" or not entity_data or type(entity_data.get)~="function" then return false end
    local ok,locked=pcall(entity_data.get,id,"trunk_locked")
    return ok and locked==false
end
local function driver()
    local who = me()
    local seats = car.seats()
    if who and seats and seats[-1] == who.id then
        -- Client player records need not include the server-only car table.
        if ped and type(ped.vehicle)=="function" then
            local ok,id=pcall(ped.vehicle)
            if ok then
                if type(id)=="number" and id>0 then return id end
                if id==false then return true end
                return nil
            end
        end
        local p = player(who.id)
        local v=p and p.car
        return (if type(v)=="table" then v.object else v) or true
    end
end

-- Keep steering, pedals and handbrake live while the pointer operates the panel.
local function panelControls(active)
    for _,key in ipairs({
        "INPUT_ATTACK", "INPUT_ATTACK2", "INPUT_AIM",
        "INPUT_VEH_ATTACK", "INPUT_VEH_ATTACK2", "INPUT_VEH_AIM",
        "INPUT_LOOK_LR", "INPUT_LOOK_UD",
        "INPUT_FRONTEND_PAUSE", "INPUT_FRONTEND_PAUSE_ALTERNATE"
    }) do
        pcall(input.block,key,active,"lrpDoors")
    end
end

local function close()
    if not vehicle then return end
    vehicle = nil
    pending = {}
    SetNuiFocus(false,false)
    SetNuiFocusKeepInput(false)
    panelControls(false)
    SendNUIMessage({kind="hide"})
end

local function update()
    if not vehicle then return end
    if driver() ~= vehicle then close() return end
    local doors = car.doors()
    if not doors then close() return end
    local bits, failed = "", false
    for _,name in ipairs(names) do
        local open = table.find(doors,name) ~= nil
        local p = pending[name]
        if p and ((p.target == open and (not p.watch or now()>=p.watch)) or now()*1000 >= p.untilTime) then
            failed = failed or p.target ~= open
            pending[name] = nil
        end
        bits ..= if open then "1" else "0"
    end
    if bits ~= previous or failed then
        previous = bits
        if not SendNUIMessage({kind="state",session=session,bits=bits,failed=failed}) then close() end
    end
end

local function toggle()
    local stamp = now()*1000
    if stamp-last < 250 then return end
    last = stamp
    if vehicle then close() return end
    if (input.overlay_busy and input.overlay_busy()) then return end
    vehicle = driver()
    if not vehicle then print("[O] You must be the driver.") return end
    print("[O] Opening the vehicle menu.")
    session += 1
    pending, previous = {},nil
    update()
    if not vehicle then return end
    panelControls(true)
    SetNuiFocusKeepInput(true)
    if not SetNuiFocus(true,true) then close() end
end
on("tick",function()
    if not vehicle and input.pressed("o") then toggle() end
end)

RegisterNUICallback("action",function(data,cb)
    if not vehicle or data.session ~= session then cb({ok=false}) return end
    if data.name == "exit" or driver() ~= vehicle then close() cb({ok=true}) return end
    local doors = car.doors()
    if not doors then close() cb({ok=false}) return end
    local all = data.name == "all"
    local ok = all or table.find(names,data.name) ~= nil
    for _,name in ipairs(names) do
        if all or name == data.name then
            if name=="boot" and rpBoot(vehicle) then
                pending.boot,closing.boot=nil,nil
                if not all then ok=false end
                continue
            end
            local p = pending[name]
            local actual = table.find(doors,name) ~= nil
            local opened = if p then p.target else actual
            local target = not all and not opened
            if not all or opened or actual then
                closing[name] = nil
                if car.door(name,target) then
                    local t=now()
                    -- An immediately reversed open can still be in flight. Never retry
                    -- for an anonymous car, a different driver, or an active RP boot.
                    if not target and type(vehicle)=="number" and vehicle>0 then
                        closing[name]={id=vehicle,after=t+0.55,untilTime=t+1.55,
                            watch=if not actual and p and p.target then t+0.75 else t,tries=0}
                    end
                    pending[name] = {target=target,untilTime=t*1000+1650,watch=closing[name] and closing[name].watch}
                else
                    ok=false
                end
            end
        end
    end
    cb({ok=ok})
end)
-- An observation of a shut door is never a request to reopen it.
local function maintain()
    if not next(closing) then return end
    local id = driver()
    if type(id)~="number" then closing={} return end
    local doors = car.doors()
    if not doors then closing = {} return end
    local t=now()
    for name,h in pairs(closing) do
        if h.id~=id or t>=h.untilTime or (name=="boot" and rpBoot(id)) then
            closing[name]=nil
        elseif not table.find(doors,name) then
            if t>=h.watch then closing[name]=nil end
        else
            h.watch=0
            if t>=h.after then
                h.tries+=1
                h.after=t+0.55
                if not car.door(name,false) or h.tries>=2 then closing[name]=nil end
            end
        end
    end
end
on("resource_stopping",function()
    closing={}
    close()
end)
set_interval(100,function()
    maintain()
    if vehicle and now()*1000-last > 800 and not IsNuiFocused() then close() else update() end
end)
print("Vehicle menu ready [O]")

