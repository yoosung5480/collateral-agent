"""Cancellable commands, Codex JSONL events and bounded diagnostic output."""

import asyncio
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

from .plan import SCHEMA

APP_CLI = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
SAFE_VARS = {
    "PATH",
    "HOME",
    "USER",
    "LOGNAME",
    "SHELL",
    "TMPDIR",
    "LANG",
    "LC_ALL",
    "SYSTEMROOT",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "XDG_CACHE_HOME",
    "XDG_CONFIG_HOME",
    "DEVELOPER_DIR",
}
GIT = [
    "git",
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "commit.gpgSign=false",
    "-c",
    "user.name=Agent Grove",
    "-c",
    "user.email=grove@localhost",
    "-c",
    "core.quotePath=false",
    "-c",
    "core.fsmonitor=false",
    "-c",
    "protocol.file.allow=never",
]


def env(agent=False):
    keys = SAFE_VARS | (
        {"CODEX_HOME", "CODEX_API_KEY", "OPENAI_API_KEY", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY"}
        if agent
        else set()
    )
    return {
        **{k: v for k, v in os.environ.items() if k in keys},
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_EDITOR": "true",
        "GIT_MERGE_AUTOEDIT": "no",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def find_codex():
    candidates = (
        [os.environ["GROVE_CODEX"]]
        if os.getenv("GROVE_CODEX")
        else [APP_CLI, shutil.which("codex")]
    )
    for exe in candidates:
        if exe and Path(exe).is_file():
            try:
                version = subprocess.check_output(
                    [exe, "--version"],
                    timeout=10,
                    env=env(True),
                    stderr=subprocess.DEVNULL,
                    text=True,
                ).strip()
                return str(Path(exe).absolute()), version
            except (OSError, subprocess.SubprocessError):
                pass
    return "", "Codex CLI를 찾지 못했습니다"


def clean(text):
    text = re.sub(
        r"(?i)(?:sk-[a-z0-9_-]{12,}|bearer\s+[^\s]+|(?:password|api[_-]?key|token)=[^\s]+)",
        "[masked]",
        text,
    )
    return text.replace("\x00", "")


async def command(
    args, cwd, *, msg=None, lines=None, timeout=120, custom_env=None, check=True, limit=18000
):
    proc = await asyncio.create_subprocess_exec(
        *args,
        cwd=cwd,
        env=custom_env or env(),
        start_new_session=True,
        stdin=asyncio.subprocess.PIPE if msg else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    async def read(stream, callback):
        buf = b""
        tail = b""
        while chunk := await stream.read(65536):
            tail = (tail + chunk)[-limit:]
            if callback:
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    callback(line.decode(errors="replace"))
                if len(buf) > 4_000_000:
                    buf = b""
        if callback and buf:
            callback(buf.decode(errors="replace"))
        return tail.decode(errors="replace").strip()

    async def run():
        if msg:
            proc.stdin.write(msg.encode())
            await proc.stdin.drain()
            proc.stdin.close()
        out, err = await asyncio.gather(read(proc.stdout, lines), read(proc.stderr, None))
        return await proc.wait(), out, err

    try:
        rc, out, err = await asyncio.wait_for(run(), timeout)
    except BaseException as exc:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            await asyncio.sleep(0.15)
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await proc.communicate()
        if isinstance(exc, asyncio.TimeoutError):
            raise RuntimeError(f"실행 제한 시간 {timeout}초 초과") from None
        raise
    if rc and check:
        details = (err or out or "프로세스가 종료되었습니다.")[-2400:]
        raise RuntimeError(clean(f"{Path(args[0]).name} ({rc}) · {details}"))
    return out if check else (rc, out, err)


async def git(cwd, *args, **kwargs):
    return await command([*GIT, *args], cwd, **kwargs)


async def codex(exe, cwd, prompt, event, planning=False):
    if not exe:
        raise ValueError("Codex CLI 설치 후 다시 시작하세요.")
    last = ""
    failure = ""

    def line(raw):
        nonlocal last, failure
        try:
            obj = json.loads(raw)
        except ValueError:
            return
        typ = obj.get("type", "")
        item = obj.get("item") or {}
        kind = item.get("type")
        if typ == "thread.started":
            event("Codex 세션 시작", threadId=obj.get("thread_id", ""))
        elif typ == "turn.completed":
            event("Codex 응답 완료", usage=obj.get("usage") or {})
        elif typ == "turn.failed" or typ == "error":
            err = obj.get("error") or obj
            info = str(err.get("message", "") if isinstance(err, dict) else err)
            event(clean(info)[:600] or "Codex 오류")
            if typ == "turn.failed":
                failure = info or "Codex 실행 실패"
        elif typ == "item.completed" and kind == "agent_message":
            last = item.get("text", "")
            if not planning:
                event(clean(last[:500]))
        elif typ == "item.started" and kind == "command_execution":
            event("명령 실행 · " + clean(item.get("command", "")[:240]))
        elif typ == "item.completed" and kind == "file_change":
            event(
                "파일 변경 · " + ", ".join(c.get("path", "") for c in item.get("changes", []))[:480]
            )
        elif typ == "item.completed" and kind == "command_execution":
            event(f"명령 종료 · 코드 {item.get('exit_code', '-')}")

    with tempfile.TemporaryDirectory(prefix="grove-codex-") as tmp:
        output = Path(tmp) / "result.txt"
        args = [
            exe,
            "exec",
            "--json",
            "--ephemeral",
            "--sandbox",
            "read-only" if planning else "workspace-write",
            "--no-subagents",
            "-o",
            str(output),
        ]
        if planning:
            schema = Path(tmp) / "plan.json"
            schema.write_text(json.dumps(SCHEMA))
            args += ["--output-schema", str(schema)]
        rc, _, err = await command(
            [*args, "-"],
            cwd,
            lines=line,
            msg=prompt,
            timeout=1800,
            custom_env=env(True),
            check=False,
        )
        if failure or rc:
            raise RuntimeError(clean(failure or err[-1600:] or f"Codex 실행 실패 ({rc})"))
        if output.exists():
            last = output.read_text().strip()
        if not last.strip() or last.strip().upper().startswith("BLOCKED"):
            raise RuntimeError(clean(last[:1500]) or "Codex가 최종 결과를 반환하지 않았습니다.")
        if planning:
            answer = json.loads(last)
            if not isinstance(answer, dict) or not isinstance(answer.get("tasks"), list):
                raise ValueError("작업 분배 형식이 잘못됐습니다.")
            return answer["tasks"]
        return clean(last)[:16000]


async def check_project(cwd, argv, event):
    """Only a local operator can supply this optional test command."""
    if not argv:
        return "Git 변경 검사 통과"
    with tempfile.TemporaryDirectory(prefix="grove-check-") as tmp:
        checkenv = {**env(), "TMPDIR": tmp, "TMP": tmp, "TEMP": tmp, "CI": "true"}
        # Never run a program found in this worktree through an implicit PATH entry.
        checkenv["PATH"] = os.pathsep.join(
            p for p in checkenv.get("PATH", "").split(os.pathsep) if os.path.isabs(p)
        )
        if sys.platform == "darwin":
            base = await asyncio.to_thread(Path(cwd).resolve)
            profile = "(version 1)(allow default)(deny network*)(deny file-write*)"
            scratch = await asyncio.to_thread(Path(tmp).resolve)
            for location in (str(base), str(scratch), "/dev/null"):
                profile += (
                    "(allow file-write* (subpath " + json.dumps(location, ensure_ascii=False) + "))"
                )
            profile += (
                "(deny file-write* (subpath "
                + json.dumps(str(base / ".git"), ensure_ascii=False)
                + "))"
            )
            argv = ["/usr/bin/sandbox-exec", "-p", profile, *argv]
        rc, out, err = await command(
            argv, cwd, timeout=600, custom_env=checkenv, check=False, limit=5000
        )
        report = clean((out + "\n" + err).strip())[-3500:]
        if report:
            event(report)
        if rc:
            raise RuntimeError(f"검증 명령 실패 ({rc})\n{report[-1500:]}")
        return "Git 변경 검사와 검증 명령 통과"
