import asyncio
import unittest

from app.orchestrator import MAX_CALLS, Registry, Tool, calculate, needs, parse_plan, run_plan

IDS = {"analyst", "coder", "critic"}


def run(plan, ask, tool=None):
    return asyncio.run(run_plan("goal", plan, ask, tool, lambda *a: None, IDS))


async def fine(system, content):
    return '{"ok": true}' if "verifier" in system else "answer"


class Orchestrator(unittest.TestCase):
    def test_plan_is_bounded_and_acyclic(self):
        plan = parse_plan('[{"agent":"nobody","task":"t","after":[9]}]' , "g", IDS)
        self.assertEqual((plan[0]["agent"], needs(plan, 0)), ("analyst", set()))
        self.assertEqual(len(parse_plan("garbage", "g", IDS)), 1)

    def test_schema_approval_and_errors(self):
        written, reg = [], Registry()
        reg.add(Tool("save", "", {"v": 5}, lambda uid, v: written.append((uid, v)), sensitive=True))
        reg.add(Tool("boom", "", {}, lambda uid: 1 / 0))

        async def no(_):
            return False

        async def yes(_):
            return True
        call = lambda *a: asyncio.run(reg.call(*a))
        self.assertEqual(call("save", {"v": "x"}, 1, no)["status"], "rejected")
        self.assertEqual(call("save", {"v": "toolong"}, 1, yes)["status"], "invalid")
        self.assertEqual(call("save", {"v": "x", "user_id": "2"}, 1, yes)["status"], "invalid")
        self.assertEqual(written, [])
        self.assertEqual(call("save", {"v": "x"}, 1, yes)["status"], "ok")
        self.assertEqual(written, [(1, "x")])
        self.assertEqual(call("boom", {}, 1, yes), {"status": "error", "output": "The tool failed"})
        self.assertRaises(ValueError, reg.add, reg["boom"])

    def test_calculator_rejects_code(self):
        self.assertEqual(calculate("2*(3+4)"), 14)
        for bad in ("__import__('os')", "9**9**9", "a+1"):
            with self.assertRaises((ValueError, KeyError)):
                calculate(bad)

    def test_failed_dependency_is_skipped_and_reported(self):
        async def tool(name, args):
            return {"status": "error", "output": "The tool failed"}
        plan = [{"tool": "x", "args": {}, "after": []}, {"agent": "coder", "task": "t", "after": [1]},
                {"agent": "critic", "task": "u", "after": []}]
        out = run(plan, fine, tool)
        self.assertEqual(out["status"], "partial")
        self.assertIn("skipped", out["result"])

    def test_fallback_and_total_failure(self):
        async def coder_down(system, content):
            if "coder specialist" in system:
                raise RuntimeError
            return await fine(system, content)

        async def down(system, content):
            raise RuntimeError("secret")
        plan = [{"agent": "coder", "task": "t"}]
        self.assertEqual(run(plan, coder_down)["status"], "completed")
        out = run(plan, down)
        self.assertEqual(out["status"], "failed")
        self.assertNotIn("secret", out["result"])

    def test_delegation_cannot_loop(self):
        calls = []

        async def always(system, content):
            calls.append(system)
            return 'DELEGATE: [{"agent":"critic","task":"again"}]'
        run([{"agent": "coder", "task": "t"}] * 6, always)
        self.assertLessEqual(len(calls), MAX_CALLS + 2)  # plus synthesis and verification

    def test_verifier_rejection_is_not_success(self):
        async def ask(system, content):
            return '{"ok": false, "issues": "wrong"}' if "verifier" in system else "answer"
        self.assertEqual(run([{"agent": "coder", "task": "t"}], ask)["status"], "partial")


if __name__ == "__main__":
    unittest.main()
