# START HERE, FREEMILK: FroggerNauter v2 (POV Survival) Master Guide

Welcome, Freemilk! **Read this one file top to bottom before you start.** It pulls together everything Ben locked for the revamped FroggerNauter series, modeled on the `cage-chaos` handoff and its lessons learned.

> **Golden rule:** when anything in `README.md` or `PRODUCTION_BRIEF.md` disagrees with this guide, **this guide and the "Locked Non-Negotiable Specs" win.** Ben's latest message always wins over any doc.

---

## 0. Golden Rule and Repo Isolation (read first)

- This repo, **`mrgraycat/froggernauter-v2`**, is **100% standalone**.
- **NEVER** mix assets, scripts, voices, commits, branches, or Issue #1 updates from `mrgraycat/cage-chaos` or any older frog repo into this one, and never paste an update meant for another repo here.
- Every Issue #1 update must name this repo and the exact commit SHA so a cross-repo paste is caught immediately.
- Do not edit `main`. Do not force-push.

## 1. Your job

Produce **Season 1 Episodes 3 to 10** of *POV Survival* and the **10+ minute Season 1 YouTube compilation**, in exactly the approved Pilot #1 style.

- **Pilot #1** (`episodes/ep01-prehistoric-ocean/`) is the **locked golden reference**. Ben approved it as "perfect". Match it.
- **Episode 2** (Carboniferous Giant Bugs) is finished by the FroggerNauter bot, not by you.
- Reference video: `exports/ready-to-publish/ep01-prehistoric-ocean-ref.mp4` (approved Pilot #1, re-encoded at CRF 21 to 33.8 MB).
- Reference stills: `episodes/ep01-prehistoric-ocean/qa/frame_56s_fncam.jpg`, `qa/fncam_4actions.jpg`, `qa/frame_56s_depth3600.jpg`, `qa/hud_max_width.jpg`, `qa/contact_sheet.jpg`.

## 2. Branch and approval gate

- **`main` stays untouched until Ben explicitly approves the review MP4.**
- All episode work goes on a **`preview/<ep-slug>`** branch, for example `preview/ep03-ice-age`.
- Review MP4s are delivered as **GitHub Actions artifacts** (workflow `Episode preview render`), not committed.
- Only after Ben approves: open a PR from `preview/<ep-slug>` into `main` (or merge when Ben says so). Never merge yourself before that.

```bash
git clone https://github.com/mrgraycat/froggernauter-v2.git
cd froggernauter-v2
git checkout -b preview/ep03-ice-age
# ... work, commit, push the preview branch ...
git push -u origin preview/ep03-ice-age
```

## 3. Stills-First QA Gate (mandatory)

**Before running a full MP4 render**, and again with every full render, post on **Issue #1**:

1. `qa/contact_sheet.jpg`: 12 frames across the episode. Check motion, framing, creature size in frame, animals moving head-first, FN-CAM.
2. `qa/hud_max_width.jpg`: the **longest-text HUD pill check**. Frames where the meter shows its longest / max-digit value (for example `DEPTH 3,600 FT`), the longest badge, the longest source line, and the longest caption.
3. `qa/loop_seam.jpg`: last frame vs first frame for the seamless loop.
4. The **exact commit SHA** and the branch name.

If a still shows a problem, fix it before spending a full render. Stills catch floating characters, bad framing, tiny creatures, and overflowing text far faster than full rerenders.

**Never claim a shot is fixed unless the stills prove it.** If FroggerNauter is facing away, floating, cut off, or text overflows, say so and fix it.

## 4. Locked Non-Negotiable Specs

### Visual style: Style 3, museum-realism
- Real **moving 9:16 documentary footage** (1080x1920, 30 fps). **Zero slideshow feel.**
- **Fast 2 to 3.5 s cuts.** Animals move **head-first in the direction of travel**.
- Hero creatures must be **large and readable in frame** (Episode 2 QA rejected a *Meganeura* that was too small and a *Hibbertopterus* that looked like a horseshoe crab).
- Clean, high-production, fast-paced, attention-grabbing. Never a video people scroll past and forget.

### Living Spaceman FroggerNauter in the FN-CAM monitor
- Approved master: `assets/fn-master.jpg`. Clear round dome helmet (translucent glass, the scene shows through), **solid black visor with glowing cyan rim** over his eyes, white spacesuit, 3-bar cyan chest panel, FN shoulder patch.
- He is **real, alive, and present as the narrator**: lifelike motion beyond mouth movement. Never a flat sticker or cutout.
- Four reusable animated loops: `talking`, `pointing`, `shocked`, `deadpan`, regenerated from `assets/fn_anim_raw/*.mp4` by `scripts/extract_fn_anim.py` into `work/fn_anim/`.
- He sits inside the glowing cyan **`FN-CAM`** HUD monitor at **`x=40..430, y=1295..1690`**, torso **flush to the bottom border of the monitor, zero floating gap**, safely above TikTok's bottom UI and below 1-line and 2-line captions.

### Voice
- Ben's locked **Butcher-style clone**: `voice/ben-barkimedes-ref-clip.wav`, ChatterboxTTS, **`seed: 21`**.
- **NO pitch shift. NO `atempo`.** Same polish chain (`scripts/prep_audio.py`).
- **Zero fallback TTS voice.** If the clone fails, stop and report it on Issue #1.
- Never ask Ben how to pronounce a word. Research it and use a natural everyday spelling, or reword the line.

### Persona and scripting
- Dry, gritty, swaggering **Cockney-tinged Butcher cadence**: "Oi", "mate", "bloody", "diabolical", blunt deadpan wit.
- **100% monetization-safe**: no F-bombs, **no references to The Boys**.
- **Chase Hughes-style psychological retention**: second-person sensory immersion ("Feel that cold current tugging at your ankles?"), chained open loops ("Reckon that armored jaw finishes you? Wrong. Look fifty feet below it."), and a strong comment debate hook plus follow hook.
- Loop bridge line ends mid-sentence so the standalone loops straight back into the hook (Pilot #1: "Next time cold water brushes your ankle, mate, just be bloody glad" -> "This prehistoric ocean isn't what's waiting underneath you.").

### Science fact sourcing first
- Write **`SOURCING.md`** tracing **every date, size, and claim** to peer-reviewed papers or major natural history museums **BEFORE** finalizing the script.
- Show the short citation on screen in the HUD source chip.

### HUD Max-Digit Audit Rule
- Always verify **every HUD pill, badge, source line, and 2-line caption at its longest text / max-digit value** (for example 4-digit depths like `DEPTH 3,600 FT`).
- **Zero overflow, clipping, or overlap with `FN-CAM`.**
- The engine supports a configurable top-left meter label/unit (`meter_prefix`, `meter_suffix`, `meter_thousands_comma`), a configurable PART chip (`default_chip`), and auto-shrinking long captions. Use them, but still check the stills.

### Seamless loop + 10+ minute compilation architecture
- Keep `audio/main_body_vo.wav` (about 59 to 62 s) and `audio/loop_bridge_vo.wav` (about 3.5 to 4.5 s) **separate**. Standalone total **62 to 70 s**.
- `--mode standalone` renders the Short/TikTok with the loop bridge so it loops seamlessly.
- `--mode chapter` renders the clean loop-free chapter for the compilation.
- Optional per-shot `loop_end` visual return-to-opening crossfade exists for episodes whose last shot does not naturally match the opening.
- Episodes 1 to 10 must stitch cleanly into a **10+ minute 16:9 YouTube compilation** with smooth chapter bridges.

### Music
- Original **100% copyright-clear D-minor dark cinematic thriller score**, built into `scripts/assemble_short.py` (sub-bass pulse, heartbeat percussion, pads/strings, eerie plucks, tension swells), with voice-driven sidechain ducking.
- Final mix: mean **-15.5 to -16.0 dB**, peak **<= -1.0 dB** (Pilot #1 reference: mean -15.8 dB, peak -1.3 dB).
- Never use copyrighted or platform-library music baked into the MP4.

### GitHub file size cap
- Compress review/final MP4s to **under 35 to 40 MB** (`--crf 20` or `21`, or storyboard `"crf"`, H.264/AAC).
- Upload review MP4s as **GitHub Actions artifacts first**. Do not commit MP4s to `main` before Ben approves.
- Never commit the extracted RGBA PNG frames, `work/`, scratch folders, or temp WAVs.

## 5. Season 1 roadmap (Episodes 3 to 10 for Freemilk)

| Slot | Slug | Working title | Branch |
|---|---|---|---|
| 1 | `ep01-prehistoric-ocean` | POV: Dropped in the Prehistoric Ocean | locked reference (approved) |
| 2 | `ep02-giant-bugs` | POV: Trapped in the Carboniferous (Giant Bugs) | made by FroggerNauter bot |
| 3 | `ep03-ice-age` | POV: Trapped in the Ice Age | `preview/ep03-ice-age` |
| 4 | `ep04-jurassic-giants` | POV: Jurassic Giants | `preview/ep04-jurassic-giants` |
| 5 | `ep05-cretaceous-hell` | POV: Cretaceous Hell | `preview/ep05-cretaceous-hell` |
| 6 | `ep06-cambrian-weirdos` | POV: Cambrian Weirdos | `preview/ep06-cambrian-weirdos` |
| 7 | `ep07-permian-extinction` | POV: The Permian Extinction | `preview/ep07-permian-extinction` |
| 8 | `ep08-deepest-mariana-trench` | POV: The Deepest Mariana Trench | `preview/ep08-deepest-mariana-trench` |
| 9 | `ep09-deadliest-islands` | POV: Deadliest Islands | `preview/ep09-deadliest-islands` |
| 10 | `ep10-earth-100m-years-future` | POV: Earth 100 Million Years in the Future | `preview/ep10-earth-100m-years-future` |
| S1 | `compilation-s1` | Season 1, 10+ minute YouTube compilation | `preview/compilation-s1` |

Working titles are proposals; Ben can rename any slot. Each episode's follow line teases the next slot.

### Raw 9:16 AI clips
Each episode needs about **10 moving 9:16 AI video clips** in `episodes/<ep-slug>/clips/`. If you cannot generate them yourself, **post the 10 clip prompts in Issue #1 and tag `[Need Clips]`**. The FroggerNauter bot generates them and pushes them to your `preview/<ep-slug>` branch. Clip prompts must ask for museum-realism documentary footage, vertical 9:16, continuous motion, creature large in frame, head-first movement, no text, no logos.

## 6. Episode workflow

1. `git checkout -b preview/epNN-slug`
2. Research and write `episodes/epNN-slug/SOURCING.md`.
3. Write the Butcher-style script and `voice_lines.json` (see Pilot #1 `voice_lines.json` and `line_specs.json`).
4. Generate voice: `python3 scripts/generate_fn_voice.py episodes/epNN-slug/voice_lines.json --out episodes/epNN-slug/voice`
5. Build `line_specs.json`, then `python3 scripts/prep_audio.py --episode episodes/epNN-slug`
6. Get the 10 clips (or post `[Need Clips]`), then write `storyboard.json` modeled on Pilot #1 (relative paths).
7. `python3 scripts/extract_fn_anim.py` (once per clone).
8. **Stills-first:** render, then `python3 scripts/make_qa_stills.py --episode episodes/epNN-slug`, inspect, and post stills + SHA on Issue #1. Or run the **Episode preview render** workflow on your branch.
9. Full standalone render at `--crf 21`, plus `--mode chapter`. Check `qa_report.json`.
10. Make the thumbnail with `scripts/make_thumb.py` and write the upload pack (`PRODUCTION_BRIEF.md`).
11. Post the update on Issue #1 and wait for Ben. **Nothing goes to `main` until Ben approves.**

## 7. Issue #1 posting template (every update)

```
[Freemilk] <ep-slug> update
- Repo: mrgraycat/froggernauter-v2
- Branch: preview/<ep-slug>
- Commit SHA: <full sha>
- Stage: sourcing | script | voice | stills-first QA | full render | fixes
- Stills-First QA: contact_sheet.jpg, hud_max_width.jpg (longest text / max digits), loop_seam.jpg (attach images)
- Actions artifact: <link to review MP4 + QA stills artifact>
- Checks: duration __ s | mean __ dB | peak __ dB | size __ MB | DECODE_OK
- Known issues / questions:
- Status: READY FOR BEN REVIEW | IN PROGRESS | BLOCKED
```

## 8. Delivery checklist
- [ ] `SOURCING.md` traces every claim to a paper or major museum.
- [ ] Butcher cadence, monetization-safe, retention loops, debate + follow hooks.
- [ ] Locked voice: seed 21, no pitch shift, no `atempo`, no fallback voice.
- [ ] Style 3 moving footage, 2 to 3.5 s cuts, creatures large and head-first.
- [ ] FN-CAM grounded, torso flush, zero floating gap, captions clear of the helmet.
- [ ] HUD max-digit / longest-text check passed.
- [ ] Standalone 62 to 70 s and loops seamlessly; chapter render made.
- [ ] Mean -15.5 to -16.0 dB, peak <= -1.0 dB, DECODE_OK, MP4 under 35 to 40 MB.
- [ ] Upload pack included.
- [ ] Issue #1 updated with SHA, branch, stills, artifact link.
- [ ] Ben approved before anything lands on `main`.
