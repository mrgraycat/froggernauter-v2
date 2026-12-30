# FroggerNauter v2 (POV Survival)

Production pipeline and FREEMILK handoff for the revamped FroggerNauter *POV Survival* Shorts.

**Freemilk: start with [`START_HERE_FREEMILK.md`](START_HERE_FREEMILK.md).** Series rules: [`PRODUCTION_BRIEF.md`](PRODUCTION_BRIEF.md). Handoff log: Issue #1.

## Layout
```
START_HERE_FREEMILK.md      read-first master guide
PRODUCTION_BRIEF.md         series bible, locked rules, upload pack, compilation spec
assets/fn-master.jpg        approved Spaceman FroggerNauter master
assets/fn_anim_raw/*.mp4    4 compact magenta-screen animation loops (~9.4 MB)
assets/fn_sprites/          thumbnail sprite
assets/fonts/               vendored fonts (Anton, Barlow Condensed, DejaVu Sans Mono)
voice/ben-barkimedes-ref-clip.wav   Ben's locked Butcher-style voice reference
scripts/extract_fn_anim.py  magenta loops -> 30 fps RGBA frames in work/fn_anim/
scripts/generate_fn_voice.py  ChatterboxTTS voice lines (seed 21)
scripts/prep_audio.py       tighten, split body/loop bridge, polish, vo_timeline.json
scripts/assemble_short.py   render engine (FN-CAM, HUD, captions, score)
scripts/make_qa_stills.py   contact sheet, HUD max-width check, loop seam, qa_report.json
scripts/make_thumb.py       1080x1920 poster thumbnail
scripts/lint_repo.py        CI checks
episodes/ep01-prehistoric-ocean/   Pilot #1 locked golden reference
exports/ready-to-publish/ep01-prehistoric-ocean-ref.mp4   approved Pilot #1 (CRF 21, 33.8 MB)
.github/workflows/          ep-lint.yml, ep-render-preview.yml
```

## Quickstart
```bash
sudo apt-get install -y ffmpeg          # or your OS equivalent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Regenerate the RGBA FroggerNauter loops (gitignored work/fn_anim/)
python3 scripts/extract_fn_anim.py

# 2. Render Pilot #1 standalone (Short/TikTok with loop bridge)
python3 scripts/assemble_short.py --storyboard episodes/ep01-prehistoric-ocean/storyboard.json --mode standalone --crf 21

# 3. Render the loop-free chapter for the compilation
python3 scripts/assemble_short.py --storyboard episodes/ep01-prehistoric-ocean/storyboard.json --mode chapter --crf 21

# 4. QA stills + automatic checks
python3 scripts/make_qa_stills.py --episode episodes/ep01-prehistoric-ocean
```

New episode voice:
```bash
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu && pip install chatterbox-tts
python3 scripts/generate_fn_voice.py episodes/<ep-slug>/voice_lines.json --out episodes/<ep-slug>/voice
python3 scripts/prep_audio.py --episode episodes/<ep-slug>
python3 scripts/make_thumb.py --episode episodes/<ep-slug> --part 3 --line1 "TRAPPED IN THE" --line2 "ICE AGE"
```

`assemble_short.py` options: `--mode standalone|chapter`, `--crf N` (overrides storyboard `"crf"`; default 18 master quality, 20 or 21 for review files under 35 to 40 MB).

## GitHub Actions
- **Episode lint** (`ep-lint.yml`): runs on every push/PR. `py_compile` of scripts, storyboard schema and required fields, `SOURCING.md` present, 40 MB file cap, workflow YAML parse.
- **Episode preview render** (`ep-render-preview.yml`): manual `workflow_dispatch` with `episode_dir`, `mode` (`standalone`|`chapter`), `crf`. Run it on your `preview/<ep-slug>` branch. It extracts the FN loops, renders, builds QA stills, checks decode/loudness/size, and uploads the review MP4 + QA stills as an artifact.

## Rules in one line
Work on `preview/<ep-slug>`, stills first, post SHA + stills + artifact on Issue #1, and never touch `main` until Ben approves.
