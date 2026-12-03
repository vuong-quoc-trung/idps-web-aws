-- Emit bounded HTTP metadata. Raw target, headers and bodies never enter the JSON log.
local http = require("suricata.http")
local flow = require("suricata.flow")
local packet = require("suricata.packet")
local config = require("suricata.config")
local hashing = require("suricata.hashlib")
local methods = {GET=true, HEAD=true, POST=true, PUT=true, PATCH=true, DELETE=true, OPTIONS=true}
local signed_exact = {
  ["GET /api/auth/csrf"]=true, ["GET /api/auth/me"]=true,
  ["POST /api/auth/login"]=true, ["POST /api/auth/logout"]=true,
  ["GET /api/profile-options"]=true, ["GET /api/me/completion"]=true,
}
local catalog = {classes=true, faculties=true, majors=true, ["training-programs"]=true}
local media = {
  ["application/json"]="JSON", ["application/x-www-form-urlencoded"]="FORM",
  ["multipart/form-data"]="MULTIPART", ["application/xml"]="XML", ["text/xml"]="XML",
}
local generation, chain, observations

function init(args)
  return {protocol="http"}
end

function setup(args)
  generation = assert(os.getenv("WS_SENSOR_GENERATION"), "Missing sensor generation")
  assert(#generation == 32 and not generation:find("[^a-f0-9]"), "Invalid sensor generation")
  local path = config.log_path()
  local marker = assert(io.open(path .. "/proof-generation", "w"))
  marker:write(generation)
  marker:close()
  chain = assert(io.open(path .. "/chain.tsv", "a"))
  observations = assert(io.open(path .. "/http-observed.jsonl", "a"))
end

local function metadata_value(value)
  if not value or #value > 4096 or value:find("[%c]") then return "" end
  return value
end

local function signed_label(method, target)
  if signed_exact[method .. " " .. target] then return target end
  if method ~= "GET" then return nil end
  local name, tail = target:match("^/api/([a-z%-]+)(.*)$")
  if not catalog[name] then return nil end
  local base = "/api/" .. name
  if tail == "" then return base end
  if #tail <= 10 and tail:match("^/[1-9][0-9]*$") then return base .. "/[id]" end
  local page, size = tail:match("^%?page=([0-9]+)&size=([0-9]+)$")
  if not page then size, page = tail:match("^%?size=([0-9]+)&page=([0-9]+)$") end
  if not page and not size then page = tail:match("^%?page=([0-9]+)$") end
  if not page and not size then size = tail:match("^%?size=([0-9]+)$") end
  if (page or size) and (not page or #page <= 6) and (not size or #size <= 3) then return base end
  return nil
end

local function media_type(value)
  return media[(value or ""):lower():match("^([^;%s]+)")] or "OTHER_OR_ABSENT"
end

local function json_bool(value)
  if value then return "true" end
  return "false"
end

local function request_fields(tx, method, target, leg)
  local fields = {string.format('"http_method":"%s"', methods[method] and method or "OTHER"),
    string.format('"query_present":%s', json_bool(target:find("?", 1, true))),
    string.format('"request_media_type":"%s"', media_type(tx:request_header("Content-Type")))}
  local label = leg == "SIGNED" and signed_label(method, target)
  if label then fields[#fields + 1] = string.format('"url":"%s"', label) end

  local request_id = tx:request_header("X-Request-Id")
  if request_id and #request_id == 32 and request_id:match("^[a-f0-9]+$") then
    if leg == "DIRECT" then
      fields[#fields + 1] = string.format('"request_id":"%s"', request_id)
      local witness = tx:request_header("X-WS-Direct-Witness")
      if witness and #witness == 64 and witness:match("^[a-f0-9]+$") then
        fields[#fields + 1] = string.format('"direct_witness_digest":"%s"',
          hashing.sha256_hexdigest(request_id .. ":" .. witness):lower())
      end
    end
  else
    request_id = nil
  end
  return fields, label, request_id
end

function log(args)
  if not args.tx_id or args.tx_id < 0 or args.tx_id > 9007199254740991 then return end
  local current = flow.get()
  local version, source, destination, protocol, source_port, destination_port = current:tuple()
  if version ~= 4 or source ~= "127.77.0.1" or protocol ~= 6 then return end
  local leg
  if destination == "127.77.0.2" and destination_port == 18080 then leg = "SIGNED"
  elseif destination == "127.0.0.1" and destination_port == 18081 then leg = "DIRECT"
  else return end
  local tx = http.get_tx()
  local target = tx:request_uri_raw() or ""
  local method = (tx:request_line() or ""):match("^([^ ]+)") or ""
  local status = tonumber((tx:response_line() or ""):match("^HTTP/%d+%.%d+ (%d%d%d)"))
  local flow_id = tostring(current:id())
  if not flow_id:match("^%d+$") then return end
  local timestamp = packet.get():timestring_iso8601():gsub("([+-]%d%d)(%d%d)$", "%1:%2")
  local fields, label, request_id = request_fields(tx, method, target, leg)
  if status and status >= 100 and status <= 599 then
    fields[#fields + 1] = string.format('"status":%d', status)
    fields[#fields + 1] = string.format('"response_media_type":"%s"',
      media_type(tx:response_header("Content-Type")))
  end
  local envelope = '{"event_type":"http","producer":"ws-post-tls-http-v1","host":"ws-generation-%s",'
    .. '"timestamp":"%s","flow_id":%s,"tx_id":%d,"src_ip":"%s","dest_ip":"%s",'
    .. '"src_port":%d,"dest_port":%d,"in_iface":"lo","proto":"TCP","app_proto":"http",'
    .. '"observation_leg":"%s","http":{%s}}\n'
  assert(observations:write(string.format(envelope, generation, timestamp, flow_id, args.tx_id,
    source, destination, source_port, destination_port, leg, table.concat(fields, ","))))
  assert(observations:flush())

  -- Only the existing restricted signed-proof consumer gets proof material.
  -- An independently computed digest binds the actual wire target without retaining it.
  local proof = label and request_id and metadata_value(tx:request_header("X-WS-Proof"))
  if proof and proof ~= "" then
    local evidence = {flow_id, string.format("%.0f", args.tx_id), proof, metadata_value(tx:response_header("X-WS-Receipt")),
      metadata_value(tx:request_header("X-Forwarded-For")), request_id,
      metadata_value(tx:request_header("X-Forwarded-Proto")), metadata_value(tx:request_header("Host")),
      generation, hashing.sha256_hexdigest(target):lower(), label}
    assert(chain:write(table.concat(evidence, "\t") .. "\n"))
    assert(chain:flush())
  end
end

function deinit(args)
  chain:close()
  observations:close()
end
