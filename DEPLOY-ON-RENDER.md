# Put Team Video Studio online with Render

This puts the studio on the internet at an address like `https://team-video-studio-xxxx.onrender.com`, behind
a password, so you and your client can use it from any browser. You only do steps 1 to 6 once. It takes about
20 minutes, most of it waiting for the first build.

**Cost:** Render charges about **$27.50 a month** for this: $25 for the server (the "1c-2g" size, 2 GB of memory,
which video rendering needs) and $2.50 for 10 GB of storage for the videos. The Render account itself is free
(the "Hobby" workspace). The AI and voice services (Anthropic or Google, and ElevenLabs) bill you separately, as
they do now.

**Your keys never go in chat or in the code.** You type them into Render's own page in step 5. Have them ready
in a note on your Mac (you can copy them from your `.env` file in the team-video-studio folder):

- `ANTHROPIC_API_KEY` from https://console.anthropic.com (Settings, API keys), if you use Claude
- `GEMINI_API_KEY` from https://aistudio.google.com (Get API key), if you use Gemini
- `ELEVENLABS_API_KEY` from https://elevenlabs.io (your profile, API keys)
- A password you make up for the studio. Anyone with it can make and download videos, so make it long.

## 1. Make a Render account

1. Go to https://render.com and click **Get Started**.
2. Choose **GitHub** to sign up, and sign in with the GitHub account that owns `aperian_video_generator`
   (akjha00). This also connects Render to GitHub.
3. Answer Render's short questions however you like. If it asks for a workspace plan, choose **Hobby** (free).

## 2. Add a payment card

The studio needs a paid server size because it keeps your videos on a disk. In the Render dashboard, click your
workspace name at the top left, then **Billing**, and add a card.

## 3. Let Render see the repository

1. In the dashboard, click **+ New** (top right), then **Blueprint**.
2. Under "Connect a repository", if `aperian_video_generator` isn't listed, click **Configure GitHub** (or
   **Connect GitHub**). On the GitHub page that opens, choose **Only select repositories**, pick
   `aperian_video_generator`, and click **Install** (or **Save**). You're sent back to Render.
3. Click **Connect** next to `akjha00/aperian_video_generator`.

## 4. Choose the branch and name

1. **Blueprint Name:** `team-video-studio`.
2. **Branch:** `claude/project-thread-2d77g4` (the main branch of this repository).
3. Render reads the `render.yaml` file in the repository and shows one service, **team-video-studio**, a
   web service with a disk.

## 5. Type in the password and keys

Render shows a box for each of these. Paste each value in (no spaces or quotes around it):

| Name | What to put |
|---|---|
| `STUDIO_PASSWORD` | the password you made up |
| `ANTHROPIC_API_KEY` | your Anthropic key (leave empty if you only use Gemini) |
| `ELEVENLABS_API_KEY` | your ElevenLabs key |
| `GEMINI_API_KEY` | your Google Gemini key (leave empty if you only use Claude) |
| `GEMINI_MODEL` | leave empty to use the studio's default Gemini model |

Then click **Deploy Blueprint** (or **Apply**).

## 6. Wait for the first build, then open it

1. Click the **team-video-studio** service. The **Events** or **Logs** tab shows the build. The first build
   takes about 5 to 10 minutes. It's ready when it says **Live** (or "Your service is live").
2. The address is at the top of the service page, ending in `.onrender.com`. Open it, type the password, and
   you'll see the studio as you know it.
3. In **Settings** inside the studio, choose Claude or Gemini, as on your Mac.

Share the address and password with whoever should use it.

## Later

- **Change a key or the password:** in Render, open **team-video-studio**, click **Environment**, click
  **Edit**, change the value, and click **Save, rebuild, and deploy** (or **Save and deploy**). The studio is
  back in a minute or two. Changing the password signs everyone out.
- **Updates:** when new code is merged into `claude/project-thread-2d77g4`, Render rebuilds and restarts the
  studio by itself. It's offline for a few seconds while it restarts. A video that was being made at that moment
  starts again by itself when the studio is back.
- **Your videos and projects** are kept on the Render disk between restarts and updates. You can still download
  any video from its page, as before.
- **If something goes wrong:** the **Logs** tab on the service shows what the studio printed. Copy the lines
  around the error into the project chat (check there's no key in them first; the studio never prints keys).
- **On your Mac** nothing changes: `python run.py` still works with your `.env` file, and it doesn't ask for a
  password.
