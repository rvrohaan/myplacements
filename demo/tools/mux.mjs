/**
 * Step 3 of the build: lay the narration onto the recording and encode an MP4.
 *
 * Each line is delayed to the exact millisecond its scene started during the
 * recording (build/timeline.json), then the delayed lines are mixed into one
 * track. Nothing is stretched or trimmed, so a line always starts with the
 * screen it describes.
 */

import { execFileSync } from "node:child_process";
import { readFileSync, existsSync, rmSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import ffmpegPath from "ffmpeg-static";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..");
const BUILD = join(ROOT, "build");
const OUT = join(ROOT, "MyPlacementAI-walkthrough.mp4");

const silent = join(BUILD, "walkthrough-silent.webm");
const timeline = JSON.parse(readFileSync(join(BUILD, "timeline.json"), "utf8"));
const narration = JSON.parse(readFileSync(join(BUILD, "narration.json"), "utf8"));
const byId = Object.fromEntries(narration.map((n) => [n.id, n]));

if (!existsSync(silent)) throw new Error("No recording found - run tools/record.mjs first.");

// A uniform nudge for the whole voice track, in milliseconds: positive pushes
// it later, negative earlier. Per-scene timing comes from the recording, so
// this is only for a constant lead or lag across the whole video - which can be
// judged by watching and corrected by re-running mux alone, no re-record.
const OFFSET_MS = Number(process.env.DEMO_AUDIO_OFFSET_MS || 0);

const args = ["-y", "-i", silent];
const filters = [];
const labels = [];

timeline.scenes.forEach((scene, i) => {
  const line = byId[scene.id];
  if (!line) throw new Error(`No audio for scene ${scene.id}`);
  args.push("-i", line.file);
  const delay = Math.max(0, Math.round(scene.startMs + OFFSET_MS));
  // adelay wants one value per channel; the synthesiser gives us mono, which we
  // widen to stereo first so the mix lands centred.
  filters.push(
    `[${i + 1}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,` +
      `adelay=${delay}|${delay}[a${i}]`,
  );
  labels.push(`[a${i}]`);
});

filters.push(
  `${labels.join("")}amix=inputs=${labels.length}:normalize=0:dropout_transition=0,` +
    `dynaudnorm=f=250:g=7,alimiter=limit=0.95[mix]`,
);

args.push(
  "-filter_complex", filters.join(";"),
  "-map", "0:v:0",
  "-map", "[mix]",
  "-c:v", "libx264",
  "-preset", "medium",
  "-crf", "21",
  "-pix_fmt", "yuv420p",
  "-r", "25",
  "-movflags", "+faststart",
  "-c:a", "aac",
  "-b:a", "192k",
  "-shortest",
  OUT,
);

console.log(
  `Encoding ${timeline.scenes.length} narration lines onto the recording` +
    (OFFSET_MS ? ` (shifted ${OFFSET_MS}ms)` : "") +
    "...",
);
rmSync(OUT, { force: true });
execFileSync(ffmpegPath, args, { stdio: ["ignore", "ignore", "inherit"] });

const mb = (statSync(OUT).size / 1024 / 1024).toFixed(1);
const mins = Math.floor(timeline.totalMs / 60000);
const secs = Math.round((timeline.totalMs % 60000) / 1000);
console.log(`\nDone: ${OUT}`);
console.log(`  ${mins}m ${secs}s · ${timeline.width}x${timeline.height} · ${mb} MB`);
