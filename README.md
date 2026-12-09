# VentureFactory.AI Content Engine

Raw idea in. Researched angle, script, shot-by-shot video prompts and platform copy out. Runs locally with Ollama:
no paid API, no cloud model. The video agent only receives `video_jobs.jsonl`.

```
idea -> research -> 6 angles -> scoring (code) -> script -> video prompts -> copy -> lint + repair -> files
```

## Install (one paste)

Windows (PowerShell). Run it twice if it installs Python or Ollama the first time:
```
irm https://raw.githubusercontent.com/JAYNILiiits/venturefactoryai-content-engine/main/install.ps1 | iex
```
Mac (Terminal):
```
curl -fsSL https://raw.githubusercontent.com/JAYNILiiits/venturefactoryai-content-engine/main/install.sh | bash
```
The one-paste commands need the repo to be public. A private repo works too: clone it and run `python content_engine.py --setup`.

## Quick start (Windows, then Mac)
1. Install: paste the one-line command from the top of this file (PowerShell on Windows, Terminal on Mac). It installs Python, Ollama, ffmpeg, Pillow and numpy if missing, then opens the dashboard.
2. Later runs: double-click `dashboard.bat` (Windows) or `dashboard.sh` (Mac). The page opens at http://127.0.0.1:8765.
3. Check the strip at the top of the page. Green ticks mean ready. A dot means that part is missing; pressing **Make my video** offers to fix it.
4. Type your idea in about 3 lines. Optional: open "Add trending posts" and paste a few top LinkedIn or Instagram posts from your niche.
5. Choose what you want (Video + posts, Video only, or Script + posts only) and press **Make my video**. The first time it asks before downloading a model and shows the size.
6. Watch the live steps. When it finishes, play the video, copy each post (title, caption, hashtags have their own Copy buttons), or press **Download everything (zip)**.
7. Not right yet? Write what to change in "Change something" (for example: make the hook punchier) and press **Apply my comment**. Each change is saved as a new version. Changed only the voice or music? Press **Re-render only**.
8. Voice: open "Voice and music" to pick a voice, speed, turn voice or music off, and press **Hear it**. **Get natural voice** installs a better offline voice (about 90 MB, one time).
9. No model yet? **Try it without a model (demo)** shows the whole flow with a built-in example.

## Make a video from 3 lines
Open the dashboard, type your idea in the top box, press **Make my video**. It researches, picks the best angle, writes the storyboard and posts, then renders a finished video (voice, captions, music) in 9:16 and 16:9, plays it in the page and offers a download. If the model is not on the computer it asks first and shows the size; nothing downloads on its own.
The video is designed motion graphics in the VentureFactory.AI look, made locally by `motion.py` (needs Pillow, numpy and ffmpeg, no GPU). It is not AI-generated footage; for that use `render.py` with a video model. Voice quality depends on the voice you pick and has not been measured here.
Hashtags come from your pasted posts, tags trending on Mastodon, and a short evergreen list; only ones related to your idea are used. LinkedIn and Instagram have no open trending feed, so pasting is the honest route.
Edit from the command line: `python content_engine.py --edit out/<run> --comment "make the hook punchier" --scope both`.

## How it works now (1.2)

1. **Idea.** Write 2 or 3 lines. Pick the **brand**, **for whom** and the **goal**. Add files, links or notes if you have them. Tick what to make: Video, Posts, Carousel.
2. **Storyline.** Press *Find 3 storylines*. It reads Google, YouTube and Instagram-style searches, Google Trends and your sources, then offers three different ways to tell it. Pick one, or press *Change it* to rewrite one, or *Show 3 more*.
3. **Content.** The video, the carousel (LinkedIn PDF and Instagram slides) and the posts are made for that storyline. Edit any word, or ask for a change in plain words. *All storylines* takes you back to pick another one; what you made stays.

**Brands** (top menu): 12 built-in brands for the collective, each with its own colours, pattern, logo, carousel look, voice and real posts. Press *Copy and edit* to change one, or *New brand* to make your own (colours, logo, pattern, look, voice notes and two or three real posts to learn from). Your brands live in `state/themes/` and never go to GitHub.

**Carousel Design panel** (Result, Carousel tab): change the look, brand, logo position, top label, text size, alignment and shape. Slides redraw at once. Add a photo to any slide. Wrap words in `*stars*` to highlight them. "Ask for a change" also takes design requests such as "no brand name at the top, logo at the bottom".

**Company brain** (top menu): add your guides, catalogues and the website. They teach the writing style only; their facts, client names and numbers are never used unless you switch a file to *Facts*. Press *Learn the house style* after adding files.

Command line equivalents:
```
python content_engine.py "your idea" --stage storylines --attach <id> --theme getai --audience leaders --purpose insight
python content_engine.py "your idea" --stage storylines --audience-text "plant heads in cement" --purpose-text "invite them to the AI60 session"
python content_engine.py --board out/<name>-board --pick 2 --outputs video,posts,carousel
python content_engine.py --board out/<name>-board --more
python content_engine.py --board out/<name>-board --tweak 1 --comment "start with a logistics team"
python carousel.py out/<name>-s2 --theme trainus
```
Brand ids: venturefactory, venturefactory-dark, getai, trainus, beyondz, employagents, x247, themelios, limner, dealershipintelligence, internalauditors, fullyautomate. Carousel looks: `--carousel-style statement|showcase|guide`.

## Dashboard (easiest)

`dashboard.bat` (Windows) or `bash dashboard.sh` (Mac) opens a local page in your browser: this computer's memory and disk,
the six model profiles with size, licence and a fit label, Download / Use this / Remove buttons with a progress bar, an idea box,
and the finished posts with Copy buttons. **Nothing is downloaded until you press Download.** It listens on 127.0.0.1 only and
needs a per-session token for every action.

## Storyboard first, then video

In the dashboard, **Generate storyboard** (or **Open the demo storyboard**, which needs no model) shows every scene with its action,
setting, camera, light, narrator line, on-screen text and sound, plus the music and narrator style. Edit any field, change a scene
to 4, 6 or 8 seconds, press **Play preview** to see the timing and hear the narration (browser voice, for pacing only), then
**Save changes**: the brand and length checks run again and `video_jobs.jsonl` is rebuilt from your edits. The preview does not
show the real picture. To judge the look, render 3 draft clips with `render.py --draft` and compare them with `brand/ref_*.png`.

## Run (terminal)

```
python content_engine.py --setup                  # opens the dashboard. Add --cli to choose in the terminal instead
python content_engine.py "Show how AI can take repetitive work off a team's plate"
python content_engine.py "..." --profile accurate # force a profile
python content_engine.py "..." --top 2 --platforms linkedin,reel,short
python content_engine.py "..." --eco            # leave the PC free for other work
python content_engine.py "..." --offline          # no network trend sources, manual inputs only
python profiles.py                                # table of profiles for this computer
python -m unittest tests.test_pipeline
```
`run.bat` / `run.sh` do the same from the folder. Python 3.9+, standard library only. Output goes to
`out/<time>-<idea>-<n>/`: `package.md` (read this), `package.json`, `video_jobs.jsonl` (hand to the video agent),
`research.json`, `angles.json`.

## Make the video (render.py)

`python render.py out/<run-folder>` turns `video_jobs.jsonl` into an mp4 with the tools already on the computer. `--render` on
`content_engine.py` does both in one go. It runs one shot at a time, loads one model at a time, skips clips that already
exist, and holds the last frame of a shot if the machine can only afford a shorter clip. Voiceover comes from Kokoro, joined
with ffmpeg. On-screen text, music and captions are added in the edit (HyperFrames or Remotion).

Presets in `render.json` are picked from this computer's memory: `mac16`, `mac32`, `mac64` for Apple Silicon (unified memory),
`gpu8`, `gpu12`, `gpu24` for NVIDIA cards (and CPU-only); `--draft` is cheaper still. Force one with `--preset`.

| Computer | Text model | Video |
|---|---|---|
| Mac, 16 GB, tools installed | qwen3:8b, or qwen3:1.7b with `--eco` | `render.py` with your LTX and Kokoro commands |
| Windows, 4 GB GPU (GTX 1650) | qwen3:4b | no local video model fits: hand `video_jobs.jsonl` to your video agent |
| Any computer, no video tool set | any profile | `render.py` says so and keeps the prompt files |

Windows with a bigger card can render locally too: add that machine's video command under `tools.win32` in `render.json`.
Steps for a 16 GB Apple Silicon Mac that already has LTX-2.3 (MLX), Kokoro and ffmpeg:
1. `python render.py --probe` lists the tool folders it finds.
2. Open `render.json` and replace `REPLACE_WITH_LTX_SCRIPT.py` and `REPLACE_WITH_KOKORO_SCRIPT.py` with your real scripts and flags
   (run each with `--help` first). Placeholders: `{prompt} {negative} {w} {h} {frames} {fps} {out} {text} {voice}`.
3. `python render.py out/<run-folder> --draft --dry-run` to read the commands, then without `--dry-run`.
Only the ffmpeg steps are tested (with stand-in tools). The LTX and Kokoro commands, the resolution the machine can hold,
and the render time per shot are not tested.

## Light on the computer

- `--eco`: one profile lighter, smaller context, half the CPU threads, this process at low priority. Use it when you need the PC for other work.
- The model is unloaded from memory when a run ends (`--keep-loaded` to skip). It is also dropped after 5 idle minutes.
- Downloads are refused if the disk has less than the model size plus margin free.
- Only one model is loaded at a time. Nothing runs in the background between runs.

## Model profiles

Picked by GPU memory (NVIDIA) or unified memory (Apple Silicon, about 60 percent counted as usable). Every profile is an
Apache-2.0 model. If a model runs out of memory the engine drops to the next lighter profile by itself.

| id | model | download | for |
|---|---|---|---|
| cpu | qwen2.5:1.5b | about 1 GB | no GPU, Intel Mac |
| lite | qwen3:1.7b | 1.4 GB | 2 to 3 GB GPU |
| balanced | qwen3:4b | 2.5 GB | 4 GB GPU (GTX 1650), 8 GB Mac |
| accurate | qwen3:8b | 5.2 GB | 8 GB GPU, 16 GB Mac |
| pro | qwen3:14b | 9.3 GB | 12 GB+ GPU, 32 GB Mac |
| max | qwen3:32b | 20 GB | 24 GB+ GPU, 64 GB Mac. Never automatic |

Sizes are from the Ollama library pages. Memory thresholds are planning estimates. `--model <tag>` uses any model you name
without a licence check. See `LICENSES.md`.

## Uninstall (frees the storage)

Removes the folder and only the models this tool downloaded. Add the flag to also remove Ollama and all its models.
```
irm https://raw.githubusercontent.com/JAYNILiiits/venturefactoryai-content-engine/main/uninstall.ps1 | iex
curl -fsSL https://raw.githubusercontent.com/JAYNILiiits/venturefactoryai-content-engine/main/uninstall.sh | bash
```
Inside the folder: `.\uninstall.ps1 -Yes -WithOllama` or `bash uninstall.sh --yes --with-ollama`.

## Publish to GitHub (owner)

`publish.bat` creates `JAYNILiiits/venturefactoryai-content-engine` as private. `publish.bat public` makes it public.
`push.bat "message"` pushes later changes. `brand/` holds company posts and images, so check before going public.

## Where the trends come from

| Source | Key | Limit | Notes |
|---|---|---|---|
| Hacker News (Algolia) | none | none we hit | tech and business discussion |
| Mastodon trending links | none | none we hit | `mastodon_instance` in config |
| Wikipedia top pages | none | none we hit | cultural moments (a Thanksgiving-style hook) |
| Google Trends RSS | none | none we hit | daily trending searches by country; unofficial feed |
| YouTube Data API | free key, `YOUTUBE_API_KEY` | 10,000 units/day; most-popular call costs 1, search costs 100 | search is off by default; local guard stops at 9,000 |
| Instagram hashtag API | `IG_ACCESS_TOKEN`, `IG_USER_ID` | 30 unique hashtags per 7 days; needs Meta app review | counted locally; optional |
| Reddit | none | often blocks unauthenticated requests | off by default, add `"reddit"` to sources |
| Pasted text | none | none | `inputs/*.txt`: LinkedIn, Instagram, anything. LinkedIn has no usable public API, so paste what you see |

Nothing here is both free and unlimited. What the pipeline does for reliability: 2 retries with backoff, a one-hour disk cache
(stale cache is used if the network fails), keys stripped from error messages, and one failed source never stops a run.
`package.md` ends with the health of every source.

## What it does to the prompt

- Voice and style come from the 12 posts and 3 images in `brand/`. Edit `brand/venturefactory.json` to change rules.
- Scoring is code, not the model: trend heat, brand lint, novelty against past posts, hook shape.
- Each video is 3 to 5 clips of 4, 6 or 8 seconds, one action and one camera move per clip, prompt of 90 to 190 words
  (Veo guides recommend about 100 to 150). Brand look, motif, narrator and music are the same in every clip.
  Clips carry `chain.use_last_frame_of` for continuity. Text is added in editing, never generated.
- Lint blocks banned phrases, dashes, emojis, exclamation marks, "not X but Y", over-long voiceover (2.3 words per second is an
  estimate), wrong hashtag count, and flags numbers that appear nowhere in the idea or research. Errors get up to 2 repair passes;
  anything left is listed in `package.md` and the exit code is 2.

## Not measured or not verified

- Output quality and speed of every profile on real runs. Small models follow schemas but write blander copy; use accurate or above if the GPU allows.
- Mac memory thresholds, the installers and uninstallers on real machines, and the Qwen3 8b/14b/32b licence pages (family assumed Apache-2.0).
- The Google Trends RSS and Mastodon and Wikipedia endpoints and the Instagram flow were written to the docs and tested only against canned replies.
- Whether the video agent accepts `chain` and `reference_images`; map the fields to its API.
- Whether the visual style produces on-brand video. Generate 3 clips and compare with `brand/ref_*.png` before trusting it.
