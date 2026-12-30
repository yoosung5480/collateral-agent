"""Interpret only typed work descriptions. Plans cannot specify executable commands."""

import re
from graphlib import CycleError, TopologicalSorter

MAX_TASKS = 40
KEY = re.compile(r"[a-z][a-z0-9_-]{0,26}$")
FIELDS = {
    "id": {"type": "string"},
    "title": {"type": "string"},
    "team": {"type": "string"},
    "prompt": {"type": "string"},
    "needs": {"type": "array", "items": {"type": "string"}},
    "delegate": {"type": "boolean"},
}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["tasks"],
    "properties": {
        "tasks": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": FIELDS,
                "required": list(FIELDS),
            },
        }
    },
}


def string(value, label, limit=5000, optional=False):
    if not isinstance(value, str) or len(value) > limit or (not optional and not value.strip()):
        raise ValueError(f"{label} 입력을 확인하세요. 최대 {limit}자입니다.")
    return value.strip()


def validate(items, parent="", can_delegate=True):
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_TASKS:
        raise ValueError(f"작업은 1~{MAX_TASKS}개까지 등록할 수 있습니다.")
    out = {}
    prefix = parent + "." if parent else ""
    for item in items:
        if not isinstance(item, dict) or set(item) - set(FIELDS):
            raise ValueError("작업에 지정할 수 없는 필드가 있습니다.")
        key = string(item.get("id"), "작업 ID", 27)
        if not KEY.fullmatch(key) or key in out or key == "integration":
            raise ValueError(
                f"작업 ID {key} 중복 또는 형식 오류. 영문 소문자로 시작하고 숫자, -, _만 허용합니다."
            )
        needs = item.get("needs", [])
        if not isinstance(needs, list) or any(not isinstance(n, str) for n in needs):
            raise ValueError(f"{key}의 선행 작업을 확인하세요.")
        delegate = item.get("delegate", False)
        if not isinstance(delegate, bool):
            raise ValueError("위임 여부가 올바르지 않습니다.")
        out[key] = dict(
            id=prefix + key,
            title=string(item.get("title"), "작업명", 100),
            team=string(item.get("team", ""), "팀", 50, True),
            prompt=string(item.get("prompt"), "작업 내용", 8000),
            needs=list(dict.fromkeys(needs)),
            delegate=can_delegate and delegate,
            parent=parent,
            status="waiting",
            events=[],
            attempt=0,
        )
    for key, task in out.items():
        if not set(task["needs"]) <= set(out):
            raise ValueError(f"{key}에 존재하지 않는 선행 작업이 있습니다.")
    try:
        tuple(TopologicalSorter({k: t["needs"] for k, t in out.items()}).static_order())
    except CycleError as exc:
        raise ValueError("순환 의존성 " + " → ".join(exc.args[1])) from None
    for task in out.values():
        task["needs"] = [prefix + n for n in task["needs"]]
    return list(out.values())


def demo_tasks():
    def job(key, title, team, prompt, needs=None, delegate=False):
        return dict(
            id=key, title=title, team=team, prompt=prompt, needs=needs or [], delegate=delegate
        )

    return [
        job(
            "contract",
            "공통 데이터 설계",
            "기반",
            "회의 블록에 필요한 필드를 정의하고 샘플을 저장합니다.",
        ),
        job("storage", "로컬 저장", "개발", "원문과 수정본의 저장 예제를 만듭니다.", ["contract"]),
        job("stt", "음성 인식 평가", "품질", "음성 인식 비교에 사용할 지표 목록을 작성합니다."),
        job(
            "editor",
            "편집기 개발팀",
            "개발",
            "편집기 구현을 두 작업자에게 나눕니다.",
            ["contract"],
            True,
        ),
        job(
            "review",
            "통합 검토",
            "품질",
            "필수 파일과 선행 작업 결과가 모두 있는지 확인합니다.",
            ["storage", "editor", "stt"],
        ),
    ]


def demo_children():
    return [
        dict(id="blocks", title="블록 편집", prompt="블록 편집 상태 예제를 작성합니다."),
        dict(id="restore", title="복원 제안", prompt="원문과 복원안 비교 예제를 만듭니다."),
    ]


def plan_prompt(goal, context, delegate):
    instruction = (
        "크고 독립적인 업무에만 delegate=true를 지정해 팀장이 추가 분해하게 한다. "
        "팀장은 최대 3명이다."
        if delegate
        else "모든 delegate는 false. 직접 구현할 구체적 작업만 나눈다."
    )
    return f"""You are a read-only software project planner. Inspect only relevant tracked source files.
저장소를 변경하지 말고 비밀 파일과 실제 사용자 데이터를 읽지 않는다. 다른 에이전트를 직접 생성하지 않는다.
다음 목표를 위해 필요한 작업을 1~6개로 설계한다. 결과는 지정된 JSON 스키마로만 작성한다.
id는 영문 소문자로 시작해 소문자, 숫자, 하이픈 또는 밑줄로만 최대 27자. integration은 예약어.
team은 간결한 역할명. title과 prompt는 한국어. prompt는 담당 파일, 산출물과 검증 방법을 담은 독립 지시문.
needs는 이번 목록 안의 작업 ID만 사용한다. 순환은 금지한다. 공통 코드 변경이 먼저 병합되게 하고
같은 파일을 바꾸는 작업 간에는 의존성을 둔다. 독립적인 작업은 병렬화한다. {instruction}
전체 목표와 이전 결과는 배경일 뿐이다. 아래 담당 범위만 분해한다.
배경
{context}
담당 범위
{goal}"""


def work_prompt(task, context):
    return f"""You are one worker in a local Git worktree. Complete ONLY your assigned task.
The manager owns Git. Do not commit, change branches, push, spawn agents, modify .git or edit outside this directory.
Do not access secrets, user data or other worktrees. Do not publish, contact others or use external services.
Preserve existing changes. Test within the workspace. Give a concise Korean final report with files and checks.
If the required work cannot be completed, begin your final response with BLOCKED and explain why.
Other team context, not additional tasks
{context}
Assigned task
{task["title"]}
{task["prompt"]}"""
