import asyncio
import base64
import unittest

from app import ratelimit, security_core as core


class Core(unittest.TestCase):
    def test_totp_vector_replay_and_invalid(self):
        secret = base64.b32encode(b"12345678901234567890").decode()
        self.assertEqual(core.totp(secret, 1), "287082")  # RFC 6238, T=59
        self.assertEqual(core.match_step(secret, "287082", 59, 0), 1)
        self.assertIsNone(core.match_step(secret, "287082", 59, 1))  # replay
        self.assertIsNone(core.match_step(secret, "000000", 59, 0))
        self.assertIsNone(core.match_step(secret, "287082", 600, 0))  # expired

    def test_recovery_and_csrf(self):
        codes = core.recovery_codes()
        self.assertEqual(len(set(codes)), 10)
        self.assertEqual(core.code_hash(codes[0].upper() + " "), core.code_hash(codes[0]))
        self.assertNotEqual(core.csrf_token("k", "a"), core.csrf_token("k", "b"))

    def test_rate_limits_shared_and_fallback(self):
        class Shared:
            n = 0

            async def eval(self, *args):
                Shared.n += 1
                return Shared.n

        class Down:
            async def eval(self, *args):
                raise ConnectionError

        def hits(client, count):
            ratelimit.windows.clear()

            async def go():
                return [await ratelimit.allow("ip", "/auth/register", client) for _ in range(count)]
            return asyncio.run(go())
        self.assertEqual(hits(Shared(), 9), [True] * 8 + [False])
        self.assertEqual(hits(Shared(), 1), [False])  # another instance sees the same counter
        self.assertEqual(hits(Down(), 9), [True] * 8 + [False])
