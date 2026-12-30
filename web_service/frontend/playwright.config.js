import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: 'tests',
  outputDir: 'node_modules/.playwright-results',
  use: {
    baseURL: 'http://collateral.test',
    channel: process.env.PLAYWRIGHT_CHANNEL || 'chrome',
  },
})
