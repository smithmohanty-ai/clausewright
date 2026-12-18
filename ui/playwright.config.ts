import { defineConfig } from "@playwright/test";

const onCi = Boolean(process.env.CI);
const PORT = 4174;
const LEDGER = ".clausewright/e2e/ledger.db";

// Runs the real pipeline on the seeded corpus into a scratch ledger, then serves the
// built review screen and the API from one local server. Every run starts clean.
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    channel: onCi ? undefined : "chrome",
    viewport: { width: 1440, height: 860 },
    deviceScaleFactor: process.env.SHOTS ? 2 : 1,
  },
  webServer: {
    command: `cd .. && rm -f ${LEDGER} && uv run clausewright run --ledger ${LEDGER} > /dev/null && uv run clausewright serve --ledger ${LEDGER} --port ${PORT}`,
    url: `http://127.0.0.1:${PORT}/api/jobs`,
    reuseExistingServer: false,
  },
});
