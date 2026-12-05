"""Extend the reviewed Post-TLS direct leg with an investigation-only witness."""

from post_tls import DIRECT, DIRECT_PORT, DIRECT_UPSTREAM


def render(site, kit):
    prefix = (
        f"js_import direct_witness from {kit}/direct-witness.js;\n"
        "js_var $ws_direct_witness;\n"
        "js_set $ws_direct_marker direct_witness.marker;\n"
        "js_set $ws_direct_digest direct_witness.digest;\n"
    )
    marker = '\"route_group\":\"$r51_route_group\",\"observation_leg\":\"$r51_leg\",'
    if site.count(marker) != 1 or site.count(DIRECT_UPSTREAM) != 1:
        raise ValueError("Direct witness requires the reviewed Post-TLS site")
    head, direct = site.split(DIRECT_UPSTREAM)
    upstream = f"        proxy_pass http://{DIRECT}:{DIRECT_PORT};"
    if direct.count(upstream) != 1:
        raise ValueError("Expected the reviewed direct upstream")
    direct = direct.replace(upstream, upstream + "\n"
        "        proxy_set_header X-WS-Direct-Witness $ws_direct_marker;\n"
        "        proxy_hide_header X-WS-Direct-Witness;", 1)
    site = head + DIRECT_UPSTREAM + direct
    return prefix + site.replace(marker, marker + '\"direct_witness_digest\":\"$ws_direct_digest\",', 1)
