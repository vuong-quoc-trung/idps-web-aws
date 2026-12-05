"""Enable the V4 private mirror on the existing direct Student API leg."""
from post_tls import DIRECT_UPSTREAM

DIRECT_MIRROR = """        set $r35_id $request_id;
        set $r35_method $request_method;
        set $r35_target $request_uri;
        set $r35_dispatch $msec;
        set $r35_api 1;
        mirror /_idps_https_projection;
        mirror_request_body off;
"""


def render_direct_mirror(site):
    if site.count(DIRECT_UPSTREAM) != 1 or DIRECT_UPSTREAM + DIRECT_MIRROR in site:
        raise ValueError("Expected the verified, unmodified Student API direct branch")
    return site.replace(DIRECT_UPSTREAM, DIRECT_UPSTREAM + DIRECT_MIRROR, 1)
