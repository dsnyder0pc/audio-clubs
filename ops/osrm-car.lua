-- AZAVClub's car profile for drive times (ops/build-map.sh, DESIGN.md D13).
-- OSRM's own car profile drives at 80% of the posted limit everywhere. On Arizona freeways
-- people drive the limit or faster, outside a few weekday rush-hour spots, and members visit
-- each other mostly on weekends (owner, 2026-12-13): a 2 h 16 min drive to Tucson came out as
-- 2 h 52 min. So freeways and highways use the full posted limit; city streets keep 80%,
-- for traffic lights and turns.
local car = dofile('/opt/car.lua')

local FULL_SPEED = { motorway = true, trunk = true }

local maxspeed = WayHandlers.maxspeed
WayHandlers.maxspeed = function(profile, way, result, data)
  if not FULL_SPEED[way:get_value_by_key('highway')] then
    return maxspeed(profile, way, result, data)
  end
  local usual = profile.speed_reduction
  profile.speed_reduction = 1.0
  maxspeed(profile, way, result, data)
  profile.speed_reduction = usual
end

local setup = car.setup
car.setup = function()
  local profile = setup()
  -- Where the map has no posted limit for a freeway or highway: 65 and 55 mph, not 56 and 53.
  profile.speeds.highway.motorway = 105
  profile.speeds.highway.trunk = 90
  return profile
end

return car
