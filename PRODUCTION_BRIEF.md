# PRODUCTION BRIEF: FroggerNauter v2, POV Survival (Season 1)

Series bible and permanent locked rules. Read `START_HERE_FREEMILK.md` first; it wins on any conflict.

## 1. What the series is
- Channel: **FroggerNauter**. Series: **POV Survival**. Format: vertical 1080x1920, 30 fps, **62 to 70 s**.
- Premise: second-person "POV: You're dropped / trapped in ..." survival through deep time and extreme places, narrated by the living **Spaceman FroggerNauter** inside a cyan **FN-CAM** comms monitor.
- Goal: clean, high-production, fast-paced, attention-grabbing videos people do not scroll past. The channel is a trend setter, not a copy of forgettable videos.
- Cadence target: **2 episodes a day** (12:00 PM ET and 7:00 PM ET) once Ben approves the format. Ben posts manually unless he says otherwise.
- Length qualifies for TikTok Creator Rewards (60 s+) and YouTube Shorts, and 10 episodes stitch into one 10+ minute YouTube compilation.

## 2. Permanent locked rules
1. **Repo isolation:** `mrgraycat/froggernauter-v2` only. Never mix with `cage-chaos` or older frog repos.
2. **Approval gate:** `main` untouched until Ben explicitly approves the review MP4. Work on `preview/<ep-slug>`.
3. **Stills-first QA:** post `qa/contact_sheet.jpg`, `qa/hud_max_width.jpg`, `qa/loop_seam.jpg` + commit SHA on Issue #1 before full renders.
4. **Style 3 museum-realism:** all real moving AI video clips, zero slideshow feel, 2 to 3.5 s cuts, animals head-first in direction of travel, hero creatures large in frame.
5. **Spaceman FroggerNauter:** approved master `assets/fn-master.jpg` (clear dome, solid black visor with glowing cyan rim, white suit, 3-bar cyan chest panel, FN shoulder patch). Alive and present, never a sticker. Inside FN-CAM at `x=40..430, y=1295..1690`, torso flush to the monitor bottom, zero floating gap.
6. **Voice:** `voice/ben-barkimedes-ref-clip.wav`, ChatterboxTTS, seed 21, no pitch shift, no `atempo`, same polish chain, no fallback voice.
7. **Script:** dry, gritty, swaggering Cockney-tinged Butcher cadence; monetization-safe (no F-bombs, no references to The Boys); second-person sensory immersion; chained open loops; comment debate hook; follow hook teasing the next episode.
8. **Sourcing first:** `SOURCING.md` before the script; every date, size, and claim traced to peer-reviewed papers or major natural history museums; short citation in the HUD source chip.
9. **HUD max-digit audit:** every pill, badge, source line, and 2-line caption checked at its longest text / max-digit value. Zero overflow, clipping, or FN-CAM overlap.
10. **Loop + compilation:** `main_body_vo.wav` and `loop_bridge_vo.wav` kept separate; standalone loops seamlessly; chapter mode feeds the compilation.
11. **Music:** original copyright-clear D-minor dark cinematic thriller score in `scripts/assemble_short.py`, voice-ducked, mean -15.5 to -16.0 dB, peak <= -1.0 dB.
12. **File size:** review/final MP4 under 35 to 40 MB (CRF 20 or 21, H.264/AAC); review via Actions artifacts.
13. **Altered or synthetic content:** disclose on YouTube ("Yes") because visuals and voice are AI-generated/cloned.

## 3. Episode folder contract
```
episodes/<ep-slug>/
  SOURCING.md            science sourcing (required)
  voice_lines.json       lines for generate_fn_voice.py
  line_specs.json        line order, poses, HUD meter values, badges, sources (for prep_audio.py)
  voice/                 raw per-line WAVs (not committed)
  audio/
    vo_timeline.json     timings, HUD text per line, frame RMS
    standalone_vo.wav    body + loop bridge
    main_body_vo.wav     body only (chapter)
    loop_bridge_vo.wav   loop bridge only
  clips/                 ~10 moving 9:16 clips
  storyboard.json        shots, relative paths
  out/                   renders (gitignored MP4s), chapter_manifest.json, thumbnail
  qa/                    contact_sheet.jpg, hud_max_width.jpg, loop_seam.jpg, qa_report.json
  upload_pack.md         copy-paste posting pack
```

### storyboard.json fields
Required: `episode_id`, `title`, `series`, `part`, `fps` (30), `width` (1080), `height` (1920), `vo_timeline`, `standalone_vo`, `main_body_vo`, `loop_bridge_vo`, `output_mp4`, `chapter_manifest`, `shots`.
Optional: `anim_dir` (default `work/fn_anim`), `meter_prefix` (default `DEPTH`), `meter_suffix` (default `FT`), `meter_thousands_comma`, `default_chip` (default `POV SURVIVAL • PART 1`; set the right PART number), `crf`, `maxrate`, `bufsize`.
Each shot: `clip`, `clip_start`, `dur`, optional `zoom0`, `zoom1`, `shake`, `sfx` (`boom`, `sonar`, `whoosh`), and on the final shot optional `loop_end` (`duration`, `source_duration`, `crossfade`) for a standalone visual return to the opening shot.
Paths are relative to the episode folder (`anim_dir` is relative to the repo root).

## 4. Upload-pack checklist (deliver with every episode)
Create `episodes/<ep-slug>/upload_pack.md` with ready-to-paste blocks:

**YouTube Shorts title** (under 100 chars, include `#shorts`), for example Pilot #1:
```text
POV: You're Dropped in the Prehistoric Ocean (Part 1) #shorts
```

**YouTube Shorts description**: 2 to 3 sentence hook + debate question + "Subscribe for Part N+1" + Sources list (author, year, journal or museum) + hashtags.

**YouTube tags**: comma-separated, topic keywords + `froggernauter`.

**YouTube settings**
- Category: `Science & Technology`
- Audience: `No, it's not made for kids`
- Altered or synthetic content: `Yes`

**Pinned comment** (post and pin immediately on YouTube and TikTok): the debate question, for example Pilot #1:
```text
Megalodon (up to 80 ft) vs. Livyatan (50 ft killer sperm whale with 14-inch teeth) in open water. Who walks away alive? Drop your pick below!
```

**TikTok caption**: hook sentence + debate question + 4 to 6 hashtags.

**Thumbnail**: `out/<ep-slug>_thumb.jpg`, 1080x1920, Pilot #1 poster style (`scripts/make_thumb.py`).

Every factual claim in the description must match `SOURCING.md`.

## 5. 10+ minute YouTube compilation assembly spec (`compilation-s1`)
- Input: the **chapter** renders (`--mode chapter`) of Episodes 1 to 10, in order, using each `out/chapter_manifest.json`.
- Strip every Short loop bridge. Replace with smooth chapter-to-chapter bridges (short audio sting + visual transition, FroggerNauter intro line for the next chapter).
- Add a tight opening hook (best 3 to 5 s moments from the season) and a proper ending with subscribe prompt.
- Target **10+ minutes** total (Season 1 chapters are about 60 s each, so about 10 to 11 minutes plus bridges).
- Deliver **16:9 widescreen** 1920x1080 for the long-form upload. Vertical footage is centered with a matching blurred/darkened fill or HUD side panels; keep FN-CAM and captions legible. Also keep the vertical masters for reference.
- YouTube chapter timestamps in the description (one per episode), sources for all episodes, and a **1280x720 16:9 thumbnail**.
- Same loudness target: mean -15.5 to -16.0 dB, peak <= -1.0 dB. Keep the upload under YouTube limits; the repo copy stays under 40 MB only if committed, otherwise deliver via Actions artifact or external link agreed with Ben.
- Same approval gate: preview branch `preview/compilation-s1`, stills-first contact sheet, Ben approves before `main`.

## 6. Season 1 slots
See the roadmap table in `START_HERE_FREEMILK.md` section 5.
