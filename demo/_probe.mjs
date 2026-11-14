import { chromium } from "playwright";
const b = await chromium.launch();
const c = await b.newContext({ viewport: { width: 1600, height: 900 } });
const p = await c.newPage();
await p.goto("http://demo.localhost:5173/login");
await p.fill('input[type="email"]', "head@demo.edu");
await p.fill('input[type="password"]', "demo1234");
await p.click('button[type="submit"]');
await p.waitForTimeout(3000);
await p.goto("http://demo.localhost:5173/companies");
await p.waitForLoadState("networkidle");
await p.waitForTimeout(1500);
for (const sel of ["tr:has-text('Infosys')", "tr", "table", "tr:has-text(\"Wipro\")", "text=Infosys"]) {
  const n = await p.locator(sel).count();
  let vis = false;
  try { vis = await p.locator(sel).first().isVisible(); } catch {}
  console.log(sel.padEnd(28), "count:", n, "firstVisible:", vis);
}
const box = await p.locator("tr:has-text('Infosys')").first().boundingBox().catch(e => "ERR " + e.message);
console.log("box:", JSON.stringify(box));
await b.close();
