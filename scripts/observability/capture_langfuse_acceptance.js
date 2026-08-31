const fs = require("fs");
const path = require("path");
const { DatabaseSync } = require("node:sqlite");
const { chromium } = require("C:/Users/yzy/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright");

const root = "D:/FILEEEEEEEEEEE/projects/nonlinear-nn-agent/docs/assets/observability/v2/raw";
const cookieDb = "C:/Users/yzy/Desktop/codex/paperstorm-langfuse-guide-2026-08-30/firefox-profile/cookies-consistent.sqlite";
const base = "https://cloud.langfuse.com/project/cmtglro2v0hcuad0dn7wxpei4";
const traceId = process.argv[2];
const sessionId = process.argv[3] || "langfuse-gap-v2-3x4";

if (!traceId) throw new Error("Usage: node capture_langfuse_acceptance.js TRACE_ID [SESSION_ID]");

function loadCookies() {
  const db = new DatabaseSync(cookieDb, { readOnly: true });
  const rows = db.prepare(
    "select host,name,value,path,expiry,isSecure,isHttpOnly,sameSite from moz_cookies " +
    "where host like ? and (name like ? or name=?)"
  ).all("%langfuse%", "%session-token%", "langfuse.project");
  db.close();
  return rows.map((row) => ({
    domain: row.host, name: row.name, value: row.value, path: row.path,
    expires: Number(row.expiry), secure: Boolean(row.isSecure),
    httpOnly: Boolean(row.isHttpOnly),
    sameSite: ({ 0: "None", 1: "Lax", 2: "Strict" })[row.sameSite] || "Lax",
  }));
}

const specs = [
  { file: "01-session-overview.png", url: `${base}/sessions/${sessionId}` },
  { file: "02-trace-overview.png", url: `${base}/traces/${traceId}` },
  { file: "03-plan-gate-guardrail.png", url: `${base}/traces/${traceId}`, click: "guardrail.plan_gate" },
  { file: "04-execution-candidate.png", url: `${base}/traces/${traceId}`, clickPrefix: "execution.candidate." },
  { file: "05-execution-stage.png", url: `${base}/traces/${traceId}`, clicks: ["execution.candidate.r1-candidate-4", "execution.stage.r1-candidate-4.preflight"] },
  { file: "06-scores-and-summary.png", url: `${base}/traces/${traceId}`, click: "Scores" },
];

(async () => {
  fs.mkdirSync(root, { recursive: true });
  const browser = await chromium.launch({ headless: true, executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe" });
  const context = await browser.newContext({ viewport: { width: 1700, height: 1050 } });
  const cookies = loadCookies();
  await context.addCookies(cookies);
  cookies.splice(0, cookies.length);
  const page = await context.newPage();
  const manifest = {};
  for (const spec of specs) {
    await page.goto(spec.url, { waitUntil: "networkidle", timeout: 120000 });
    await page.waitForTimeout(2200);
    if (spec.clicks) {
      for (const label of spec.clicks) {
        const step = page.getByText(label, { exact: true }).last();
        if (await step.count()) {
          await step.click();
          await page.waitForTimeout(1800);
        }
      }
    }
    let target = null;
    if (spec.click) target = page.getByText(spec.click, { exact: true }).last();
    if (spec.clickPrefix) target = page.getByText(new RegExp(`^${spec.clickPrefix.replaceAll(".", "\\.")}`)).last();
    if (target && await target.count()) {
      await target.click();
      await page.waitForTimeout(spec.click === "Scores" ? 4500 : 3000);
    }
    await page.screenshot({ path: path.join(root, spec.file), fullPage: true });
    manifest[spec.file] = { url: page.url(), title: await page.title() };
    console.log(`CAPTURED ${spec.file}`);
  }
  fs.writeFileSync(path.join(root, "manifest.json"), JSON.stringify(manifest, null, 2));
  await browser.close();
})().catch((error) => { console.error(error.message); process.exit(1); });
