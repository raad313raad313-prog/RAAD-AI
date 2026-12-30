import unittest

from app import monitoring


class Monitoring(unittest.TestCase):
    def test_counts_and_alerts(self):
        monitoring.counts.clear()
        for code in (200, 401, 429, 500):
            monitoring.note(code)
        self.assertEqual(dict(monitoring.counts),
                         {"requests": 4, "denied": 1, "rate_limited": 1, "server_errors": 1})
        self.assertEqual(monitoring.alerts({}, {}), [])
        self.assertEqual(len(monitoring.alerts({"login_failed": 20}, {"refresh_reuse": 1})), 2)
