# Changelog

## 1.2.1
- Brand cards and the brand editor now show the real cover slide, drawn by the carousel engine itself, and the editor preview updates as you change colours, pattern or look.
- Long brand names shrink to fit the slide, and brand subtitles line up under the name.
- Numbered slides measure their text first so it never runs into the logo or footer. Text on photos is easier to read.
- Library rows show the brand and how many storylines were produced, with clean truncation.
- Mobile: the menu stays visible, brand cards show two per row, and the make options stack.
- Cleaner Create form and brand editor (logo button, shorter labels, sticky preview).
- README rewritten: quick start, dashboard guide, brands, writing checks, CLI, video, models, research sources, project layout, development and privacy.
- Code: lint clean under ruff (settings in pyproject.toml); exceptions keep their cause; closed-page errors are ignored quietly.

## 1.2.0
- Brands: 12 built-in brands for the collective (VentureFactory.AI light and dark, GETAI Foundation, TrainUs.ai, BeyondZ.ai, EmployAgents.ai, X247.ai, Themelios Technologies, Limner Consulting, Dealership Intelligence, InternalAuditors.ai, FullyAutomate.ai). Each sets the colours, pattern, logo or wordmark, carousel look, voice, audience, hashtags and real posts to learn from. Make your own on the Brands page, or copy one and change it.
- For whom and goal: pick the audience (leaders, managers, employees, an industry, investors, community, clients, or write your own) and the goal (insight, explain, service, case story, announcement, event, hiring, or your own). Storylines, posts and carousels are written for them.
- Writing that reads like a person: LinkedIn posts are two or three paragraphs of connected sentences, learned from real collective posts. The checker now rejects choppy fragments, repeated sentences and stacked "it's not X, it's Y" lines, and the writer rewrites until they pass.
- Carousel looks: Statement (one sentence per slide with a highlighted phrase, like the GETAI carousels), Numbered (big outline numbers, title and tagline, like the collective showcase), and Field guide.
- Carousel Design panel: look, brand, logo position or none, brand name at the top on or off, text size, alignment, text position, shape, progress dashes, page numbers and pattern. Changes redraw instantly, without rewriting the words.
- "Ask for a change" now understands design requests ("no logo at the top", "logo at the bottom", "bigger text", "use the GETAI theme") and applies them, then rewrites the words only if you asked for that too.
- Photos on slides: add a photo to any slide; it fills the slide behind the text.
- The video takes the brand's accent colour, name, website and logo.

## 1.1.0
- Storyline first: one idea gives three storylines (different format, opening scene and trend), each with its beats, why now and a carousel plan. Pick one, change one by comment, or ask for three more. Nothing is made until you pick.
- Go back any time: every storyline you made stays on the board, and you can open it again or make a different one.
- Carousel: 5 to 10 slide swipe post in the field-guide look (dark cover, paper pages, yellow squares, logo), as a LinkedIn PDF and Instagram PNG slides. Edit any slide and redraw it in seconds.
- Sources for an idea: PDF, Word, PowerPoint, text, web links (YouTube title and description) and pasted notes. The writer uses their content.
- Company brain: add guides, catalogues, decks and the website to learn the house style only. Facts from them are never used unless switched on per file. "Learn the house style" writes a style card. A built-in house style from the VentureFactory.AI field guides is always on.
- Instagram-style searches (via Google) join the Google and YouTube searches; all three feed storylines, titles and captions.
- Human-writing checks: stock AI openers, AI-flavoured words, same-length sentences, lists of three.
- LinkedIn post length option (short, standard, story). Logo in the video intro.

## 1.0.0
- Simple mode: type about 3 lines, get a finished video (voice, captions, music) and LinkedIn, Instagram and YouTube posts.
- Motion video renderer (`motion.py`): animated studio look, kinetic titles, word-by-word captions, wipes, designed music and effects. Runs on any computer with ffmpeg.
- Voice choice: natural offline voice (Kokoro, optional download), this computer's voices, speed, hear-it preview.
- Edit by comment: write what to change, get a new version (video and/or posts). Re-render only for new voice or music.
- Titles, captions and hashtag pool (your pasted posts, Mastodon trending tags, evergreen list) per platform.
- Dark theme, setup checklist, bundle download, open-folder, draft saving.
- Local only (Ollama). Nothing downloads without a button press.
