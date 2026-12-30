import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from grove.engine import Engine
from grove.plan import validate
from grove.process import codex, command, git


def job(key, *needs, delegate=False):
    return {
        "id": key,
        "title": key,
        "prompt": "Implement " + key,
        "delegate": delegate,
        "needs": list(needs),
    }


class PlanTests(unittest.TestCase):
    def test_reject_bad_plans(self):
        for entries in [
            [],
            [job("bad/path")],
            [job("x"), job("x")],
            [job("a", "b")],
            [job("a", "b"), job("b", "a")],
            [job("a", "a")],
            [dict(job("task"), verify="anything")],
            [job("integration")],
        ]:
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                validate(entries)

    def test_nested_dependencies_are_scoped(self):
        nodes = validate([job("x"), job("y", "x", delegate=True)], "team", False)
        self.assertEqual(nodes[1]["needs"], ["team.x"])
        self.assertFalse(nodes[1]["delegate"])


class Trials(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.repo = self.base / "project with spaces"
        self.repo.mkdir()
        await git(self.repo, "init", "-qb", "main")
        (self.repo / "data").write_text("original\n")
        await git(self.repo, "add", "data")
        await git(self.repo, "commit", "-qm", "base")
        self.original = await git(self.repo, "rev-parse", "HEAD")
        self.fake = patch("grove.engine.find_codex", return_value=("test", "test version"))
        self.fake.start()
        self.addCleanup(self.fake.stop)
        self.engine = Engine(self.base / "home", delay=0.03)
        self.p = await self.engine.register(str(self.repo))

    async def asyncTearDown(self):
        for key in list(self.engine.jobs):
            if not self.engine.jobs[key].done():
                await self.engine.control(key, "stop")
        self.assertEqual(await git(self.repo, "rev-parse", "HEAD"), self.original)
        self.assertEqual(await git(self.repo, "branch", "--show-current"), "main")
        self.assertEqual((self.repo / "data").read_text(), "original\n")

    async def start(self, tasks=None, **kwargs):
        data = dict(project=self.p["path"], title="test", goal="test only", **kwargs)
        if tasks is not None:
            data["tasks"] = tasks
        key = (await self.engine.start(data))["id"]
        return self.engine.runs[key]

    async def finish(self, r):
        if r["id"] in self.engine.jobs:
            await asyncio.wait_for(self.engine.jobs[r["id"]], 30)

    async def test_demo_live_parallel_gates_restart(self):
        key = (await self.engine.start({}, True))["id"]
        r = self.engine.runs[key]
        snap = json.loads(await self.engine.snapshot(key, str(self.engine.rev)))
        self.assertEqual(snap["run"]["status"], "running")
        await self.finish(r)
        tasks = {t["id"]: t for t in r["tasks"]}
        self.assertEqual(r["status"], "done")
        self.assertEqual(len(tasks), 7)
        self.assertLess(tasks["stt"]["started"], tasks["contract"]["ended"])
        self.assertGreaterEqual(tasks["storage"]["started"], tasks["contract"]["ended"])
        self.assertGreaterEqual(tasks["review"]["started"], tasks["editor.restore"]["ended"])
        self.assertEqual(tasks["editor.restore"]["parent"], "editor")
        self.assertIn("report.md", await git(r["repo"], "ls-tree", "--name-only", r["branch"]))
        self.assertEqual(
            (await git(r["repo"], "worktree", "list", "--porcelain")).count("worktree "), 1
        )
        restarted = Engine(self.base / "home")
        self.assertEqual(restarted.runs[key]["head"], r["head"])

    async def test_cli_adapter_events_and_schema(self):
        binary = self.base / "fixture"
        binary.write_text("""#!/usr/bin/env python3
import json, sys
from pathlib import Path
plan="--output-schema" in sys.argv
assert sys.argv[sys.argv.index("--sandbox")+1]==("read-only" if plan else "workspace-write")
assert sys.stdin.read()
print(json.dumps({"type":"thread.started","thread_id":"sample"}))
print(json.dumps({"type":"item.completed","item":{"type":"reasoning","text":"PRIVATE"}}))
print(json.dumps({"type":"turn.completed","usage":{"input_tokens":8}}))
result=json.dumps({"tasks":[{"id":"a"}]}) if plan else "file written"
Path(sys.argv[sys.argv.index("-o")+1]).write_text(result)
""")
        binary.chmod(0o700)
        events = []

        def event(msg, **kw):
            events.append([msg, kw])

        self.assertEqual(await codex(str(binary), self.repo, "hi", event, True), [{"id": "a"}])
        self.assertEqual(await codex(str(binary), self.repo, "hi", event), "file written")
        self.assertNotIn("PRIVATE", str(events))
        self.assertEqual(events[0][1]["threadId"], "sample")

    async def test_auto_plan_group_with_one_slot(self):
        async def agent(exe, cwd, prompt, emit, planning=False):
            if planning:
                if "Implement lead" in prompt:
                    return [job("x"), job("y", "x")]
                return [job("lead", delegate=True), job("end", "lead")]
            if "Implement end" in prompt:
                self.assertTrue((cwd / "y").exists())
                self.assertIn("finished y", prompt)
                return "reviewed"
            name = "y" if "Implement y" in prompt else "x"
            if name == "y":
                self.assertTrue((cwd / "x").exists())
            (cwd / name).write_text("ok\n")
            return "finished " + name

        with patch("grove.engine.codex", agent):
            r = await self.start(parallel=1)
            await self.finish(r)
        self.assertEqual(r["status"], "done", r["events"])
        self.assertEqual([t["id"] for t in r["tasks"]], ["lead", "end", "lead.x", "lead.y"])

    async def test_conflict_does_not_move_ref_and_retry_resumes(self):
        seen = []
        ready = asyncio.Event()

        async def race(exe, cwd, prompt, emit):
            name = "a" if "Implement a" in prompt else "b"
            seen.append(name)
            if len(seen) == 2:
                ready.set()
            await asyncio.wait_for(ready.wait(), 3)
            (cwd / "data").write_text(name + "\n")
            return name

        with patch("grove.engine.codex", race):
            r = await self.start([job("a"), job("b"), job("after", "a", "b")])
            await self.finish(r)
        self.assertEqual(sorted(t["status"] for t in r["tasks"]), ["blocked", "done", "failed"])
        good = next(t for t in r["tasks"] if t["status"] == "done")
        bad = next(t for t in r["tasks"] if t["status"] == "failed")
        self.assertIn("병합 실패", bad["error"])
        self.assertEqual(await git(self.repo, "rev-parse", r["branch"]), good["merged"])

        async def fix(exe, cwd, prompt, emit):
            (cwd / "fixed").write_text("ok\n")
            return "ok"

        with patch("grove.engine.codex", fix):
            await self.engine.control(r["id"], "retry")
            await self.finish(r)
        self.assertEqual(r["status"], "done")
        self.assertEqual(good["attempt"], 1)
        self.assertEqual(bad["attempt"], 2)

    async def test_failed_verification_blocks_only_dependents(self):
        async def agent(exe, cwd, prompt, emit):
            name = "bad" if "Implement bad" in prompt else "good"
            (cwd / name).write_text("test\n")
            return name

        async def check(cwd, argv, emit):
            if (cwd / "bad").exists():
                raise RuntimeError("check failed")
            return "ok"

        with patch("grove.engine.codex", agent), patch("grove.engine.check_project", check):
            r = await self.start([job("bad"), job("dependent", "bad"), job("other")])
            await self.finish(r)
        self.assertEqual([t["status"] for t in r["tasks"]], ["failed", "blocked", "done"])
        files = await git(self.repo, "ls-tree", "--name-only", r["branch"])
        self.assertNotIn("bad", files)
        self.assertIn("good", files)

    async def test_abort_pause_and_cancel(self):
        started = asyncio.Event()

        async def wait(exe, cwd, prompt, emit):
            started.set()
            await command([sys.executable, "-c", "import time;time.sleep(30)"], cwd)

        with patch("grove.engine.codex", wait):
            r = await self.start([job("a"), job("b")], parallel=1)
            await asyncio.wait_for(started.wait(), 3)
            await self.engine.control(r["id"], "pause")
            await asyncio.sleep(0.1)
            self.assertEqual(r["tasks"][1]["status"], "waiting")
            await self.engine.control(r["id"], "resume")
            await asyncio.wait_for(self.engine.control(r["id"], "stop"), 5)
        self.assertEqual(r["status"], "stopped")
        self.assertEqual(r["head"], r["base"])

    async def test_no_external_ref_overwrite(self):
        async def worker(exe, cwd, prompt, emit):
            (cwd / "file").write_text("new\n")
            alt = await git(self.repo, "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "external")
            await git(self.repo, "update-ref", "refs/heads/" + r["branch"], alt)
            return "unexpected move"

        with patch("grove.engine.codex", worker):
            r = await self.start([job("x")])
            await self.finish(r)
        self.assertEqual(r["status"], "failed")
        self.assertEqual(await git(self.repo, "log", "-1", "--format=%s", r["branch"]), "external")

    async def test_multiple_runs_keep_separate_integration_heads(self):
        async def worker(exe, cwd, prompt, emit):
            text = "red" if "Implement red" in prompt else "blue"
            (cwd / "data").write_text(text + "\n")
            return text

        with patch("grove.engine.codex", worker):
            first, second = await asyncio.gather(
                self.start([job("red")]), self.start([job("blue")])
            )
            await asyncio.gather(self.finish(first), self.finish(second))
        self.assertNotEqual(first["head"], second["head"])
        for run, color in [(first, "red"), (second, "blue")]:
            self.assertEqual(run["status"], "done")
            self.assertEqual(await git(self.repo, "show", run["branch"] + ":data"), color)

    async def test_secrets_fail_closed(self):
        async def worker(exe, cwd, prompt, emit):
            (cwd / ".env").write_text("fake\n")
            return "no"

        with patch("grove.engine.codex", worker):
            r = await self.start([job("x")])
            await self.finish(r)
        self.assertEqual(r["status"], "failed")
        self.assertEqual(r["head"], r["base"])


if __name__ == "__main__":
    unittest.main()
