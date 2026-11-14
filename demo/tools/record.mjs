/**
 * Step 2 of the build: drive the real app through every scene and record it.
 *
 * The video is the master clock. Each scene is held on screen for exactly as
 * long as its narration takes to say (from build/narration.json), and the
 * moment each scene actually started is written to build/timeline.json so the
 * mux step can lay the voice track down against it. That way a slow page load
 * shifts the audio with it instead of drifting out of sync.
 */

import { mkdirSync, readFileSync, writeFileSync, rmSync, existsSync, renameSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { chromium } from "playwright";

import { scenes, BASE } from "../scenes.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..");
const BUILD = join(ROOT, "build");
const VIDEO_DIR = join(BUILD, "video");

const WIDTH = 1600;
const HEIGHT = 900;
// A beat of silence after each line so captions do not snap to the next one.
const SCENE_GAP_MS = 900;
const LEAD_IN_MS = 1200;

const narration = JSON.parse(readFileSync(join(BUILD, "narration.json"), "utf8"));
const byId = Object.fromEntries(narration.map((n) => [n.id, n]));
const overlaySource = readFileSync(join(HERE, "overlay.js"), "utf8");

rmSync(VIDEO_DIR, { recursive: true, force: true });
mkdirSync(VIDEO_DIR, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const firstLine = (err) => String(err?.message || err).split("\n")[0];

/** Everything a scene can ask the browser to do. */
function makeUI(page) {
  const centre = { x: WIDTH / 2, y: HEIGHT / 2 };
  let mouse = { ...centre };

  // When the narration for the current scene should start. A scene opens by
  // getting the screen ready - navigating, waiting out the dashboard's API
  // calls, scrolling a panel into view - and the voice must not describe a
  // panel that is still scrolling into place. The first ui.wait() in a scene
  // is exactly the moment the setup is done and the screen is being held for
  // the viewer, so that is the cue.
  let cueAt = null;

  const overlay = async (fn, ...args) => {
    try {
      await page.evaluate(fn, ...args);
    } catch {
      /* a navigation swallowed it; the overlay re-applies itself on load */
    }
  };

  /** Glide rather than teleport, so the on-screen pointer reads as a hand. */
  async function moveTo(x, y, steps = 26) {
    const from = { ...mouse };
    for (let i = 1; i <= steps; i++) {
      const t = i / steps;
      const eased = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
      await page.mouse.move(from.x + (x - from.x) * eased, from.y + (y - from.y) * eased);
      await sleep(8);
    }
    mouse = { x, y };
  }

  async function locate(selector) {
    const loc = page.locator(selector).first();
    await loc.waitFor({ state: "visible", timeout: 12000 });
    return loc;
  }

  const ui = {
    // What the overlay should be showing. A full page load destroys the
    // overlay's own copy of this, so every navigation re-applies it from here.
    current: { chapter: "", text: "", progress: 0, card: null },

    async restoreOverlay() {
      await page
        .waitForFunction(() => window.__demo?.ready?.(), null, { timeout: 8000 })
        .catch(() => {});
      const { chapter, text, progress, card } = ui.current;
      await overlay(
        ([c, t, p, cardData]) => {
          window.__demo?.show(c, t, p);
          if (cardData) window.__demo?.showCard(cardData.title, cardData.subtitle);
          else window.__demo?.hideCard();
        },
        [chapter, text, progress, card],
      );
    },

    async go(path) {
      await page.goto(`${BASE}${path}`, { waitUntil: "domcontentloaded", timeout: 30000 });
      await page.waitForLoadState("networkidle", { timeout: 15000 }).catch(() => {});
      await ui.restoreOverlay();
      await sleep(500);
    },

    /** Hold the screen still. The first one in a scene cues the narration. */
    async wait(ms) {
      ui.cue();
      await sleep(ms);
    },

    /** Start the narration here. Called for you by the first `wait`. */
    cue() {
      if (cueAt === null) cueAt = Date.now();
    },

    resetCue() {
      cueAt = null;
    },

    cueTime() {
      return cueAt;
    },

    async scroll(y, ms = 700) {
      await overlay(([target, dur]) => window.__demo?.smoothScrollTo(target, dur), [y, ms]);
      await sleep(ms + 120);
    },

    /** Bring `text` to `offset` pixels below the top of the frame. */
    async scrollToText(text, offset = 150) {
      try {
        const loc = await locate(`text=${text}`);
        let box = await loc.boundingBox();
        if (!box) return;
        const from = await page.evaluate(() => window.__demo?.scrollTop() ?? 0);
        await ui.scroll(Math.max(0, from + box.y - offset), 800);

        // Verify rather than assume: if the smooth scroll could not put it
        // where it was asked to - a nested scroll container, a panel that grew
        // as it loaded - let Playwright do it, which handles any container.
        box = await loc.boundingBox();
        if (!box || box.y < 0 || box.y > HEIGHT - 260) {
          await loc.scrollIntoViewIfNeeded();
          await sleep(250);
          box = await loc.boundingBox();
          if (box && box.y > HEIGHT - 260) {
            const now = await page.evaluate(() => window.__demo?.scrollTop() ?? 0);
            await ui.scroll(Math.max(0, now + box.y - offset), 400);
          }
        }
      } catch {
        console.warn(`  ! scrollToText missed: ${text}`);
      }
    },

    async hover(selector) {
      try {
        const loc = await locate(selector);
        const box = await loc.boundingBox();
        if (!box) return;
        await moveTo(box.x + Math.min(box.width / 2, 26), box.y + Math.min(box.height / 2, 220));
      } catch {
        console.warn(`  ! hover missed: ${selector}`);
      }
    },

    async hoverAway() {
      await moveTo(WIDTH - 120, HEIGHT - 160);
    },

    async click(selector) {
      try {
        const loc = await locate(selector);
        await loc.scrollIntoViewIfNeeded();
        const box = await loc.boundingBox();
        if (!box) return;
        await moveTo(box.x + box.width / 2, box.y + box.height / 2);
        await sleep(220);
        await loc.click({ timeout: 5000 });
        await sleep(420);
      } catch {
        console.warn(`  ! click missed: ${selector}`);
      }
    },

    async clickRowAction(rowText, actionText) {
      await ui.click(`tr:has-text("${rowText}") >> text=${actionText}`);
      await page.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => {});
    },

    async clickCard(text) {
      await ui.click(`text=${text}`);
      await page.waitForLoadState("networkidle", { timeout: 10000 }).catch(() => {});
    },

    async selectByText(currentLabel, optionLabel) {
      try {
        const select = page
          .locator(`select:has(option:text-is("${currentLabel}"))`)
          .first();
        await select.waitFor({ state: "visible", timeout: 5000 });
        const box = await select.boundingBox();
        if (box) await moveTo(box.x + box.width / 2, box.y + box.height / 2);
        await select.selectOption({ label: optionLabel });
        await sleep(500);
      } catch {
        console.warn(`  ! select missed: ${currentLabel} -> ${optionLabel}`);
      }
    },

    async type(selector, text) {
      try {
        const loc = await locate(selector);
        const box = await loc.boundingBox();
        if (box) await moveTo(box.x + box.width / 2, box.y + box.height / 2);
        await loc.click();
        await loc.fill("");
        await loc.type(text, { delay: 55 });
        await sleep(300);
      } catch {
        console.warn(`  ! type missed: ${selector}`);
      }
    },

    async spotlight(selector, label) {
      try {
        const loc = await locate(selector);
        await loc.scrollIntoViewIfNeeded();
        await sleep(250);

        // Keep the highlight clear of the chapter chip at the top and the
        // caption bar at the bottom: park it in the upper third of the frame.
        let box = await loc.boundingBox();
        if (!box) return;
        const safeTop = 110;
        const safeBottom = HEIGHT - 230;
        if (box.y < safeTop || box.y + box.height > safeBottom) {
          const scrollY = await page.evaluate(() => window.__demo?.scrollTop() ?? 0);
          const target = Math.max(0, scrollY + box.y - HEIGHT * 0.3);
          await ui.scroll(target, 650);
          box = await loc.boundingBox();
          if (!box) return;
        }
        await sleep(150);
        // Bottom-of-page targets cannot be scrolled clear of the subtitle, so
        // send the subtitle to the top for as long as they are lit.
        const collides = box.y + box.height > safeBottom;
        await overlay(
          ([rect, text, where]) => {
            window.__demo?.captionAt(where);
            window.__demo?.spotlight(rect, text);
          },
          [
            { top: box.y, left: box.x, width: box.width, height: box.height },
            label || "",
            collides ? "top" : "bottom",
          ],
        );
      } catch (err) {
        console.warn(`  ! spotlight missed: ${selector} (${firstLine(err)})`);
      }
    },

    async clearSpotlight() {
      await overlay(() => window.__demo?.clearSpotlight());
      await sleep(250);
    },

    async logout() {
      await page.evaluate(() => {
        try {
          localStorage.clear();
          sessionStorage.clear();
        } catch {
          /* storage can be blocked; the login page still works */
        }
      });
    },
  };

  return ui;
}

async function main() {
  const browser = await chromium.launch({
    args: ["--force-device-scale-factor=1", "--hide-scrollbars", "--disable-gpu-vsync"],
  });
  const context = await browser.newContext({
    viewport: { width: WIDTH, height: HEIGHT },
    recordVideo: { dir: VIDEO_DIR, size: { width: WIDTH, height: HEIGHT } },
    locale: "en-IN",
    timezoneId: "Asia/Kolkata",
    deviceScaleFactor: 1,
  });
  await context.addInitScript(overlaySource);

  const page = await context.newPage();
  page.setDefaultTimeout(10000);
  const ui = makeUI(page);

  // DEMO_SCENES=09,12,20 records just those, for checking selectors without
  // sitting through the whole thing. Unset records everything.
  const only = (process.env.DEMO_SCENES || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  const running = only.length
    ? scenes.filter((s) => only.some((o) => s.id.startsWith(o)))
    : scenes;

  // Recording starts with the first page; everything is timed from here.
  const t0 = Date.now();
  const at = () => Date.now() - t0;
  const timeline = [];

  await page.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
  await sleep(LEAD_IN_MS);

  for (const [index, scene] of running.entries()) {
    const line = byId[scene.id];
    if (!line) throw new Error(`No narration recorded for scene ${scene.id}`);
    const holdMs = Math.round(line.seconds * 1000);
    const progress = (index + 1) / running.length;

    console.log(
      `[${String(index + 1).padStart(2, "0")}/${scenes.length}] ${scene.id} ` +
        `· ${line.seconds.toFixed(1)}s · ${scene.chapter}`,
    );

    const startedAt = at();
    ui.resetCue();

    ui.current = {
      chapter: scene.chapter,
      text: scene.narration,
      progress,
      card: scene.card || null,
    };
    await ui.restoreOverlay();

    if (scene.run) {
      try {
        await scene.run(page, ui);
      } catch (err) {
        console.warn(`  ! scene ${scene.id} action failed: ${err.message}`);
      }
    }

    // The line is anchored to the cue - the moment the screen settled - not to
    // the top of the scene, so the voice never runs ahead of what it describes.
    // A scene that never held still falls back to its own start.
    const cueMs = ui.cueTime() === null ? startedAt : ui.cueTime() - t0;
    const setupMs = cueMs - startedAt;
    if (setupMs > 1500) {
      console.log(`     ${(setupMs / 1000).toFixed(1)}s of setup before the line starts`);
    }

    // Hold until the line has finished being spoken, counting from the cue.
    const endAt = cueMs + holdMs;
    if (at() < endAt) await sleep(endAt - at());
    await sleep(SCENE_GAP_MS);

    timeline.push({
      id: scene.id,
      chapter: scene.chapter,
      startMs: cueMs, // where the narration goes
      sceneStartMs: startedAt, // where the chapter actually begins
      setupMs,
      endMs: at(),
      audioSeconds: line.seconds,
    });
  }

  await page.evaluate(() => {
    window.__demo?.show("", "", 1);
    window.__demo?.clearSpotlight();
  });
  await sleep(1200);

  const totalMs = at();
  const video = page.video();
  await context.close(); // the webm is only finalised on close
  await browser.close();

  const raw = await video.path();
  const target = join(BUILD, "walkthrough-silent.webm");
  rmSync(target, { force: true });
  renameSync(raw, target);
  if (existsSync(VIDEO_DIR)) rmSync(VIDEO_DIR, { recursive: true, force: true });

  writeFileSync(
    join(BUILD, "timeline.json"),
    JSON.stringify({ totalMs, width: WIDTH, height: HEIGHT, scenes: timeline }, null, 2),
    "utf8",
  );

  console.log(
    `\nRecorded ${(totalMs / 1000 / 60).toFixed(1)} minutes to build/walkthrough-silent.webm`,
  );
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
