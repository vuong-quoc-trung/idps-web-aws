#!/bin/bash
# Operator entry point for the owner-approved private peer only.
set -Eeuo pipefail
[[ $EUID == 0 ]] || exit 1
export SYSTEMD_PAGER=cat
dir=/run/websentinel-peer-acceptance
unit=websentinel-r47-security.service
actor=websentinel-peer-acceptance.service
drop=/run/systemd/system/$unit.d/zzzzzzz-peer-acceptance.conf
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
ctl=$here/peer_acceptance.sh
sql(){ runuser -u postgres -- psql -XAt -v ON_ERROR_STOP=1 -d ws_r47_security -c "$1"; }
mode(){ python3 - "$(systemctl show "$unit" -p MainPID --value)" <<'PY'
import sys
from pathlib import Path
e=dict(v.split(b'=',1) for v in Path('/proc/'+sys.argv[1]+'/environ').read_bytes().split(b'\0') if b'=' in v)
print(e.get(b'AUTO_BLOCK',b'unknown').decode(),e.get(b'ENFORCEMENT_MODE',b'unknown').decode())
PY
}
net(){ ip netns exec ws-c2-peer "$@"; }
healthy(){ for _ in {1..20};do [[ $(curl -s --max-time 1 -o /dev/null -w '%{http_code}' http://127.0.0.1:3000/api/audit || true) == 401 ]] && return 0;sleep .5;done;return 1; }
off(){
    # Remove entry point first. Drop only the table owned by the dedicated namespace helper.
    rm -f "$dir/receipt.json" "$drop"
    systemctl stop "$actor" 2>/dev/null || true
    if net nft list table inet ws_peer_acceptance >/dev/null 2>&1;then
        echo 'Private test table still exists; verify namespace before recovery' >&2; return 1
    fi
    systemctl daemon-reload
    if [[ $(mode 2>/dev/null || true) != 'false MANUAL' ]];then systemctl restart "$unit";fi
    healthy && [[ $(mode) == 'false MANUAL' ]] || return 1
    sql "BEGIN; UPDATE firewall_actions SET status='ERROR',completed_at=now(),details='Operator disarmed scoped acceptance' WHERE source='AUTO_PEER_TEST' AND status='PENDING'; UPDATE blocked_ips SET active=false,unblocked_at=now() WHERE ip='10.254.63.2'::inet AND active AND reason LIKE 'owner-fixture:%'; COMMIT;" >/dev/null
    systemctl stop websentinel-peer-disarm.timer 2>/dev/null || true
    echo 'AUTO_BLOCK=false MANUAL'
}
case "${1:-}" in
on)
    [[ ! -e "$drop" && $(mode) == 'false MANUAL' && $(sql "select (select count(*) from firewall_actions where status='PENDING')+(select count(*) from blocked_ips where active and expires_at>now())") == 0 ]] || exit 2
    # The manual actuator verifies host route, VPC safeguards and the peer veth pair.
    python3 -IB - "$here/scoped_actuator.py" <<'PY'
import json,runpy,sys
m=runpy.run_path(sys.argv[1]);scope=json.loads(m['SCOPE'].read_text())
assert m['identity'](verify_peer=True)==scope['identity'] and m['fingerprint']()==scope['table']
s,=(i['set'] for i in json.loads(m['nft']('-j','list','set',*m['SET']))['nftables'] if 'set' in i)
assert not s.get('elem')
PY
    install -d -o root -g root -m755 "$dir" "$(dirname "$drop")"
    [[ ! -L "$dir" && ! -e "$dir/peer.sock" && ! -e "$dir/receipt.json" ]]
    [[ -r "$here/peer_acceptance_actuator.py" ]]
    trap 'r=$?; trap - ERR; off; exit "$r"' ERR
    systemd-run --collect --quiet --unit="$actor" -p NetworkNamespacePath=/run/netns/ws-c2-peer \
      -p CapabilityBoundingSet="CAP_NET_ADMIN CAP_CHOWN" -p NoNewPrivileges=yes -p RestrictNamespaces=yes \
      -p ProtectSystem=strict -p ReadWritePaths="$dir" -p ProtectHome=yes -p RuntimeMaxSec=23min \
      /usr/bin/python3 -IB "$here/peer_acceptance_actuator.py"
    for _ in {1..25};do [[ -S "$dir/peer.sock" ]] && break;sleep .2;done
    test -S "$dir/peer.sock"
    systemd-run --quiet --collect --unit=websentinel-peer-disarm --on-active=22min --timer-property=AccuracySec=1s /bin/bash "$ctl" off
    printf '%s\n' 'AUTO_BLOCK=true' 'ENFORCEMENT_MODE=MANUAL' 'WS_AWS_MANUAL_PUBLIC_IPV4=0' 'WS_AWS_PEER_ACCEPTANCE=1' > "$dir/mode.env"
    printf '[Service]\nEnvironmentFile=%s/mode.env\n' "$dir" > "$drop"
    systemctl daemon-reload
    systemctl restart "$unit"
    healthy && [[ $(mode) == 'true MANUAL' ]] || { off; exit 1; }
    trap - ERR
    echo 'AUTO_BLOCK=true scope=existing-private-peer-only'
    ;;
off) off ;;
ban|expiry-control|unblock)
    [[ $(mode) == 'true MANUAL' && -S "$dir/peer.sock" && -f "$drop" ]]
    python3 - "$dir" "$1" <<'PY'
from datetime import datetime,timezone
from pathlib import Path
import json,sys,uuid
d=Path(sys.argv[1]);key=uuid.uuid4().hex
row=dict(id=key,issued=datetime.now(timezone.utc).isoformat(),operation={'ban':'AUTO_BAN','expiry-control':'EXPIRY_CONTROL','unblock':'UNBLOCK'}[sys.argv[2]],rule='SQLI',peer='10.254.63.2')
p=d/(key+'.next');p.write_text(json.dumps(row));p.chmod(0o644);p.replace(d/'receipt.json');print(key)
PY
    ;;
*) echo 'Usage: peer_acceptance.sh on|ban|expiry-control|unblock|off' >&2;exit 2;;
esac
