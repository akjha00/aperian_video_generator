# Team Video Studio

A small web app that turns GlobeSmart profile screenshots into narrated 1920x1080 videos:

- **Team** (first tab): a team leader video, such as "Joyce leading the team: persuading, driving innovation and
  creating a sense of urgency", or a team overview, from a team profile. The leader video follows the "Joyce"
  module: the team chart, the advice you asked for (pick up to four of the client's seven topics from the
  pull-down, or let the AI choose three), and for each topic the leader alone, then the teammates who sit furthest
  away, then the dimension descriptions; it ends with "Bridging the gaps", the chart and the descriptions page.
  You can also name the people on the team the analysis should focus on.
- **Individual** (second tab): one person's own profile next to a country profile, for managing someone from
  that country, such as "Working with Antonio: You and the Brazil Profile". It zooms into the dimension
  descriptions for the advice you pick (up to five of the seven topics, or five the AI chooses) and ends with
  "Bridging the gaps".

Every video plays as a **module**: it pauses with a Continue button at the end of each main section, and the
play bar shows the sections. You can always download the full video as one MP4, or the module as a zip (a web
page, the video and a poster image) to put on a website or learning platform.

The seven advice topics in the pull-downs are the client's: building trust, obtaining input, giving feedback,
persuading, managing meetings, innovating and delegating tasks.

Upload a screenshot, choose a team leader video or a team overview, and click **Make the video**. The app reads the
chart with the AI chosen in Settings, Claude or Gemini (for a leader video, the leader is the person highlighted on the chart), writes the script,
voices it with ElevenLabs and renders the video in the background. If the screenshot can't be read, it says why.

After a video is made you can still change the values or the script and make a new version ("Change
something" under the video), but you don't have to. Every version is kept to watch or download later.

## Put it online

To host the studio on the internet with a password, follow [DEPLOY-ON-RENDER.md](DEPLOY-ON-RENDER.md). The
repository has a `Dockerfile` (with ffmpeg and the chart fonts) and a Render Blueprint, `render.yaml`. On a server,
keys come from the host's environment settings instead of `.env`, `STUDIO_PASSWORD` turns on the sign-in page, and
videos and the database are kept in `STUDIO_DATA_DIR` (the Render disk).

## Run it on your computer

You need Python 3.10 or newer (3.12 recommended) and ffmpeg. The Python that comes with macOS (3.9) is too old.

On a Mac, install them with Homebrew (https://brew.sh):

```
brew install python@3.12 ffmpeg
brew install fontconfig        # optional: lets the charts use the same fonts as the sample videos
```

Then unzip the app, and in Terminal go into its folder (the one that contains `run.py`), for example:

```
cd ~/Documents/team-video-studio
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```

Open http://localhost:5050. To stop the app, press Ctrl+C in Terminal. Next time, you only need:

```
cd ~/Documents/team-video-studio
source .venv/bin/activate
python run.py
```

If you made the `.venv` earlier with the older Python, delete it first: `rm -rf .venv`.

On Windows: install Python 3.12 from python.org and ffmpeg with `winget install ffmpeg`, then use
`py -3.12 -m venv .venv` and `.venv\Scripts\activate`.

### Updating to a new version

Each new zip contains one folder, `team-video-studio/`. To update, don't double-click the zip (Finder would make
a second folder called "team-video-studio 2"). In Terminal, unzip it over your existing copy instead:

```
cd ~/Documents
unzip -o ~/Downloads/team-video-studio.zip
```

This replaces the app's files and leaves your `.env` (keys), `data/` (your videos) and `.venv` untouched.
Then start the app as usual. If `requirements.txt` changed, run `pip install -r requirements.txt` again first.

### Keys

Put these in `.env` (never in the code or in chat):

| Setting | What it's for | Where to get it |
|---|---|---|
| `ANTHROPIC_API_KEY` | reading screenshots and writing scripts, when Claude is chosen in Settings | console.anthropic.com, API keys |
| `GEMINI_API_KEY` | the same, when Gemini is chosen in Settings | aistudio.google.com, Get API key |
| `ELEVENLABS_API_KEY` | the narration voice | elevenlabs.io, Profile, API keys |
| `ELEVENLABS_VOICE_ID` | which voice (optional; leave empty for the product voice `umanVmw5KXdXCflmFv3k`) | the voice's id in ElevenLabs VoiceLab |

You need the key for the AI chosen in Settings, and the ElevenLabs key: there is no demo mode. Until both are in
`.env`, every page shows which one is missing and the "Make the video" buttons are off.

### Settings: Claude or Gemini

The Settings tab switches the AI that reads screenshots and writes scripts between Claude (`claude-opus-5-5`)
and Gemini (`gemini-4-carbon` by default). The choice is kept in `data/settings.json` (no keys in it) and applies to videos
made from then on. To use other models, set `CLAUDE_MODEL` or `GEMINI_MODEL` in `.env`. The first time you
update to this version, run `pip install -r requirements.txt` (it adds Google's `google-genai` package).

### Settings: narration voice

The narration uses ElevenLabs' `eleven_v4` model and, by default, the settings saved with the voice in the ElevenLabs
account the API key belongs to. In Settings you can switch to the older `eleven_multilingual_v2`, or choose "Set them
here" and copy the sliders from the ElevenLabs website: stability and similarity, plus style, speed and speaker boost
for the older model (v4 doesn't have those). An `.env` that still names `eleven_multilingual_v2` (from the earlier
`.env.example`) also gets v4; choose v2 in Settings to go back.

### Adding your keys

1. Get an Anthropic API key (console.anthropic.com, Settings, API keys) or a Gemini API key
   (aistudio.google.com, Get API key), and an ElevenLabs API key (elevenlabs.io, your profile, API keys).
2. Open `.env` in the app's folder (`open -e .env` on a Mac).
3. Paste each key after its `=` sign, with no spaces or quotes, and save.
4. Stop the app (Ctrl+C) and start it again (`python run.py`). The red "can't make videos yet" banner goes away.

### End screen

Every video ends on "Descriptions of the GlobeSmart Dimensions" for 15 seconds, as in the skill. The image
ships with the app.

### Background documents

The client's GlobeSmart docs live in `studio/knowledge/`: the dimension descriptions, the "Understanding your
GlobeSmart Profile" text, the FAQ for teams, and the two advice spreadsheets (188 tips, each tied to an end or the
middle of a dimension, in `profile_advice.json`). When the AI writes a script it gets the descriptions, the FAQ
points and the tips that fit where the team actually sits, and paraphrases them under the wording rules. If the spreadsheets change, rebuild the tips
with `pip install openpyxl` and `python tools/import_docs.py "GlobeSmart Profile Advice.xlsx" "Profile Advice
Comparisons.xlsx"`.

## Tests

The tests never call Anthropic, Google or ElevenLabs, even if your keys are in `.env`: all are replaced by stand-ins
(`tests/fake_claude.py` answers like Claude or Gemini would be asked to, and the voice is silent clips), and any attempt to
reach the internet fails the test. They cover reading the screenshot (and every "can't read this" message), script writing and the wording
rules, narration timing, uploading your own recording, drawing the chart (including on a Mac without
fontconfig), and the whole upload-to-video flow in the web app.

```
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest                      # everything, about 2 minutes (renders a few short videos)
pytest -m "not slow"        # skips the video renders, about 10 seconds
```

## How it's built

- `studio/app.py`: the Flask web app (pages and forms).
- `studio/worker.py`: a background worker that runs reading, script writing and rendering, one job at a time.
- `studio/pipeline/ai.py`: one structured request to Claude or Gemini, whichever Settings chose.
- `studio/pipeline/extract.py`: the AI reads the chart into structured JSON.
- `studio/pipeline/script.py`: the AI writes the script and frame plan; the wording rules live here.
- `studio/knowledge/`: the GlobeSmart background docs, as data the script writer uses.
- `studio/pipeline/voice.py`: ElevenLabs narration, one request per section, cut in the pauses so switch times are exact.
- `studio/pipeline/country.py` and `studio/engine/country_frames.py`: the individual (country comparison) script and its
  pictures (the two profiles, the task list, the zoomed descriptions, "Bridging the gaps").
- `studio/pipeline/module.py` and `studio/templates/module.html`: the module player and its zip.
- `studio/pipeline/render.py` and `studio/engine/`: the skill's `team_frames.py`, `build_video.py` and
  `align_audio.py`, unchanged.
- `tests/`: the test suite (see above).
- Data (projects, screenshots, videos and a SQLite database) is stored in `data/`, or wherever
  `STUDIO_DATA_DIR` points.

## Not done yet

- Sign-in and user accounts (left out on purpose for now).
- Hosting online. The app is ready to move to a host; it would need a proper job queue and file storage
  there.
- "4 Inclusive Actions for Your Team" is still missing, so it is not used.
- The standard opening with the Sample Team Profile chart is not offered yet.
