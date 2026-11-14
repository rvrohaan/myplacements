/**
 * Optional step: write the walkthrough out as a timed shot list.
 *
 * Useful two ways round - as chapter markers to paste under the video, and as a
 * script to read from if somebody wants to re-record the narration in their own
 * voice rather than the synthesised one.
 */

import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { scenes } from "../scenes.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..");
const BUILD = join(ROOT, "build");
const OUT = join(ROOT, "walkthrough-script.md");

const narration = JSON.parse(readFileSync(join(BUILD, "narration.json"), "utf8"));
const timelinePath = join(BUILD, "timeline.json");
const timeline = existsSync(timelinePath)
  ? JSON.parse(readFileSync(timelinePath, "utf8"))
  : null;

// Chapters mark where the section begins on screen, which is a beat earlier
// than where its narration starts (startMs) when the scene had setup to do.
const startById = {};
if (timeline) for (const s of timeline.scenes) startById[s.id] = s.sceneStartMs ?? s.startMs;

const clock = (ms) => {
  const total = Math.round(ms / 1000);
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
};

const secondsById = Object.fromEntries(narration.map((n) => [n.id, n.seconds]));
const totalSeconds = narration.reduce((sum, n) => sum + n.seconds, 0);

const lines = [
  "# MyPlacement.AI — walkthrough script",
  "",
  timeline
    ? `Recorded runtime ${clock(timeline.totalMs)} · ${timeline.width}×${timeline.height} · ${scenes.length} scenes.`
    : `${scenes.length} scenes · about ${Math.round(totalSeconds / 60)} minutes of narration (not yet recorded).`,
  "",
  "Timestamps are where each chapter starts in `MyPlacementAI-walkthrough.mp4`.",
  "Paste the chapter list into a YouTube description and it becomes clickable chapters.",
  "",
  "## Chapters",
  "",
];

for (const scene of scenes) {
  const start = startById[scene.id];
  lines.push(`- ${start === undefined ? "--:--" : clock(start)} — ${scene.chapter}`);
}

lines.push("", "## Narration", "");

for (const [i, scene] of scenes.entries()) {
  const start = startById[scene.id];
  lines.push(
    `### ${String(i + 1).padStart(2, "0")}. ${scene.chapter}`,
    "",
    `*${start === undefined ? "--:--" : clock(start)} · ${secondsById[scene.id].toFixed(1)}s · \`${scene.id}\`*`,
    "",
    scene.narration,
    "",
  );
}

writeFileSync(OUT, lines.join("\n"), "utf8");
console.log(`Wrote ${OUT}`);
