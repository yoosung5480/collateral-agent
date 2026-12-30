import { test, expect } from '@playwright/test'

const job = {
  jobId: 'example',
  requestTime: '2026-11-30 09:20:10',
  status: 'completed',
  progress: 100,
  elapsedSeconds: 12,
  currentStep: '완료',
  inputFiles: { registry: '등기.pdf', appraisal: '평가.pdf', mortgage_list: '저당.pdf' },
  initialReport: '**검산 결과** 정상',
  downloadUrl: '/api/jobs/example/download',
  steps: [{ id: 'one', label: '파일 확인', status: 'completed' }],
}

// Exercise the production assets without requiring FastAPI, credentials or real PDFs.
test.beforeEach(async ({ page }) => {
  await page.route('**/*', (route) => {
    const path = new URL(route.request().url()).pathname
    if (path === '/') return route.fulfill({ path: '../static/index.html' })
    if (path === '/developer') return route.fulfill({ path: '../static/developer.html' })
    if (path.startsWith('/static/assets/')) return route.fulfill({ path: '..' + path })
    return route.abort()
  })
  await page.route('**/api/dashboard', (route) => route.fulfill({ json: { jobs: [] } }))
})

async function checkLayout(page, width) {
  await page.setViewportSize({ width, height: 900 })
  await expect(page.locator('h1')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
}

test('PDF 입력, 진행 상황, 다운로드, 채팅과 이력 복원', async ({ page }) => {
  let submitted
  let polls = 0
  let restored = false
  const answer = { answer: '총 **3건**', sources: [{ source: 'report.json', jsonPath: '$.total' }] }

  await page.route('**/api/jobs', (route) => {
    submitted = route.request().postDataJSON()
    return route.fulfill({ json: { jobId: job.jobId, requestTime: job.requestTime } })
  })
  await page.route('**/api/jobs/example', (route) => {
    const running = { ...job, progress: 40, status: 'running', initialReport: null }
    const chatHistory = [
      { role: 'assistant', type: 'initial_report', message: job.initialReport },
      { role: 'user', message: '몇 건인가요?' },
      { role: 'assistant', message: answer.answer, sources: answer.sources },
    ]
    if (restored) return route.fulfill({ json: { ...job, chatHistory, ragReady: true, ragChunkCount: 32 } })
    return route.fulfill({ json: polls++ === 0 ? running : job })
  })
  await page.route('**/api/jobs/example/rag/build', (route) =>
    route.fulfill({ json: { jobId: job.jobId, report: job.initialReport, chunkCount: 32 } }),
  )
  await page.route('**/api/jobs/example/chat', (route) => route.fulfill({ json: answer }))

  await page.goto('/')
  await expect(page.locator('#startButton')).toBeDisabled()
  await page
    .locator('#registryInput')
    .setInputFiles({ name: 'bad.txt', mimeType: 'text/plain', buffer: Buffer.from('x') })
  await expect(page.locator('#toast')).toContainText('PDF')
  for (const kind of ['registry', 'appraisal', 'mortgageList']) {
    await page.locator('#' + kind + 'Input').setInputFiles({
      name: kind + '.pdf',
      mimeType: 'application/pdf',
      buffer: Buffer.from('test'),
    })
  }
  await page.locator('#startButton').click()
  await expect(page.locator('#progressLabel')).toHaveText('40%')
  expect(submitted.mortgageList).toEqual({ filename: 'mortgageList.pdf', contentBase64: 'dGVzdA==' })
  await expect(page.locator('#progressLabel')).toHaveText('100%')
  await expect(page.locator('#reportCard strong')).toHaveText('검산 결과')
  await page.locator('#ragButton').click()
  await expect(page.locator('#ragButton')).toContainText('32개 근거')
  await expect(page.locator('#report a')).toHaveAttribute('href', job.downloadUrl)
  await page.locator('#chatInput').fill('몇 건인가요?')
  await page.locator('#chatForm button').click()
  await expect(page.locator('#chatMessages')).toContainText('report.json $.total')
  restored = true
  await page.reload()
  await expect(page.locator('#chatInput')).toBeEnabled()
  await expect(page.locator('#chatMessages .message')).toHaveCount(3)
  for (const width of [1280, 820, 390, 320]) await checkLayout(page, width)
})

test('실패 작업과 모바일 메뉴, 작업 현황', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 810 })
  const failed = { ...job, status: 'failed', error: '오류 발생', initialReport: null, downloadUrl: null }
  await page.route('**/api/dashboard', (route) => route.fulfill({ json: { jobs: [failed], failedJobs: 1 } }))
  await page.route('**/api/jobs/example', (route) => route.fulfill({ json: failed }))
  await page.goto('/')
  await expect(page.locator('#metricFailed')).toHaveText('1')
  await expect(page.locator('#progressPanel')).toContainText('오류 발생')
  await expect(page.locator('#ragButton')).toBeDisabled()
  await expect(page.locator('#report a')).toHaveCount(0)
  await page.getByRole('button', { name: '메뉴' }).click()
  await page.getByRole('link', { name: '작업 현황' }).click()
  await expect(page).toHaveURL(/#dashboard$/)
  await expect(page.locator('#dashboardRows')).toContainText('저당목록')
  await checkLayout(page, 375)
})

test('개발자 화면의 사용량, 비용, 경로', async ({ page }) => {
  const record = {
    ...job,
    costSummary: { totalTokens: 900, inputTokens: 600, outputTokens: 300 },
    ragCostSummary: { llm: { llmCallCount: 9 }, embedding: { embeddingTokens: 455 } },
    paths: { uploadDir: '/example/upload' },
  }
  await page.route('**/api/developer/dashboard', (route) =>
    route.fulfill({ json: { totalJobs: 1, estimatedTotalCostUsd: 0.24, jobs: [record] } }),
  )
  await page.goto('/developer')
  await expect(page.locator('#metricDevCost')).toHaveText('$0.240000')
  for (const text of ['토큰 900', '입력 600', '출력 300', '호출 9회', '토큰 455', '/example/upload']) {
    await expect(page.locator('#developerRows')).toContainText(text)
  }
  await page.locator('#refreshDeveloperDashboard').click()
  await checkLayout(page, 390)
})

test('삭제된 저장 작업을 최신 작업으로 복구하고 드롭한 파일을 유지', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('collateral:lastJobId', 'deleted'))
  await page.route('**/api/jobs/deleted', (route) => route.fulfill({ status: 404 }))
  await page.route('**/api/dashboard', (route) => route.fulfill({ json: { jobs: [job] } }))
  await page.route('**/api/jobs/example', (route) => route.fulfill({ json: job }))
  await page.goto('/#tablet-automation')
  await expect(page.locator('#report a')).toHaveAttribute('href', job.downloadUrl)
  expect(await page.evaluate(() => localStorage.getItem('collateral:lastJobId'))).toBe('example')

  const dataTransfer = await page.evaluateHandle(() => {
    const data = new DataTransfer()
    data.items.add(new File(['test'], '등기부.pdf', { type: 'application/pdf' }))
    return data
  })
  await page.locator('[data-kind="registry"]').dispatchEvent('drop', { dataTransfer })
  await checkLayout(page, 390)
  await expect(page.locator('#registryName')).toContainText('등기부.pdf')
  await expect(page.locator('#startButton')).toBeDisabled()
})
