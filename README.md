# VentureFactory.AI Content Engine

Turn a two-line idea into a researched LinkedIn post, an Instagram caption, a carousel and a short video, written in the
voice of the brand you choose. Everything runs on your own computer with [Ollama](https://ollama.com). There are no paid
APIs and no cloud models.

```
idea ─▶ research (trends, your files, links) ─▶ 3 storylines ─▶ you pick one ─▶ post · carousel · video ─▶ checks + repair ─▶ files
```

**What it does**

- **Three storylines first.** Nothing is made until you pick one, and you can go back and pick another at any time.
- **12 brand themes** for the VentureFactory.AI collective, plus your own. Each theme sets the voice, audience, real sample posts, colours, pattern, logo and carousel look.
- **Writing that reads like a person.** Posts are built from real company posts. Code rejects choppy fragments, repeated lines and slogan patterns, and the model rewrites until the post passes.
- **Carousels** in three looks (Statement, Numbered, Field guide), as a LinkedIn PDF and Instagram slides, with a live design panel and photos per slide.
- **Video** as designed motion graphics (voice, captions and music), plus prompts for a video model if you have one.
- **Company brain.** Your guides and decks teach the house style. Their facts are never used unless you say so.

## Contents

1. [Quick start](#quick-start)
2. [Using the dashboard](#using-the-dashboard)
3. [Brands and carousel looks](#brands-and-carousel-looks)
4. [How the writing stays human](#how-the-writing-stays-human)
5. [Command line](#command-line)
6. [Video](#video)
7. [Models and hardware](#models-and-hardware)
8. [Where research comes from](#where-research-comes-from)
9. [Project layout](#project-layout)
10. [Development](#development)
11. [Privacy](#privacy)
12. [Known limits](#known-limits)
13. [Uninstall and publishing](#uninstall-and-publishing)

## Quick start

**Install (one paste).** The installer adds Python, Ollama, ffmpeg, Pillow and numpy if they are missing, then opens the dashboard.
On Windows, run it a second time if it had to install Python or Ollama.

```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/JAYNILiiits/venturefactoryai-content-engine/main/install.ps1 | iex
```
```bash
# Mac (Terminal)
curl -fsSL https://raw.githubusercontent.com/JAYNILiiits/venturefactoryai-content-engine/main/install.sh | bash
```

The one-paste commands need the repository to be public. For a private copy, clone it and run `python content_engine.py --setup`.

**Every day after that.** Double-click `dashboard.bat` (Windows) or `dashboard.sh` (Mac), or run `python dashboard.py`.
The page opens at http://127.0.0.1:8765. The pill at the top right shows what is ready; press it to fix anything missing.
Nothing is downloaded without asking first and showing the size.

**No model yet?** Press **Try the demo** on the Create page to walk through the whole flow with a built-in example.

## Using the dashboard

| Page | What you do there |
|---|---|
| **Create** | Write the idea in two or three lines. Choose the **Brand**, **For whom** (leaders, managers, employees, an industry, investors, community, clients, or your own words) and the **Goal** (insight, explain, service, case story, announcement, event, hiring, or your own). Add files, links or notes as sources. Tick Video, Posts and/or Carousel, then press **Find 3 storylines**. |
| **Storylines** | Three different ways to tell the idea, each grounded in today's searches and your sources. **Pick** one, **Change it** with a comment, or **Show 3 more**. |
| **Result** | Play the video, page through the carousel, copy each post. Edit any word directly, or use **Ask for a change** in plain words. Every change is saved as a new version. **All storylines** takes you back without losing what you made. |
| **Library** | Every idea you have worked on, with its brand and how many storylines you produced. Open one to pick a different storyline. |
| **Brands** | Preview every brand's cover slide, set the brand for new pieces, copy and edit a brand, or make a new one. |
| **Company brain** | Add field guides, catalogues, decks or the website, then press **Learn the house style**. |

**Carousel design panel** (Result → Carousel). Change the look, brand, logo position (or no logo), the brand name at the top,
text size, alignment, text position, shape (4:5 or 1:1), progress dashes, page numbers and pattern. The slides redraw at once
and the words stay as they are. **Add photo** puts a picture on any slide. Wrap words in `*stars*` to highlight them.

**Ask for a change** understands both kinds of request in one sentence. For example, *"No brand name at the top, logo at the
bottom, and make slide 3 calmer"* moves the logo and removes the label straight away, then rewrites only slide 3.

## Brands and carousel looks

| Id | Brand | Default look |
|---|---|---|
| `venturefactory` | VentureFactory.AI | Statement |
| `venturefactory-dark` | VentureFactory.AI (dark) | Field guide |
| `getai` | GETAI Foundation | Statement |
| `trainus` | TrainUs.AI | Statement |
| `beyondz` | Beyond Z Technologies | Numbered |
| `employagents` | EmployAgents.AI | Numbered |
| `x247` | X247.AI | Numbered |
| `themelios` | Themelios Technologies | Numbered |
| `limner` | Limner Consulting | Numbered |
| `dealershipintelligence` | DealershipIntelligence.AI | Numbered |
| `internalauditors` | InternalAuditors.AI | Numbered |
| `fullyautomate` | FullyAutomate.AI | Numbered |

| Look | Flag | What a slide holds |
|---|---|---|
| Statement | `statement` | One sentence per slide with a highlighted phrase |
| Numbered | `showcase` | A large outline number, a title and a short tagline |
| Field guide | `guide` | A small label, a headline, a short paragraph and up to four points |

Built-in brands live in `brand/themes/*.json`. Brands you make in the dashboard are saved to `state/themes/` and stay on your
computer. A brand file holds the writing side (`about`, `audience`, `voice`, `phrases`, `hashtags`, `samples`) and the
visual side (`colors`, `motif`, `logo` or `wordmark`, `carousel_style`, `dark`). To add a built-in brand, copy an existing
file, change it, and run the tests.

## How the writing stays human

- **Real examples.** Each brand carries posts it actually published. Two of them are shown to the model as the voice to match.
- **Clear rules.** Two or three paragraphs of connected sentences. Open with an observation or a familiar moment, link it to the brand only if that is natural, and close calmly. No bullets, slogans, emojis, dashes or exclamation marks.
- **Code checks every draft.** `cengine/lint.py` flags strings of short fragments, repeated sentences, more than one "it's not X, it's Y" reframe, banned phrases, wrong length and numbers that appear in no source. Errors go back to the model for up to two repair passes. Anything still wrong is listed in the result and in `package.md`.
- **Style without facts.** Company brain documents teach tone and structure only. Client names, figures and claims from them are never used unless you switch a document to *Facts*.

## Command line

```bash
# Storylines, then produce one
python content_engine.py "your idea" --stage storylines --theme getai --audience leaders --purpose insight
python content_engine.py "your idea" --stage storylines --audience-text "plant heads in cement" --purpose-text "invite them to a one-hour session"
python content_engine.py --board out/<name>-board --pick 2 --outputs video,posts,carousel
python content_engine.py --board out/<name>-board --more
python content_engine.py --board out/<name>-board --tweak 1 --comment "start with a logistics team"

# Change a finished piece
python content_engine.py --edit out/<run> --comment "make the hook punchier" --scope both
python carousel.py out/<run> --theme trainus --size 1:1

# Setup and options
python content_engine.py --setup            # opens the dashboard (add --cli for a terminal menu)
python content_engine.py "..." --profile accurate
python content_engine.py "..." --eco        # leave the computer free for other work
python content_engine.py "..." --offline    # no network sources, your inputs only
python profiles.py                          # which models fit this computer
```

Other options: `--carousel-style statement|showcase|guide`, `--attach <id>` (a source added earlier), `--top`, `--platforms`.
Each run writes to `out/<time>-<idea>/`: `package.md` (start here), `package.json`, `carousel.pdf`, `carousel/slide-*.png`,
`video_jobs.jsonl`, `research.json`.

## Video

**Motion graphics (default).** `motion.py` draws the video in the chosen brand's colours, name, website and logo, with voice,
captions and a soft music bed, in 9:16 and 16:9. It needs Pillow, numpy and ffmpeg, and no GPU. This is designed animation,
not AI-generated footage.

**AI footage (optional).** `python render.py out/<run>` turns `video_jobs.jsonl` into clips with a video model you already
have, one shot and one model at a time. Presets in `render.json` match the computer's memory (`mac16`, `mac32`, `mac64`,
`gpu8`, `gpu12`, `gpu24`; `--draft` is lighter still). On a 16 GB Apple Silicon Mac with LTX and Kokoro installed:

1. `python render.py --probe` lists the tool folders it finds.
2. In `render.json`, replace `REPLACE_WITH_LTX_SCRIPT.py` and `REPLACE_WITH_KOKORO_SCRIPT.py` with your scripts. Placeholders: `{prompt} {negative} {w} {h} {frames} {fps} {out} {text} {voice}`.
3. `python render.py out/<run> --draft --dry-run` to read the commands, then run it again without `--dry-run`.

A GTX 1650 (4 GB) cannot hold a local video model. On that machine, hand `video_jobs.jsonl` to your video service.

## Models and hardware

The profile is chosen from GPU memory (NVIDIA) or unified memory (Apple Silicon, about 60 percent counted as usable).
Every profile is an Apache-2.0 model. If a model runs out of memory, the engine moves to the next lighter profile on its own.

| Profile | Model | Download | Suits |
|---|---|---|---|
| cpu | qwen2.5:1.5b | about 1 GB | no GPU, Intel Mac |
| lite | qwen3:1.7b | 1.4 GB | 2 to 3 GB GPU |
| balanced | qwen3:4b | 2.5 GB | 4 GB GPU (GTX 1650), 8 GB Mac |
| accurate | qwen3:8b | 5.2 GB | 8 GB GPU, 16 GB Mac |
| pro | qwen3:14b | 9.3 GB | 12 GB GPU or more, 32 GB Mac |
| max | qwen3:32b | 20 GB | 24 GB GPU or more, 64 GB Mac (never chosen automatically) |

Smaller models follow the format but write plainer copy. Use **accurate** or above for posts that will be published.
`--model <tag>` uses any Ollama model you name, without a licence check (see `LICENSES.md`).

**Light on the computer:** one model is loaded at a time and unloaded when a run ends (`--keep-loaded` keeps it). It is also
dropped after 5 idle minutes. `--eco` uses a lighter profile, a smaller context, half the CPU threads and low priority.
Downloads are refused if the disk cannot hold the model with room to spare.

## Where research comes from

| Source | Key needed | Notes |
|---|---|---|
| Google Trends RSS | none | daily trending searches by country (unofficial feed) |
| Google, YouTube and Instagram-style search suggestions | none | what people are typing around the idea |
| Hacker News (Algolia) | none | tech and business discussion |
| Mastodon trending links and tags | none | `mastodon_instance` in `config.json` |
| Wikipedia top pages | none | cultural moments |
| YouTube Data API | free key, `YOUTUBE_API_KEY` | 10,000 units a day; search is off by default and a local guard stops at 9,000 |
| Instagram hashtag API | `IG_ACCESS_TOKEN`, `IG_USER_ID` | 30 hashtags per 7 days, needs Meta app review; optional |
| Your files, links and notes | none | PDF, Word, PowerPoint, text, web pages; LinkedIn and Instagram links ask you to paste the text |

Every source is optional. Each request has two retries with backoff and a one-hour disk cache (a stale copy is used if the
network fails). Keys are stripped from error messages, and one failing source never stops a run. `package.md` ends with the
health of each source.

## Project layout

```
content_engine.py     Pipeline and CLI: storylines, produce, edit, versions
dashboard.py          Local web server (127.0.0.1 only, per-session token) and job runner
ui.html               The dashboard page (advanced.html: model and tool settings)
carousel.py           Carousel renderer: three looks, brand themes, photos, PDF export
motion.py             Motion-graphics video renderer
render.py             Optional AI-footage renderer driven by render.json
profiles.py           Model profiles and hardware detection
cengine/
  ideate.py           Research context and the three storylines
  compose.py          Writing: posts, scripts, carousels, audience and goal, design-request parsing
  lint.py             Deterministic checks (the model never grades its own work)
  themes.py           Brand themes: load, inherit, validate, save, logos
  sources.py          File and link readers, knowledge stores, BM25 retrieval, house style
  research.py         Trend sources with retry, cache and quotas
  llm.py              Ollama client with JSON-schema output
  score.py, tags.py   Angle scoring and the hashtag pool
  brand.py, demo.py, textutil.py, tools.py
brand/                Brand voice, real posts, logos and the 12 built-in themes
tests/                End-to-end tests with a mock Ollama server
```

## Development

```bash
python -m pytest -q tests/          # or: python -m unittest tests.test_pipeline
ruff check .                        # lint settings are in pyproject.toml
```

The tests start a mock Ollama server, so they need no model and no network. They cover the storyline board (pick, go back,
pick again), every brand, each carousel look with photos, design-only edits, the writing checks and the dashboard flows.
The core engine uses only the Python standard library (3.9 or later). Carousels and video need Pillow, numpy and ffmpeg.

## Privacy

- The dashboard listens on 127.0.0.1 only and every action needs a per-session token.
- `state/` (company brain, your brands, caches) and `out/` (everything you make) are in `.gitignore` and never leave your computer.
- Company brain files are used for style only unless you mark one as *Facts*.

## Known limits

- Writing quality and speed have not been measured across profiles on real runs. Small models write plainer copy.
- Google Trends, Mastodon, Wikipedia and the Instagram flow follow their documentation and are tested against recorded replies only.
- Mac memory thresholds and the installers have not been tested on every machine.
- Whether a given video service accepts `chain` and `reference_images` in `video_jobs.jsonl` depends on that service.
- AI-footage style is not verified. Render three draft clips and compare them with `brand/ref_*.png` before relying on it.

## Uninstall and publishing

Uninstall removes the folder and only the models this tool downloaded. Add the flag to remove Ollama and all its models too.

```powershell
irm https://raw.githubusercontent.com/JAYNILiiits/venturefactoryai-content-engine/main/uninstall.ps1 | iex   # Windows
```
```bash
curl -fsSL https://raw.githubusercontent.com/JAYNILiiits/venturefactoryai-content-engine/main/uninstall.sh | bash   # Mac
```

Inside the folder: `.\uninstall.ps1 -Yes -WithOllama` or `bash uninstall.sh --yes --with-ollama`.

Owner only: `publish.bat` creates the GitHub repository as private (`publish.bat public` makes it public), and
`push.bat "message"` pushes later changes. `brand/` holds company posts and images, so check it before making the repository public.
