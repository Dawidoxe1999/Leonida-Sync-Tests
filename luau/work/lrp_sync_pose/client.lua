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

-- Resolve a shared vehicle only. A driver object ID is not a vehicle ID.
exports("readSharedCar", function(id)
    if type(NetworkGetEntityFromNetworkId) ~= "function" or type(DoesEntityExist) ~= "function"
        or type(GetEntityCoords) ~= "function" or type(GetEntitySpeed) ~= "function" then return nil end
    if id == 0 then return {supported=true} end
    if type(id) ~= "number" or id < 1 or id > 4294967295 or id % 1 ~= 0 then return nil end
    local v = NetworkGetEntityFromNetworkId(id)
    if not v or v == 0 or not DoesEntityExist(v) then return {bound=false} end
    local p = GetEntityCoords(v, false)
    local speed = GetEntitySpeed(v)
    if not p or not speed or NetworkGetEntityFromNetworkId(id) ~= v then return nil end
    return {bound=true, x=p.x, y=p.y, z=p.z, speed=speed}
end)
