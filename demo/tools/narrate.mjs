/**
 * Step 1 of the build: turn every scene's narration into a WAV and measure it.
 *
 * Durations have to exist before recording, because the recorder holds each
 * scene on screen for exactly as long as its line takes to say. The result is
 * written to build/narration.json.
 */

import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { scenes } from "../scenes.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..");
const BUILD = join(ROOT, "build");
const AUDIO = join(BUILD, "audio");

const VOICE = process.env.DEMO_VOICE || "Heera"; // Heera (en-IN, f), Ravi (en-IN, m), Zira, David, Mark
// Heera's own pace reads as slow for an explainer, so the default runs it a
// quarter faster. 1.0 is the voice's natural speed; much past 1.4 it clips.
const RATE = process.env.DEMO_RATE || "1.25";

/** Duration in seconds of a RIFF/WAVE file, read from its header. */
function wavDuration(path) {
  const buf = readFileSync(path);
  if (buf.toString("ascii", 0, 4) !== "RIFF" || buf.toString("ascii", 8, 12) !== "WAVE") {
    throw new Error(`${path} is not a RIFF WAVE file`);
  }
  let offset = 12;
  let byteRate = null;
  while (offset + 8 <= buf.length) {
    const id = buf.toString("ascii", offset, offset + 4);
    const size = buf.readUInt32LE(offset + 4);
    if (id === "fmt ") byteRate = buf.readUInt32LE(offset + 16);
    if (id === "data" && byteRate) return size / byteRate;
    offset += 8 + size + (size % 2); // chunks are word-aligned
  }
  throw new Error(`${path}: no data chunk found`);
}

mkdirSync(AUDIO, { recursive: true });

const lines = scenes.map((s) => ({ id: s.id, text: s.narration }));
const manifest = join(BUILD, "lines.json");
writeFileSync(manifest, JSON.stringify(lines, null, 2), "utf8");

// --measure-only re-reads whatever WAVs are already in build/audio instead of
// synthesising. That is the door in for human narration: record your own takes
// over the same scene ids, measure them, then re-record and mux.
const measureOnly = process.argv.includes("--measure-only");

if (measureOnly) {
  console.log(`Measuring the ${lines.length} WAVs already in build/audio...`);
} else {
  console.log(`Synthesising ${lines.length} narration lines with the "${VOICE}" voice...`);
  execFileSync(
    "powershell.exe",
    [
      "-NoProfile",
      "-ExecutionPolicy", "Bypass",
      "-File", join(HERE, "tts.ps1"),
      "-ManifestPath", manifest,
      "-OutDir", AUDIO,
      "-Voice", VOICE,
      "-Rate", RATE,
    ],
    { stdio: "inherit" },
  );
}

let total = 0;
const narration = scenes.map((s) => {
  const file = join(AUDIO, `${s.id}.wav`);
  if (!existsSync(file)) throw new Error(`Missing narration audio for ${s.id}`);
  const seconds = wavDuration(file);
  total += seconds;
  return { id: s.id, chapter: s.chapter, seconds, file, words: s.narration.split(/\s+/).length };
});

writeFileSync(join(BUILD, "narration.json"), JSON.stringify(narration, null, 2), "utf8");

const mins = Math.floor(total / 60);
const secs = Math.round(total % 60);
console.log(`\nSpoken length: ${mins}m ${secs}s across ${narration.length} scenes.`);
console.log("Longest lines:");
[...narration]
  .sort((a, b) => b.seconds - a.seconds)
  .slice(0, 5)
  .forEach((n) => console.log(`  ${n.seconds.toFixed(1)}s  ${n.id}`));
