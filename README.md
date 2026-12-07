# Team Video Studio

A small web app that turns a GlobeSmart team profile screenshot into a narrated 1920x1080 MP4, such as
"Suggestions for a Team Leader - Keiko" or a team overview.

Upload a screenshot, choose a leader video or a team overview, and click **Make the video**. The app reads the
chart with Claude (for a leader video, the leader is the person highlighted on the chart), writes the script,
voices it with ElevenLabs and renders the video in the background. If the screenshot can't be read, it says why.

After a video is made you can still change the values or the script and make a new version ("Change
something" under the video), but you don't have to. Every version is kept to watch or download later.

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
| `ANTHROPIC_API_KEY` | reading screenshots and writing scripts | console.anthropic.com, API keys |
| `ELEVENLABS_API_KEY` | the narration voice | elevenlabs.io, Profile, API keys |
| `ELEVENLABS_VOICE_ID` | which voice (optional; leave empty for the product voice `umanVmw5KXdXCflmFv3k`) | the voice's id in ElevenLabs VoiceLab |

Without a key, that part runs in **demo mode**, so you can try the whole flow first:

- no Anthropic key: only the two sample screenshots (Ted's and Keiko's teams) work, using values measured by
  hand. Scripts come from a simple built-in template.
- no ElevenLabs key: the narration is silent, timed at a normal speaking pace, and captions are burned in.

### Leaving demo mode

1. Get an Anthropic API key (console.anthropic.com, Settings, API keys) and an ElevenLabs API key
   (elevenlabs.io, your profile, API keys).
2. Open `.env` in the app's folder (`open -e .env` on a Mac).
3. Paste each key after its `=` sign, with no spaces or quotes, and save.
4. Stop the app (Ctrl+C) and start it again (`python run.py`). Settings in the app will show both as Connected.

### End screen

Every video ends on "Descriptions of the GlobeSmart Dimensions" for 15 seconds, as in the skill. The image
ships with the app; to use a different one, upload it under Settings.

### Background documents

The client's GlobeSmart docs live in `studio/knowledge/`: the dimension descriptions, the "Understanding your
GlobeSmart Profile" text, the FAQ for teams, and the two advice spreadsheets (188 tips, each tied to an end or the
middle of a dimension, in `profile_advice.json`). When Claude writes a script it gets the descriptions, the FAQ
points and the tips that fit where the team actually sits, and paraphrases them under the wording rules. The
demo-mode template uses wording paraphrased from the same docs. If the spreadsheets change, rebuild the tips
with `pip install openpyxl` and `python tools/import_docs.py "GlobeSmart Profile Advice.xlsx" "Profile Advice
Comparisons.xlsx"`.

## Tests

The tests never call Anthropic or ElevenLabs, even if your keys are in `.env`: both services are forced into
demo mode, the code that talks to them is tested against fakes, and any attempt to reach the internet fails the
test. They cover reading the screenshot (and every "can't read this" message), script writing and the wording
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
- `studio/pipeline/extract.py`: Claude vision reads the chart into structured JSON.
- `studio/pipeline/script.py`: Claude writes the script and frame plan; the wording rules live here.
- `studio/knowledge/`: the GlobeSmart background docs, as data the script writer uses.
- `studio/pipeline/voice.py`: ElevenLabs narration, one request per paragraph, so switch times are exact.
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
