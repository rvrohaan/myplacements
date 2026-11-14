# Demo video

A narrated walkthrough of the whole product, recorded straight out of the running
app. No screen recorder, no editing timeline: the scenes are a script, the app is
driven through them by Playwright, and the voice track is laid onto the result.

Output: **`MyPlacementAI-walkthrough.mp4`** — about 14 minutes, 1600×900, with
on-screen captions, a chapter chip, a spotlight on whatever is being explained,
and a visible mouse pointer.

## Rebuilding it

Three things must be running first: Postgres, the backend, and the frontend dev
server (see `run_commands.txt` at the repo root). Then seed the demo tenant once:

```bash
cd backend && ./venv/Scripts/python.exe seed_showcase.py
```

That builds the `demo` college — 60 students, 20 companies, 11 drives, a season's
worth of offers, communications, training records and daily updates — at
`http://demo.localhost:5173`. It is deterministic, and re-running replaces only
that college.

Then, from this folder:

```bash
npm install && npx playwright install chromium
npm run build
```

`npm run build` is the three steps in order:

| Step | Command | What it does |
| --- | --- | --- |
| 1 | `npm run narrate` | Speaks every line in `scenes.mjs` to a WAV and measures it → `build/narration.json` |
| 2 | `npm run record` | Drives the app through the scenes, recording `build/walkthrough-silent.webm` and the scene start times |
| 3 | `npm run mux` | Delays each line to its scene's start time, mixes, and encodes the MP4 |

Narration is synthesised **before** recording on purpose: the recorder holds each
scene on screen for exactly as long as its line takes to say, and writes down when
each scene actually began. A slow page load moves the voice with it rather than
drifting out of sync.

`node tools/script-doc.mjs` writes `walkthrough-script.md` — the same script with
timestamps, for YouTube chapters or for re-recording the narration by hand.

## Changing it

- **The words and the clicks** live together in `scenes.mjs`, one entry per scene.
  Edit the `narration` and re-run all three steps; edit only a `run` block and you
  can skip `narrate`.
- **The voice and its pace**: `DEMO_VOICE=Ravi npm run narrate`. Installed voices
  are Heera and Ravi (Indian English), Zira, David and Mark (US English). These
  are the Windows OneCore voices, reached through WinRT — nothing to install, and
  no registry changes.
- **Speed**: `DEMO_RATE` defaults to `1.25`. 1.0 is the voice's natural pace,
  which reads as slow for an explainer; past about 1.4 it starts to clip. Changing
  it changes how long each scene is held, so re-run `record` and `mux` after it,
  not just `narrate`.
- **Record part of it** while you are working on a scene:
  `DEMO_SCENES=09,12,20 npm run record`.
- **The look** — caption bar, spotlight, cursor, title cards — is
  `tools/overlay.js`, injected into every page.

## If a scene misses

Selector misses are logged (`! click missed: ...`) and never stop the recording —
you get a scene that holds still instead of a failed run. Check the log after a
build; a miss usually means the UI text changed and the selector in `scenes.mjs`
needs updating.

## Wanting a human voice instead

Record the lines yourself against `walkthrough-script.md`, save each take into
`build/audio/` under the same `<scene-id>.wav` name, then:

```bash
node tools/narrate.mjs --measure-only   # re-measure, do not re-synthesise
npm run record && npm run mux
```

The re-record is needed because scene lengths come from the narration: your takes
will not be the same length as the synthesised ones, and the recorder paces the
video to whatever it is given.
