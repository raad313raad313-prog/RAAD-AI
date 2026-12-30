import asyncio
import unittest

from app import ops, ratelimit


class Ops(unittest.TestCase):
    def call(self, headers, chunks, limit=5):
        sent, seen = [], []
        queue = [{"type": "http.request", "body": c, "more_body": i < len(chunks) - 1} for i, c in enumerate(chunks)]

        async def app(scope, receive, send):
            while queue_left():
                seen.append((await receive())["body"])

        def queue_left():
            return len(seen) < len(chunks)

        async def receive():
            return queue.pop(0)

        async def send(message):
            sent.append(message)
        asyncio.run(ops.BodyLimit(app, limit)({"type": "http", "method": "POST", "headers": headers}, receive, send))
        return (sent[0]["status"] if sent else None), seen

    def test_body_limit(self):
        self.assertEqual(self.call([(b"content-length", b"6")], [b"123456"])[0], 413)
        self.assertEqual(self.call([], [b"123", b"456"])[0], 413)
        self.assertEqual(self.call([], [b"12", b"34"]), (None, [b"12", b"34"]))

    def test_config_warnings_hide_values(self):
        found = ops.config_problems({"APP_ENV": "production", "JWT_SECRET_KEY": "hunter2"})
        self.assertTrue(found)
        self.assertNotIn("hunter2", " ".join(found))
        self.assertEqual(ops.config_problems({}), [])

    def test_polling_is_not_counted_as_ai(self):
        self.assertEqual(ratelimit.classify("/api/jobs/5")[0], "general")
        self.assertEqual(ratelimit.classify("/chats")[0], "general")
        self.assertEqual(ratelimit.classify("/api/browser/5/screen")[0], "general")
        self.assertEqual(ratelimit.classify("/chat/stream")[0], "ai")
