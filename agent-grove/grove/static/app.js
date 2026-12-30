'use strict'
const $ = (selector) => document.querySelector(selector)
const $$ = (selector) => [...document.querySelectorAll(selector)]
const paths = {
  menu: 'M4 6h16M4 12h16M4 18h16',
  x: 'M6 6l12 12M6 18 18 6',
  plus: 'M5 12h14M12 5v14',
  right: 'm9 5 7 7-7 7',
  down: 'm5 9 7 7 7-7',
  arrow: 'M3 12h18m-6-6 6 6-6 6',
  folder: 'M3 7V5a1 1 0 0 1 1-1h6l2 3h8a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1zm0 3h18',
  tree: 'M9 3h6v5H9zM3 16h6v5H3zm12 0h6v5h-6zM12 8v4m-6 4v-4h12v4',
  flow: 'M3 9h6v6H3zm12-6h6v6h-6zm0 12h6v6h-6zM9 12h3V6h3m-3 6v6h3',
  fold: 'm7 3 5 5 5-5M7 21l5-5 5 5',
  expand: 'm7 8 5-5 5 5M7 16l5 5 5-5',
  play: 'M6 4l13 8-13 8z',
  pause: 'M7 5v14M17 5v14',
  stop: 'M5 5h14v14H5z',
  branch: 'M5 3v12a3 3 0 1 0 .1 0M5 15c9 0 13-1 13-6m3-3a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  copy: 'M9 9h11v12H9zM5 15H3V3h11v2',
  check: 'm4 12 5 5L20 6',
  clock: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 6v6l4 2',
  info: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 11v6m0-10v.2',
  box: 'm3 7 9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10M8 5l9 4.5',
  bot: 'M4 7h16v13H4zM12 3v4M9 12v2m6-2v2M2 12v3m20-3v3M9 17h6',
  group:
    'M15 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M3 20v-1a6 5 0 0 1 6-5h4a6 5 0 0 1 6 5v1M18 4a4 4 0 0 1 0 7m2 4a6 5 0 0 1 2 5',
  database: 'M20 6a8 3 0 1 1-16 0 8 3 0 1 1 16 0M4 6v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0',
  wave: 'M2 9v6m4-9v12m4-15v18m4-14v10m4-12v14m4-10v6',
  code: 'm7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
  shield: 'M12 2 3 6v5q0 7 9 11 9-4 9-11V6zM8 12l3 3 5-6',
  file: 'M6 2h8l5 5v15H5V2zM14 2v6h5M8 12h8m-8 4h6',
  refresh: 'M21 4v6h-6M3 20v-6h6M21 10A9 9 0 0 0 5 6M3 14a9 9 0 0 0 16 4',
  layers: 'm12 2 10 5-10 5L2 7zM2 12l10 5 10-5M2 17l10 5 10-5',
}
function icon(name) {
  return (
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    paths[name] +
    '"/></svg>'
  )
}
$$('[data-icon]').forEach((el) => (el.innerHTML = icon(el.dataset.icon)))
const esc = (s) =>
  String(s ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
const labels = {
  running: '실행 중',
  done: '완료',
  failed: '실패',
  blocked: '차단됨',
  waiting: '대기',
  paused: '일시 정지',
  queued: '배정 중',
  stopped: '중단',
  stopping: '중단 중',
  interrupted: '중단됨',
  planning: '계획 중',
  merging: '병합 중',
  checking: '검증 중',
  delegated: '취합 중',
}
const active = ['running', 'queued', 'planning', 'merging', 'checking', 'delegated']
const pill = (status, title) =>
  '<span class="pill ' +
  status +
  '">' +
  (status === 'done' ? icon('check') : '<i class="dot"></i>') +
  esc(title || labels[status]) +
  '</span>'
const dot = (status) => '<i class="dot ' + status + '"></i>'
const shortDate = (n) =>
  new Date(n).toLocaleString('ko-KR', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
const time = (n) => new Date(n).toTimeString().slice(0, 8)
const copy = (str) =>
  '<button class="copy" title="복사" data-copy="' +
  esc(str) +
  '"><code>' +
  esc(str) +
  '</code>' +
  icon('copy') +
  '</button>'
const elapsed = (start, end) => {
  if (!start) return '—'
  const sec = Math.max(0, Math.floor(((end || Date.now()) - start) / 1000))
  return (
    (sec >= 3600 ? Math.floor(sec / 3600) + '시간 ' : '') +
    (sec >= 60 ? (Math.floor(sec / 60) % 60) + '분 ' : '') +
    (sec % 60) +
    '초'
  )
}
const key = location.hash.slice(1) || sessionStorage.getItem('grove-key') || ''
if (location.hash) {
  sessionStorage.setItem('grove-key', key)
  history.replaceState(null, '', '/')
}
let state = { projects: [], runs: [] },
  run,
  project = null,
  focus = '',
  nodeId = '',
  tab = 'result',
  view = 'tree',
  folded = new Set(),
  toastId,
  request,
  epoch = 0
function toast(msg) {
  $('#toast').textContent = msg
  $('#toast').hidden = false
  clearTimeout(toastId)
  toastId = setTimeout(() => ($('#toast').hidden = true), 3500)
}
async function api(route, body, signal) {
  const res = await fetch('/api/' + route, {
    method: body ? 'POST' : 'GET',
    body: body ? JSON.stringify(body) : undefined,
    headers: { 'Content-Type': 'application/json', 'X-Grove-Key': key },
    signal,
  })
  const json = await res.json()
  if (!res.ok) throw new Error(json.error || '서버 요청을 처리할 수 없습니다.')
  return json
}
function changeRun(id, proj = null) {
  document.body.classList.remove('opened')
  focus = id
  project = proj
  nodeId = ''
  tab = 'result'
  folded.clear()
  view = 'tree'
  watch()
}
function connected(ok) {
  $('#connection').className = ok ? 'live' : ''
  $('#connection').innerHTML = '<i></i>' + (ok ? '실시간 연결' : '연결 대기')
}
async function watch() {
  const seq = ++epoch
  request?.abort()
  request = new AbortController()
  let rev = ''
  while (seq === epoch) {
    try {
      const res = await api(
        'state?id=' + encodeURIComponent(focus) + '&rev=' + rev,
        null,
        request.signal,
      )
      if (seq !== epoch) return
      connected(true)
      if (rev !== res.rev) {
        rev = res.rev
        state = res
        run = project !== null && !focus ? null : res.run
        if (run) {
          focus = run.id
          project = run.project
        }
        render()
      }
    } catch (e) {
      if (seq !== epoch) return
      connected(false)
      if (!key || e.message.includes('잠금')) {
        $('#workspace').hidden = true
        $('#empty').hidden = false
        $('#empty').innerHTML =
          '<div class="heroicon">' +
          icon('shield') +
          '</div><h2>관리 화면 잠김</h2><p>Agent Grove.command를 열어 이 Mac의 전용 접속 주소로 연결하세요.</p>'
        return
      }
      console.error(e)
      await new Promise((r) => setTimeout(r, 1800))
    }
  }
}
function drawSidebar() {
  const projects = [...state.projects]
  if (state.runs.some((r) => r.demo)) projects.push({ path: 'demo', name: '연습 공간' })
  $('#projects').innerHTML =
    projects
      .map(
        (p) =>
          '<button class="nav ' +
          (project === p.path ? 'current' : '') +
          '" title="' +
          esc(p.path) +
          '" data-project="' +
          esc(p.path) +
          '">' +
          icon(p.path === 'demo' ? 'box' : 'folder') +
          '<span class="ellipsis">' +
          esc(p.name) +
          '</span></button>',
      )
      .join('') || '<button class="nav" data-act="add">프로젝트 추가</button>'
  $('#history').innerHTML =
    state.runs
      .map(
        (r) =>
          '<button class="nav ' +
          (r.id === focus ? 'current' : '') +
          '" data-run="' +
          r.id +
          '" title="' +
          esc(r.title + ' · ' + r.project) +
          '">' +
          dot(r.status) +
          '<span><span class="ellipsis">' +
          esc(r.title) +
          '</span><small>' +
          esc(r.demo ? '연습' : r.project.split('/').pop()) +
          ' · ' +
          shortDate(r.started) +
          '</small></span></button>',
      )
      .join('') || '<span class="nav">아직 실행 기록이 없습니다</span>'
  $('#version').textContent = state.cli
  $('#agent-info').textContent = state.available ? 'Codex CLI 감지됨' : '연습 모드 사용 가능'
  $('#project-name').textContent = projects.find((p) => p.path === project)?.name || '작업 공간'
}
function render() {
  drawSidebar()
  $('#empty').hidden = !!run
  $('#workspace').hidden = !run
  if (!run) {
    $('#empty').innerHTML =
      '<div class="heroicon">' +
      icon('tree') +
      '</div><h1>' +
      esc(project?.split('/').pop() || 'Agent Grove') +
      '</h1><p>목표를 입력하면 에이전트가 작업을 나눠 실행합니다. 연습 공간에서 실제 Git 병합 과정을 먼저 확인할 수도 있습니다.</p><div class="flex"><button class="secondary" data-act="add">프로젝트 추가</button><button class="primary" data-act="new">' +
      icon('plus') +
      '새 작업</button></div>'
    return
  }
  const s = run.status
  const btn = (action, label, ic, style = 'secondary') =>
    '<button class="' + style + '" data-control="' + action + '">' + icon(ic) + label + '</button>'
  const actions =
    (s === 'running'
      ? btn('pause', '배정 정지', 'pause')
      : s === 'paused'
        ? btn('resume', '배정 재개', 'play')
        : '') +
    (['paused', 'running', 'planning'].includes(s) ? btn('stop', '중단', 'stop', 'danger') : '') +
    (['failed', 'stopped', 'interrupted'].includes(s)
      ? btn('retry', '미완료 재시도', 'refresh', 'primary')
      : '')
  $('#heading').innerHTML =
    '<div><div class="titles"><h1>' +
    esc(run.title) +
    '</h1>' +
    pill(s, s === 'done' ? '통합 완료' : null) +
    '</div><div class="meta"><span>' +
    icon('clock') +
    shortDate(run.started) +
    ' · <b class="numbers" id="elapsed">' +
    elapsed(run.started, run.ended) +
    '</b></span><span>' +
    icon('layers') +
    '최대 ' +
    run.parallel +
    '개 병렬</span><span class="branch">' +
    icon('branch') +
    copy(run.branch) +
    '</span></div></div><div class="actions">' +
    actions +
    '</div>'
  const counts = [
    ['done', '완료'],
    ['running', '진행'],
    ['waiting', '대기'],
    ['failed', '문제'],
  ]
  let nums = { done: 0, running: 0, waiting: 0, failed: 0 }
  for (const t of run.tasks) {
    const status =
      t.status === 'done'
        ? 'done'
        : active.includes(t.status)
          ? 'running'
          : ['waiting', 'stopped'].includes(t.status)
            ? 'waiting'
            : 'failed'
    nums[status]++
  }
  $('#progress').innerHTML =
    '<div class="metrics">' +
    counts
      .map(
        ([id, name]) =>
          '<span class="metric">' + dot(id) + name + ' <strong>' + nums[id] + '</strong></span>',
      )
      .join('') +
    '<span class="total">전체 <strong>' +
    nums.done +
    ' / ' +
    run.tasks.length +
    '</strong></span></div><div class="track">' +
    counts
      .filter(([id]) => nums[id])
      .map(([id]) => '<div class="' + id + '" style="flex:' + nums[id] + '"></div>')
      .join('') +
    '</div>'
  $('#footnote').innerHTML =
    icon('info') +
    (run.demo
      ? '연습 공간에서 예제 파일로 Git 병합을 실행합니다. 실제 프로젝트와 Codex 사용량에 영향이 없습니다.'
      : '통합 브랜치에서만 자동 병합합니다. ' +
        (run.verify
          ? '변경 검사 후 입력한 검증 명령을 실행합니다.'
          : '별도 검증 명령 없이 Git 변경 검사만 적용합니다.'))
  drawTree()
  drawDetail()
}
const children = (id) => run.tasks.filter((t) => t.parent === id)
const task = (id) => (id ? run.tasks.find((t) => t.id === id) : run)
function avatar(t) {
  let [style, name] =
    t === run
      ? ['root', 'tree']
      : t.delegate
        ? ['plum', 'group']
        : /데이터|저장|DB/.test(t.title)
          ? ['blue', 'database']
          : /음성|STT/.test(t.title)
            ? ['amber', 'wave']
            : /검토|테스트|검증/.test(t.title)
              ? ['mint', 'shield']
              : t.parent
                ? ['', 'code']
                : ['', 'bot']
  return '<span class="avatar ' + style + '">' + icon(name) + '</span>'
}
function taskNode(id) {
  const t = task(id),
    sub = children(id),
    fold = folded.has(id)
  const hint =
    t === run
      ? run.demo
        ? '연습 실행'
        : '작업 분배 · 결과 취합'
      : t.delegate
        ? '팀장 · 하위 작업 ' + sub.filter((s) => s.status === 'done').length + '/' + sub.length
        : t.status === 'waiting' && t.needs.length
          ? '선행 작업 ' + t.needs.filter((k) => task(k).status !== 'done').length + '개 대기'
          : (t.team || (t.parent ? task(t.parent).title : '작업자')) +
            ' · ' +
            elapsed(t.started, t.ended)
  const twist = sub.length
    ? '<button class="twist" data-fold="' +
      id +
      '" aria-label="' +
      esc(t.title) +
      (fold ? ' 펼치기' : ' 접기') +
      '" aria-expanded="' +
      !fold +
      '">' +
      icon(fold ? 'right' : 'down') +
      '</button>'
    : ''
  return (
    '<div class="node"><div class="item ' +
    (nodeId === id ? 'selected' : '') +
    '" data-select="' +
    id +
    '">' +
    avatar(t) +
    '<button class="who" aria-pressed="' +
    (id === nodeId) +
    '">' +
    esc(t === run ? '총괄 에이전트' : t.title) +
    '<small>' +
    esc(hint) +
    '</small></button>' +
    pill(t.status) +
    twist +
    '</div>' +
    (sub.length && !fold
      ? '<div class="children">' + sub.map((c) => taskNode(c.id)).join('') + '</div>'
      : '') +
    '</div>'
  )
}
function chips(ids) {
  return (
    '<div class="deps">' +
    ids
      .map(
        (id) =>
          '<button data-select="' +
          id +
          '" class="chip">' +
          dot(task(id).status) +
          esc(task(id).title) +
          '</button>',
      )
      .join('') +
    '</div>'
  )
}
function drawTree() {
  $$('.view').forEach((b) => b.classList.toggle('active', b.dataset.view === view))
  $('#toggle').hidden = view !== 'tree'
  const hasOpen = run.tasks.some((t) => t.delegate && children(t.id).length && !folded.has(t.id))
  $('#toggle').innerHTML = icon(hasOpen ? 'fold' : 'expand')
  $('#toggle').title = hasOpen ? '하위 작업 접기' : '모두 펼치기'
  $('#toggle').setAttribute('aria-label', $('#toggle').title)
  $('#nodes').innerHTML =
    view === 'tree'
      ? taskNode('')
      : '<div class="dep-row small sub"><span>완료 조건</span>' +
        icon('arrow') +
        '<span>다음 작업</span></div>' +
        run.tasks
          .map(
            (t) =>
              '<div class="dep-row">' +
              (t.needs.length
                ? chips(t.needs)
                : '<small>' +
                  esc(t.parent ? task(t.parent).title + ' 배정' : '즉시 시작') +
                  '</small>') +
              icon('arrow') +
              '<button data-select="' +
              t.id +
              '">' +
              dot(t.status) +
              esc(t.title) +
              '</button></div>',
          )
          .join('')
}
function detailRow(k, v) {
  return v ? '<span>' + k + '</span><div>' + v + '</div>' : ''
}
function drawDetail() {
  const t = task(nodeId) || run,
    root = t === run,
    sub = children(nodeId)
  const oldScroll = $('.tabbody')?.scrollTop || 0
  const role = root ? '총괄 에이전트' : t.delegate ? '팀장 에이전트' : t.team || '작업자'
  let html =
    '<div class="detail"><div class="flex">' +
    avatar(t) +
    '<span class="sub">' +
    esc(role) +
    '</span><div class="grow"></div>' +
    pill(t.status) +
    '</div><h2>' +
    esc(root ? '실행 요약' : t.title) +
    '</h2><div class="desc">' +
    esc(root ? run.goal || run.title : t.prompt) +
    '</div>'
  html +=
    '<div class="spec">' +
    detailRow('선행 작업', t.needs?.length ? chips(t.needs) : '') +
    detailRow('상위 팀', t.parent ? chips([t.parent]) : '') +
    detailRow(root ? '통합 브랜치' : '브랜치', t.branch ? copy(t.branch) : '') +
    detailRow(root ? '기준 커밋' : '병합 결과', (root ? run.base : t.merged)?.slice(0, 9)) +
    detailRow(
      '검증 명령',
      root ? esc(run.verify || (run.demo ? '예제 파일 확인 · Git 검사' : 'Git 변경 검사')) : '',
    ) +
    '</div></div>'
  html +=
    '<div class="tools">' +
    [
      ['result', '결과'],
      ['log', '실행 기록'],
      ['files', '변경 파일'],
    ]
      .map(
        ([id, title]) =>
          '<button class="tab ' +
          (tab === id ? 'active' : '') +
          '" data-tab="' +
          id +
          '">' +
          title +
          '</button>',
      )
      .join('') +
    '</div><div class="tabbody">'
  if (tab === 'result') {
    if (t.error) html += '<div class="error">' + esc(t.error) + '</div>'
    if (root || sub.length) {
      const complete = sub.filter((c) => c.status === 'done').length
      html +=
        '<h3>' +
        (root ? '직속 작업' : '팀 작업') +
        ' · ' +
        complete +
        '/' +
        sub.length +
        '</h3>' +
        sub
          .map(
            (c) =>
              '<button class="result-row" data-select="' +
              c.id +
              '">' +
              dot(c.status) +
              esc(c.title) +
              '<span class="grow"></span><code>' +
              esc(c.merged?.slice(0, 7) || labels[c.status]) +
              '</code>' +
              icon('right') +
              '</button>',
          )
          .join('')
      if (root && t.status === 'done')
        html +=
          '<div class="report success">통합 커밋 ' +
          esc(t.head.slice(0, 9)) +
          ' · 기본 브랜치 유지</div>'
      if (root && t.status === 'planning')
        html += '<div class="report">저장소를 살펴보고 작업을 분배하고 있습니다.</div>'
    } else if (t.result) html += '<div class="report">' + esc(t.result) + '</div>'
    else if (!t.error)
      html +=
        '<div class="report">' +
        esc(t.events.at(-1)?.[1] || '선행 조건이 충족되면 자동으로 배정됩니다.') +
        '</div>'
    if (t.worktree || t.candidatePath || root)
      html +=
        '<div class="spec">' +
        detailRow('저장소', root ? copy(run.repo) : '') +
        detailRow('작업 공간', t.worktree ? copy(t.worktree) : '') +
        detailRow('병합 후보', t.candidatePath ? copy(t.candidatePath) : '') +
        '</div>'
  } else if (tab === 'log') {
    if (t.usage)
      html +=
        '<small>토큰 · 입력 ' +
        Number(t.usage.input_tokens || 0).toLocaleString() +
        ' / 출력 ' +
        Number(t.usage.output_tokens || 0).toLocaleString() +
        '</small>'
    html +=
      [...t.events]
        .reverse()
        .map(
          ([ts, msg]) =>
            '<div class="event"><time>' + time(ts) + '</time><span>' + esc(msg) + '</span></div>',
        )
        .join('') || '<div class="report">아직 실행 기록이 없습니다.</div>'
  } else {
    const list = (root ? run.tasks : sub.length ? sub : [t]).filter((c) => c.diff)
    html +=
      list
        .map(
          (c) =>
            '<h3>' +
            esc(c.title) +
            ' · ' +
            esc(c.status === 'done' ? '통합됨' : '후보') +
            '</h3><div class="output">' +
            esc(c.diff) +
            '</div><br>',
        )
        .join('') || '<div class="report">기록된 파일 변경이 없습니다.</div>'
    if (root && run.head !== run.base)
      html +=
        '<small>저장소에서 전체 변경 확인</small><br>' +
        copy('git diff ' + run.base.slice(0, 12) + ' ' + run.branch)
  }
  $('#inspector').innerHTML = html + '</div>'
  $('.tabbody').scrollTop = oldScroll
}

const dlg = $('#dialog')
function modal(title, content, action, submit) {
  document.body.classList.remove('opened')
  $('#fields').innerHTML =
    '<form><div class="row"><h2>' +
    title +
    '</h2><button class="icon-btn" type="button" data-act="close" aria-label="닫기">' +
    icon('x') +
    '</button></div>' +
    content +
    '<div class="actionerror" role="alert"></div><div class="actions"><button class="secondary" type="button" data-act="close">취소</button><button type="submit" class="primary" id="submit">' +
    action +
    '</button></div></form>'
  if (!dlg.open) dlg.showModal()
  $('form').onsubmit = async (e) => {
    e.preventDefault()
    const button = $('#submit')
    button.disabled = true
    try {
      await submit()
      dlg.close()
    } catch (err) {
      $('.actionerror').textContent = err.message
    } finally {
      button.disabled = false
    }
  }
}
function newProject() {
  modal(
    '프로젝트 추가',
    '<label>Git 프로젝트 폴더 경로<input id="path" placeholder="/Users/name/projects/my-app" required autofocus></label><small>커밋이 있는 신뢰할 수 있는 로컬 저장소를 선택하세요. 등록하면 경로만 저장합니다.</small>',
    '추가',
    async () => {
      const p = await api('project', { path: $('#path').value })
      changeRun(state.runs.find((r) => r.project === p.path)?.id || '', p.path)
      toast('프로젝트를 추가했습니다.')
    },
  )
}
function newWork() {
  if (!state.projects.length) return newProject()
  const options = state.projects
    .map(
      (p) =>
        '<option value="' +
        esc(p.path) +
        '" ' +
        (p.path === project ? 'selected' : '') +
        '>' +
        esc(p.path) +
        '</option>',
    )
    .join('')
  modal(
    '새 작업',
    '<label>프로젝트<select id="target">' +
      options +
      '</select></label>' +
      '<label>실행 이름<input id="title" placeholder="예: 블록 단위 편집과 저장" maxlength="100" required></label>' +
      '<div class="switch"><button type="button" class="active" id="automatic">목표로 자동 분배</button><button type="button" id="manual">직접 작업 구성</button></div>' +
      '<label>전체 목표<textarea id="goal" rows="4" placeholder="변경할 기능과 완료 조건을 적으세요. 공통 작업을 먼저 처리하고 독립적인 작업은 동시에 배정합니다." maxlength="8000" required></textarea></label>' +
      '<div id="manual-list" hidden><div id="parts"></div><button type="button" class="secondary" id="more">' +
      icon('plus') +
      '작업 추가</button></div>' +
      '<label>동시 실행 수<select id="parallel">' +
      [1, 2, 3, 4, 5, 6]
        .map((n) => '<option ' + (n === 3 ? 'selected' : '') + '>' + n + '</option>')
        .join('') +
      '</select></label>' +
      '<label>각 병합 전 검증 명령 · 선택<input id="verify" placeholder="예: python3 -m unittest discover" maxlength="700"><small>병합 후보에서 직접 실행할 명령 하나를 입력하세요. 셸 문법은 지원하지 않습니다. 비워 두면 Git 변경 검사만 수행합니다.</small></label>' +
      '<div class="report">현재 HEAD에서 분기합니다. 미커밋 변경은 포함되지 않습니다. Codex가 목표와 관련 코드를 처리하며 사용량이 발생합니다. 검증 명령은 로컬에서 실행하므로 신뢰하는 코드에만 사용하세요. 기본 브랜치와 원격은 변경하지 않습니다.</div>',
    'Codex 실행',
    async () => {
      const data = {
        project: $('#target').value,
        title: $('#title').value,
        goal: $('#goal').value,
        verify: $('#verify').value,
        parallel: Number($('#parallel').value),
      }
      if (!$('#manual-list').hidden)
        data.tasks = $$('.part').map((el) => ({
          id: el.dataset.task,
          title: el.querySelector('.partname').value,
          prompt: el.querySelector('textarea').value,
          delegate: el.querySelector('.delegate').checked,
          needs: [...el.querySelectorAll('.need:checked')].map((b) => b.value),
        }))
      const result = await api('run', data)
      changeRun(result.id)
    },
  )
  let next = 1
  function refreshParts() {
    const parts = $$('.part')
    parts.forEach((el) => {
      const choices = el.querySelector('.choices')
      const keys = [...choices.querySelectorAll(':checked')].map((k) => k.value)
      choices.innerHTML = parts
        .filter((other) => other !== el)
        .map((other) => {
          const id = other.dataset.task
          return (
            '<label class="check"><input type="checkbox" class="need" value="' +
            id +
            '" ' +
            (keys.includes(id) ? 'checked' : '') +
            '>' +
            id +
            ' ' +
            esc(other.querySelector('.partname').value) +
            '</label>'
          )
        })
        .join('')
      el.querySelector('.remove').disabled = parts.length === 1
      el.querySelector('.conditions').hidden = parts.length === 1
    })
  }
  function addPart() {
    const id = 't' + next++
    const el = document.createElement('div')
    el.className = 'part'
    el.dataset.task = id
    el.innerHTML =
      '<div class="flex"><b>' +
      id +
      '</b><input class="partname" aria-label="' +
      id +
      ' 작업명" required placeholder="작업명" maxlength="100"><button class="remove icon-btn" type="button" aria-label="작업 삭제">' +
      icon('x') +
      '</button></div><textarea required aria-label="' +
      id +
      ' 작업 내용" placeholder="담당 범위, 산출물, 검증 조건" maxlength="8000"></textarea><label class="check"><input class="delegate" type="checkbox">팀장으로 배정해 하위 작업으로 분해</label><div class="conditions"><div class="small">먼저 완료할 작업</div><div class="choices flex wrap"></div></div>'
    $('#parts').append(el)
    el.querySelector('.partname').oninput = refreshParts
    el.querySelector('.remove').onclick = () => {
      el.remove()
      refreshParts()
    }
    refreshParts()
  }
  function mode(manual) {
    $('#automatic').classList.toggle('active', !manual)
    $('#manual').classList.toggle('active', manual)
    $('#manual-list').hidden = !manual
    $('#goal').required = !manual
    if (manual && !$('.part')) addPart()
    $$('#parts input,#parts textarea').forEach((field) => (field.disabled = !manual))
  }
  $('#automatic').onclick = () => mode(false)
  $('#manual').onclick = () => mode(true)
  $('#more').onclick = addPart
}
let busy = false
async function launchDemo() {
  if (busy) return
  busy = true
  try {
    const result = await api('demo', {})
    changeRun(result.id)
  } catch (err) {
    toast(err.message)
  } finally {
    busy = false
  }
}
function control(action) {
  const id = run.id
  const send = async () => {
    await api('control', { id, action })
  }
  if (action === 'stop')
    return modal(
      '실행 중단',
      '<p>실행 중인 프로세스를 중단합니다. 통합된 결과와 미완료 작업 공간은 보존됩니다.</p>',
      '중단',
      send,
    )
  if (action === 'retry')
    return modal(
      '미완료 작업 재시도',
      '<p>통합된 작업을 유지하고 새 작업 공간에서 실패하거나 중단된 작업을 다시 실행합니다.' +
        (run.demo ? '' : ' Codex 사용량이 발생합니다.') +
        '</p>',
      '재시도',
      send,
    )
  send().catch((err) => toast(err.message))
}
const actions = { close: () => dlg.close(), add: newProject, new: newWork, demo: launchDemo }
$('#menu').onclick = () => document.body.classList.add('opened')
$('#shade').onclick = $('#hide').onclick = () => document.body.classList.remove('opened')
$('#add').onclick = newProject
$('#new').onclick = newWork
$('#demo').onclick = launchDemo
$('#toggle').onclick = () => {
  if ($('#toggle').title === '모두 펼치기') folded.clear()
  else {
    run.tasks.filter((t) => t.delegate).forEach((t) => folded.add(t.id))
    folded.delete('')
  }
  drawTree()
}
document.addEventListener('click', async (e) => {
  const el = e.target.closest(
    'button[data-act],button[data-project],button[data-run],button[data-control],button[data-tab],button[data-copy],button[data-view],button[data-fold],[data-select]',
  )
  if (!el) return
  const d = el.dataset
  if (d.act) return actions[d.act]()
  if (d.project !== undefined)
    return changeRun(state.runs.find((r) => r.project === d.project)?.id || '', d.project)
  if (d.run) return changeRun(d.run)
  if (d.copy !== undefined) {
    try {
      await navigator.clipboard.writeText(d.copy)
      toast('복사했습니다.')
    } catch {
      toast('브라우저의 클립보드 권한을 확인하세요.')
    }
    return
  }
  if (d.control) return control(d.control)
  if (d.tab) {
    tab = d.tab
    drawDetail()
    $('.tabbody').scrollTop = 0
  }
  if (d.view) {
    view = d.view
    drawTree()
  }
  if (d.fold !== undefined) {
    if (folded.has(d.fold)) folded.delete(d.fold)
    else folded.add(d.fold)
    drawTree()
  }
  if (d.select !== undefined) {
    nodeId = d.select
    tab = 'result'
    if (task(nodeId)?.parent) folded.delete(task(nodeId).parent)
    drawTree()
    drawDetail()
    $('.tabbody').scrollTop = 0
    if (innerWidth <= 770) $('#inspector').scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
})
setInterval(() => {
  if (run && $('#elapsed')) $('#elapsed').textContent = elapsed(run.started, run.ended)
}, 1000)
watch()
