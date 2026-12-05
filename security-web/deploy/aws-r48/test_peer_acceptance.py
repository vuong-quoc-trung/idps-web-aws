import unittest
from unittest.mock import patch

import peer_acceptance_actuator as actor


class PeerAcceptanceTest(unittest.TestCase):
    def test_only_absolute_deadline_and_fixed_verbs(self):
        now = 1_800_000_000_000
        for ttl in (1, 60_000, 900_000):
            self.assertEqual(actor.request(f"BLOCK {now + ttl}\n".encode(), now), ("BLOCK", ttl))
        for line in (b"BLOCK 127.0.0.1 900\n", b"BLOCK 900\n", b"UNBLOCK 10.254.63.2\n",
                     f"BLOCK {now}\n".encode(), f"BLOCK {now + 900_001}\n".encode()):
            with self.assertRaises(ValueError):
                actor.request(line, now)

    def test_kernel_scope(self):
        self.assertIn('hook output', actor.RULES)
        self.assertNotIn('hook input', actor.RULES)
        self.assertIn(f'oifname "{actor.NS}" ip saddr {actor.PEER} ip daddr {actor.SERVER} tcp dport 443', actor.RULES)
        with patch.object(actor, 'run', return_value='{"nftables":[{"set":{"elem":["192.0.2.9"]}}]}'):
            with self.assertRaises(ValueError):
                actor.active()
