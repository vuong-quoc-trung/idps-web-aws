"""Render the Post-TLS Student API observer from a verified staging profile."""

import re

import yaml

from gateway import EGRESS, PORT, SOURCE, sensor_config

DIRECT = "127.0.0.1"
DIRECT_PORT = 18081
DIRECT_UPSTREAM = """    location /api/ {
        error_page 418 = @r48_observed;
        if ($r48_observed = 1) { return 418; }
"""


def render_site(site):
    """Extend the direct branch without changing signed routing or the public vhosts."""
    if site.count(DIRECT_UPSTREAM) != 1:
        raise ValueError("Expected exactly one reviewed Student API branch")
    opening, tail = site.split(DIRECT_UPSTREAM)
    before, marker, after = tail.partition("        proxy_pass http://127.0.0.1:8080;")
    if not marker or "}" in before or "proxy_bind" in before or "proxy_bind " in after.split("}", 1)[0]:
        raise ValueError("Unexpected direct upstream")
    return (opening + DIRECT_UPSTREAM + before
            + f"        proxy_bind {SOURCE};\n"
            + f"        proxy_pass http://{DIRECT}:{DIRECT_PORT};" + after)


def render_main(main):
    """Attach the direct observation socket to the already installed stream module."""
    if re.search(r"(?m)^\s*stream\s*\{", main):
        raise ValueError("Review the existing NGINX stream context before adding a relay")
    return main.rstrip() + f"""

stream {{
    server {{
        listen {DIRECT}:{DIRECT_PORT};
        allow {SOURCE};
        deny all;
        access_log off;
        proxy_pass 127.0.0.1:8080;
        proxy_connect_timeout 60s;
        proxy_timeout 120s;
    }}
}}
"""


def render_sensor(kit, state):
    config = yaml.safe_load(sensor_config(kit, state))
    addresses = config["vars"]["address-groups"]
    addresses["HOME_NET"] = addresses["HTTP_SERVERS"] = f"[{EGRESS}/32,{DIRECT}/32]"
    config["vars"]["port-groups"]["HTTP_PORTS"] = f"[{PORT},{DIRECT_PORT}]"
    capture = config["af-packet"][0]
    legs = []
    for address, port in ((EGRESS, PORT), (DIRECT, DIRECT_PORT)):
        legs.extend((
            f"(src host {SOURCE} and dst host {address} and dst port {port})",
            f"(src host {address} and src port {port} and dst host {SOURCE})",
        ))
    capture["bpf-filter"] = "tcp and (" + " or ".join(legs) + ")"
    config["capture"] = {"disable-offloading": False}
    for output in config["outputs"]:
        if "eve-log" in output:
            eve = output["eve-log"]
            eve["types"] = [entry for entry in eve["types"] if "alert" in entry]
        if "lua" in output:
            output["lua"]["scripts"] = ["post-tls-evidence.lua"]
    return "%YAML 1.1\n---\n" + yaml.safe_dump(config, sort_keys=False)


def rules_without_ingress(rules):
    """Keep the retired definition available as documentation and for lab history."""
    active = re.compile(r"^alert tcp .*\bsid:1000001;\s*rev:5;\s*\)$", re.MULTILINE)
    result, count = active.subn(lambda match: "# DISABLED_BY_POST_TLS_ARCHITECTURE " + match[0], rules)
    if count != 1:
        raise ValueError("Expected the reviewed TCP observation rule")
    return result
