"""Single event loop owns all state transitions. Each run has its own merge lock."""

import asyncio
import json
import shlex
import time
import uuid
from contextlib import suppress
from pathlib import Path

from .plan import MAX_TASKS, demo_children, demo_tasks, plan_prompt, string, validate, work_prompt
from .process import check_project, clean, codex, find_codex, git

ACTIVE = {"running", "queued", "checking", "merging", "planning"}
FINISHED = {"done", "failed", "stopped", "interrupted"}
DEMO_FILES = {
    "contract": ("contract.json", '{"block": ["id", "original", "edit", "version"]}'),
    "storage": ("storage.md", "원문은 변경하지 않고 사용자 수정본만 새 버전으로 저장합니다."),
    "stt": ("metrics.md", "평가 항목\n- 글자 오류율\n- 첫 응답 지연 시간\n- 전문용어 정확도"),
    "editor.blocks": (
        "blocks.json",
        '{"id":1,"original":"금요일 회의","edit":"금요일 주간 회의","version":2}',
    ),
    "editor.restore": ("suggestion.md", "복원 제안은 사용자 확인 후에만 수정본에 적용합니다."),
    "review": ("report.md", "공통 규격, 저장 규칙, 평가 지표, 편집과 복원 예제 확인 완료"),
}


def now():
    return int(time.time() * 1000)


def note(item, text):
    item.setdefault("events", []).append([now(), clean(str(text))[:3500]])
    item["events"] = item["events"][-70:]


def all_done(tasks):
    return all(t["status"] == "done" for t in tasks)


def check_files(names):
    if len(names.encode()) >= 1000000:
        raise ValueError("변경 파일 목록이 너무 커서 통합을 중지했습니다.")
    for name in names.split("\0"):
        if any(
            s in {".env", ".npmrc", "id_rsa", "id_ed25519", "credentials.json"}
            or (s.startswith(".env.") and s not in {".env.sample", ".env.example", ".env.template"})
            or s.endswith((".pem", ".p12", ".key"))
            for s in name.lower().split("/")
        ):
            raise ValueError(f"민감 파일 가능성으로 통합 보류 · {name}")


class Engine:
    def __init__(self, home, concurrency=6, delay=1.3):
        self.home = Path(home).expanduser().resolve()
        self.home.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.history = self.home / "runs"
        self.history.mkdir(exist_ok=True)
        self.projects = {}
        self.runs = {}
        self.changed = asyncio.Event()
        self.rev = time.time_ns() // 1000
        self.slots = asyncio.Semaphore(concurrency)
        self.delay = delay
        self.exe, self.version = find_codex()
        self.jobs = {}
        self.locks = {}
        self.branch_locks = {}
        paths = self.home / "projects.json"
        if paths.exists():
            self.projects = json.loads(paths.read_text())
        for f in sorted(self.history.glob("*/state.json")):
            r = json.loads(f.read_text())
            self.runs[r["id"]] = r
            if r["status"] not in FINISHED:
                r["status"] = "interrupted"
                r["ended"] = now()
                for t in r["tasks"]:
                    if t["status"] in ACTIVE:
                        t["status"] = "failed"
                        t["error"] = "서버가 종료됐습니다. 이전 작업 브랜치를 보존했습니다."
                note(r, "실행 중 서버 종료 · 검증된 병합을 확인한 뒤 다시 시도하세요.")
                self.save(r)

    def write(self, path, value):
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(value, ensure_ascii=False))
        tmp.replace(path)

    def save(self, r=None):
        if r:
            self.write(self.history / r["id"] / "state.json", r)
        self.rev += 1
        self.changed.set()
        self.changed = asyncio.Event()

    def change(self, r, item, msg="", **kw):
        item.update(kw)
        if msg:
            note(item, msg)
        self.save(r)

    async def snapshot(self, focus="", rev=None):
        if rev == str(self.rev):
            with suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.changed.wait(), 20)
        runs = sorted(self.runs.values(), key=lambda r: r["started"], reverse=True)
        selected = self.runs.get(focus) if focus else (runs[0] if runs else None)
        summaries = [
            {k: r[k] for k in ("id", "project", "title", "started", "status", "demo")} for r in runs
        ]
        return json.dumps(
            dict(
                rev=self.rev,
                projects=list(self.projects.values()),
                runs=summaries,
                run=selected,
                cli=self.version,
                available=bool(self.exe),
            ),
            ensure_ascii=False,
        )

    async def register(self, path):
        user_path = string(path, "프로젝트 경로", 2000)
        p = await asyncio.to_thread(lambda: Path(user_path).expanduser().resolve())
        if not p.is_dir():
            raise ValueError("프로젝트 폴더를 찾을 수 없습니다.")
        root = await asyncio.to_thread(Path(await git(p, "rev-parse", "--show-toplevel")).resolve)
        await git(root, "rev-parse", "--verify", "HEAD^{commit}")
        if root == self.home or self.home.is_relative_to(root):
            raise ValueError("관리 데이터가 있는 상위 폴더를 대상으로 사용할 수 없습니다.")
        key = str(root)
        if key not in self.projects:
            self.projects[key] = dict(path=key, name=root.name)
            self.write(self.home / "projects.json", self.projects)
            self.save()
        return self.projects[key]

    async def start(self, config, demo=False):
        rid = time.strftime("%y%m%d-") + uuid.uuid4().hex[:8]
        root = self.history / rid
        if demo:
            config = dict(
                title="회의록 편집 기능 개발",
                goal="의존성에 따라 팀을 배정하고 변경을 통합합니다.",
                tasks=demo_tasks(),
                parallel=3,
            )
            repo = root / "sample"
        else:
            repo = Path(self.projects[config["project"]]["path"])
            if not self.exe:
                raise ValueError("Codex CLI를 설치하세요.")
        title = string(config.get("title"), "실행 이름", 100)
        goal = string(config.get("goal", ""), "목표", 8000, True)
        verify = string(config.get("verify", ""), "검증 명령", 700, True)
        if verify and not shlex.split(verify):
            raise ValueError("검증 명령을 확인하세요.")
        parallel = config.get("parallel", 3)
        if type(parallel) is not int or not 1 <= parallel <= 6:
            raise ValueError("병렬 작업 수는 1~6 사이입니다.")
        tasks = validate(config["tasks"]) if "tasks" in config else []
        if not tasks and not goal:
            raise ValueError("목표를 입력하세요.")
        root.mkdir(mode=0o700, parents=True)
        if demo:
            repo.mkdir()
            await git(repo, "init", "-q", "-b", "main")
            (repo / "README.md").write_text("Agent Grove · 로컬 연습 저장소\n")
            await git(repo, "add", "README.md")
            await git(repo, "commit", "-qm", "Sample project")
        head = await git(repo, "rev-parse", "--verify", "HEAD^{commit}")
        branch = f"grove/{rid}/integration"
        await git(repo, "branch", branch, head)
        r = dict(
            id=rid,
            title=title,
            project="demo" if demo else str(repo),
            repo=str(repo),
            demo=demo,
            started=now(),
            ended=None,
            status="running",
            branch=branch,
            base=head,
            head=head,
            goal=goal,
            verify=verify,
            parallel=parallel,
            tasks=tasks,
            events=[],
            error="",
        )
        self.runs[rid] = r
        note(r, "통합 브랜치 생성 · " + head[:9])
        self.launch(r)
        return dict(id=rid)

    def launch(self, r):
        key = r["id"]
        self.locks[key] = asyncio.Lock()
        self.branch_locks.setdefault(r["repo"], asyncio.Lock())
        self.save(r)
        job = asyncio.create_task(self.run(r))
        self.jobs[key] = job
        job.add_done_callback(
            lambda finished: self.jobs.pop(key, None) if self.jobs.get(key) == finished else None
        )

    async def control(self, key, action):
        r = self.runs[key]
        if action == "stop" and r["status"] in {"running", "paused", "planning"}:
            self.change(r, r, "중단 요청", status="stopping")
            job = self.jobs[key]
            job.cancel()
            await asyncio.gather(job, return_exceptions=True)
            if r["status"] == "stopping":
                self.interrupt(r)
        elif action == "pause" and r["status"] == "running":
            self.change(
                r, r, "새 작업 배정 일시 정지 · 실행 중인 작업은 계속합니다.", status="paused"
            )
        elif action == "resume" and r["status"] == "paused":
            self.change(r, r, "배정 재개", status="running")
        elif action == "retry" and r["status"] in {"failed", "interrupted", "stopped"}:
            current = await git(r["repo"], "rev-parse", "refs/heads/" + r["branch"])
            if r["status"] not in {"failed", "interrupted", "stopped"}:
                raise ValueError("이미 실행 중입니다.")
            if current != r["head"]:
                pending = next(
                    (
                        t
                        for t in r["tasks"]
                        if t.get("candidate") == current and t["status"] != "done"
                    ),
                    None,
                )
                if not pending:
                    raise ValueError("통합 브랜치가 외부에서 변경되었습니다. 새 실행을 만드세요.")
                pending.update(status="done", merged=current, ended=now(), error="")
                r["head"] = current
            for t in r["tasks"]:
                if t["status"] != "done":
                    children = any(c["parent"] == t["id"] for c in r["tasks"])
                    t["status"] = "delegated" if children else "waiting"
                    if t.get("error"):
                        t["previous"] = t["error"]
                    for attr in ("worktree", "candidatePath"):
                        if t.get(attr):
                            note(t, "이전 작업 공간 보존 · " + t[attr])
                    for k in (
                        "error",
                        "candidate",
                        "ended",
                        "started",
                        "worktree",
                        "candidatePath",
                        "branch",
                        "commit",
                        "usage",
                        "threadId",
                    ):
                        t.pop(k, None)
            r.update(status="running", ended=None, error="")
            note(r, "완료된 작업을 유지하고 미완료 작업을 다시 배정합니다.")
            self.launch(r)
        else:
            raise ValueError("현재 상태에서는 사용할 수 없는 명령입니다.")
        return dict(id=key)

    def interrupt(self, r):
        for t in r["tasks"]:
            if t["status"] in ACTIVE | {"delegated", "waiting"}:
                t.update(status="stopped", ended=now())
        self.change(
            r,
            r,
            "작업 중단 · 기존 통합 결과와 미완료 작업 공간 보존",
            status="stopped",
            ended=now(),
        )

    def context(self, r, t):
        results = [r["goal"][:2400]]
        group = t
        by_id = {node["id"]: node for node in r["tasks"]}
        while group:
            if group != t:
                results.append(group["prompt"])
            for key in group["needs"]:
                node = by_id[key]
                results.append(f"{key} · {node['title']} · {node.get('result', '')[:1000]}")
            group = by_id.get(group["parent"])
        if t.get("previous"):
            results.append("이전 시도 실패 · 새 기준에서 다시 구현\n" + t["previous"][:1600])
        return "\n".join(results)[:13000]

    async def run(self, r):
        active = {}
        try:
            if not r["tasks"]:
                self.change(r, r, "총괄 에이전트가 저장소와 작업 의존성 분석 중", status="planning")

                def emit(msg="", **kw):
                    self.change(r, r, msg, **kw)

                async with self.slots:
                    # Plan against the exact committed snapshot, never the user's live checkout.
                    folder = self.history / r["id"] / ("plan-" + uuid.uuid4().hex[:8])
                    async with self.branch_locks[r["repo"]]:
                        await git(
                            r["repo"], "worktree", "add", "--detach", "-q", str(folder), r["base"]
                        )
                    emit("계획용 읽기 전용 작업 공간 준비", worktree=str(folder))
                    try:
                        items = await codex(
                            self.exe, folder, plan_prompt(r["goal"], "", True), emit, True
                        )
                    finally:
                        await self.release(r, folder, emit)
                if len(items) > 6:
                    raise ValueError("자동 계획은 한 번에 최대 6개 작업으로 나눠야 합니다.")
                tasks = validate(items)
                if sum(t["delegate"] for t in tasks) > 3:
                    raise ValueError("자동 계획의 팀장은 최대 3명입니다.")
                self.change(r, r, f"작업 {len(tasks)}개 배정", status="running", tasks=tasks)
            while True:
                for key in list(active):
                    if active[key].done():
                        await active.pop(key)
                self.propagate(r)
                if r["status"] != "paused":
                    by_id = {t["id"]: t for t in r["tasks"]}
                    for t in r["tasks"]:
                        if len(active) >= r["parallel"]:
                            break
                        if t["status"] == "waiting" and all_done([by_id[n] for n in t["needs"]]):
                            self.change(r, t, "실행 슬롯 대기", status="queued")
                            active[t["id"]] = asyncio.create_task(self.work(r, t))
                    if not active:
                        success = all_done(r["tasks"])
                        self.change(
                            r,
                            r,
                            "모든 작업 검증 및 통합 완료"
                            if success
                            else "실패한 작업과 선행 조건을 확인하세요.",
                            status="done" if success else "failed",
                            ended=now(),
                        )
                        return
                await asyncio.sleep(0.09)
        except asyncio.CancelledError:
            for child in active.values():
                child.cancel()
            await asyncio.gather(*active.values(), return_exceptions=True)
            self.interrupt(r)
        except Exception as exc:
            for child in active.values():
                child.cancel()
            await asyncio.gather(*active.values(), return_exceptions=True)
            self.change(r, r, str(exc), status="failed", error=clean(str(exc)), ended=now())

    def propagate(self, r):
        by_id = {t["id"]: t for t in r["tasks"]}
        changed = True
        while changed:
            changed = False
            for t in by_id.values():
                if t["status"] == "delegated":
                    children = [n for n in by_id.values() if n["parent"] == t["id"]]
                    if children and all(
                        c["status"] in {"failed", "blocked", "done"} for c in children
                    ):
                        result = "\n".join(
                            c["title"] + " · " + (c.get("result") or c.get("error", ""))[:500]
                            for c in children
                        )
                        state = "done" if all_done(children) else "failed"
                        self.change(
                            r, t, "하위 작업 취합 완료", status=state, result=result, ended=now()
                        )
                        changed = True
                elif t["status"] == "waiting":
                    failed = [n for n in t["needs"] if by_id[n]["status"] in {"failed", "blocked"}]
                    if failed:
                        self.change(
                            r, t, "선행 실패 · " + ", ".join(failed), status="blocked", ended=now()
                        )
                        changed = True

    async def work(self, r, t):
        async with self.slots:

            def emit(msg="", **kw):
                self.change(r, t, msg, **kw)

            try:
                attempt = t["attempt"] + 1
                emit(
                    "팀장에게 작업 분배 요청" if t["delegate"] else "작업자 배정",
                    started=now(),
                    status="planning" if t["delegate"] else "running",
                    attempt=attempt,
                    result="",
                    diff="",
                    files="",
                )
                context = self.context(r, t)
                directory = self.history / r["id"]
                folder = directory / (t["id"] + "-" + str(attempt))
                branch = f"grove/{r['id']}/{t['id']}-{attempt}"
                async with self.branch_locks[r["repo"]]:
                    base = r["head"]
                    await git(r["repo"], "worktree", "add", "-q", "-b", branch, str(folder), base)
                emit(
                    f"격리된 작업 공간 준비 · {base[:9]}",
                    worktree=str(folder),
                    branch=branch,
                    base=base,
                )
                if t["delegate"]:
                    if r["demo"]:
                        await asyncio.sleep(self.delay)
                        items = demo_children()
                    else:
                        items = await codex(
                            self.exe, folder, plan_prompt(t["prompt"], context, False), emit, True
                        )
                    if len(items) > 6:
                        raise ValueError("팀별 하위 작업은 최대 6개까지 자동 배정할 수 있습니다.")
                    children = validate(items, t["id"], False)
                    if len(r["tasks"]) + len(children) > MAX_TASKS:
                        raise ValueError("실행당 작업 수 제한을 초과했습니다.")
                    await self.release(r, folder, emit)
                    r["tasks"].extend(children)
                    emit(f"하위 에이전트 {len(children)}명에게 배정", status="delegated")
                    return
                if r["demo"]:
                    result = await self.demo(t, folder, emit)
                else:
                    result = await codex(self.exe, folder, work_prompt(t, context), emit)
                emit("변경 파일 수집", result=result)
                if (
                    await git(folder, "rev-parse", "HEAD") != base
                    or await git(folder, "branch", "--show-current") != branch
                ):
                    raise ValueError("작업자가 Git 기준점을 변경하여 자동 병합을 중지했습니다.")
                pending = await git(
                    folder,
                    "ls-files",
                    "--others",
                    "--modified",
                    "--exclude-standard",
                    "-z",
                    limit=1000001,
                )
                check_files(pending)
                await git(folder, "add", "-A", "--", ".")
                files = await git(folder, "diff", "--cached", "--name-only", "-z", limit=1000001)
                if files:
                    check_files(files)
                    diff = await git(folder, "diff", "--cached", "--stat")
                    emit("변경 파일 검사", files=files.replace("\0", "\n"), diff=diff)
                    await git(folder, "diff", "--cached", "--check")
                    await git(folder, "commit", "-qm", f"{t['id']} · {t['title']}")
                commit = await git(folder, "rev-parse", "HEAD")
                emit("통합 순서 대기", status="merging", commit=commit)
                async with self.locks[r["id"]]:
                    await self.merge(r, t, directory, commit, emit)
                await self.release(r, folder, emit)
            except Exception as exc:
                if t["status"] != "done":
                    emit(str(exc), status="failed", error=clean(str(exc))[:3500], ended=now())
                    self.change(r, r, f"{t['title']} 실패")
                else:
                    emit("작업 공간 보존 · " + str(exc))

    async def release(self, r, folder, emit):
        try:
            async with self.branch_locks[r["repo"]]:
                await git(r["repo"], "worktree", "remove", str(folder))
            emit("작업 공간 정리", worktree="")
        except RuntimeError:
            emit("남은 변경으로 작업 공간 보존")

    async def demo(self, t, folder, emit):
        await asyncio.sleep(self.delay)
        name, content = DEMO_FILES[t["id"]]
        emit("예제 파일 작성 · " + name)
        if t["id"] == "review":
            for filename, expected in list(DEMO_FILES.values())[:-1]:
                if (folder / filename).read_text().strip() != expected:
                    raise RuntimeError("예제 검증 실패 · " + filename)
        (folder / name).write_text(content + "\n")
        await asyncio.sleep(self.delay)
        return name + " 작성 완료\n" + content

    async def merge(self, r, t, directory, commit, emit):
        old = r["head"]
        candidate = directory / (t["id"] + "-verify-" + str(t["attempt"]))
        repo = r["repo"]
        async with self.branch_locks[repo]:
            await git(repo, "worktree", "add", "--detach", "-q", str(candidate), old)
        emit("최신 통합본과 병합 검사", candidatePath=str(candidate))
        if commit != t["base"]:
            rc, out, err = await git(
                candidate, "merge", "--no-ff", "--no-edit", commit, check=False
            )
            if rc:
                conflicts = await git(candidate, "diff", "--name-only", "--diff-filter=U")
                raise RuntimeError("병합 실패 · " + (conflicts or err or out))
        new = await git(candidate, "rev-parse", "HEAD")
        emit("병합 후보 검증 중", status="checking")
        await git(candidate, "diff", "--check", old, new)
        check = await check_project(candidate, shlex.split(r["verify"]), emit)
        if await git(candidate, "rev-parse", "HEAD") != new or await git(
            candidate, "status", "--porcelain", "--untracked-files=no"
        ):
            raise ValueError("검증 중 추적 파일 또는 HEAD가 변경됐습니다.")
        ref = "refs/heads/" + r["branch"]
        if ("branch " + ref) in (
            await git(repo, "worktree", "list", "--porcelain", limit=500000)
        ).splitlines():
            raise ValueError("통합 브랜치가 다른 작업 공간에서 사용 중입니다.")
        emit(check, candidate=new)
        await git(repo, "update-ref", ref, new, old)
        # Persist the new head and task completion as one snapshot.
        r["head"] = new
        msg = "병합 완료" if commit != t["base"] else "변경 없음 · 결과 취합"
        note(r, t["title"] + " · " + msg)
        emit(msg + " · " + new[:9], status="done", merged=new, ended=now())
        await self.release(
            r, candidate, lambda msg, **kw: emit(msg, candidatePath="") if kw else emit(msg)
        )
