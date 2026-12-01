# Autonomous News Verification Agent → YouTube Shorts

An agent that finds tech stories covered by more than one outlet, checks them against Hacker News, scores them, and turns approved stories into narrated vertical YouTube Shorts. A person approves every story and every finished video in Telegram before anything is published.

## How it works

```mermaid
flowchart TD
    RSS[TechCrunch + CNET RSS feeds] --> Match[Gemini: match the same event across both outlets\nand flag factual discrepancies]
    Match --> HN[Hacker News: is the story trending?]
    HN --> Score[Score and rank\nkeep top 3 at or above 0.7]
    Score --> CP1{Checkpoint 1\nTelegram: approve story?}
    CP1 -- Reject --> Stop1[Skip]
    CP1 -- Approve --> Script[Gemini: segmented script\nnarration + visual search term per segment]
    Script --> Voice[edge-tts: one voiceover per segment\nwith its real duration]
    Voice --> Clips[Pexels: HD clip per segment\ncropped to 1080x1920, trimmed to the audio]
    Clips --> Video[MoviePy: assemble the final Short]
    Video --> CP2{Checkpoint 2\nTelegram: approve the video?}
    CP2 -- Reject --> Stop2[Not published]
    CP2 -- Approve --> YT[YouTube Data API: upload as a Short]
```

### Story scoring

Each matched story gets a composite score:

| Signal | Weight | Values |
| --- | --- | --- |
| Cross-source agreement (Gemini match confidence) | 0.4 | high 1.0, medium 0.6, low 0.3 |
| Trending on Hacker News | 0.4 | yes 1.0, no 0.0 |
| Recency | 0.2 | under 24h 1.0, under 48h 0.5, older 0.0 |

Stories scoring at least **0.7** qualify, and the top 3 go to Telegram. If none qualify, the closest near-misses are sent and labelled as below the threshold.

### Narration and visuals stay in sync

The script is generated as segments, each with its own narration and its own visual search term. Every segment gets its own voiceover, and its clip is trimmed (or looped) to that exact audio length, so the visuals change with what is being said.

## Project layout

| File | Role |
| --- | --- |
| `daily_pipeline.py` | Entry point: runs the whole flow end to end |
| `news_pipeline.py` | Steps 1–4: fetch feeds, match stories, check Hacker News, score |
| `telegram_notify.py` | Sends each story to Telegram with Approve/Reject buttons |
| `telegram_wait.py` | Polls Telegram for the button press |
| `script_generator.py` | Generates the segmented script with Gemini |
| `segment_voiceover.py` | Generates one voiceover per segment with edge-tts |
| `video_assembler.py` | Downloads, crops, trims, and assembles the final video |
| `video_approval.py` | Sends the finished video to Telegram for final approval |
| `youtube_upload.py` | Uploads the approved video as a YouTube Short |
| `voiceover_generator.py`, `visual_sourcer.py` | Earlier standalone prototypes (single-file voiceover, Pexels search test); not used by `daily_pipeline.py` |

## Setup

**Requirements:** Python 3.10+, `curl` on your PATH (built into macOS, Linux, and Windows 10+).

```bash
python -m venv myenv
source myenv/bin/activate        # Windows: myenv\Scripts\activate
pip install -r requirements.txt
```

### API keys

Copy `.env.example` to `.env` and fill in:

| Variable | Where to get it |
| --- | --- |
| `GEMINI_API_KEY` | Google AI Studio |
| `PEXELS_API_KEY` | pexels.com/api |
| `TELEGRAM_BOT_TOKEN` | Create a bot with @BotFather |
| `TELEGRAM_CHAT_ID` | Your chat ID with the bot |

The scripts read these from environment variables, so load them into your shell before running:

```bash
set -a; source .env; set +a      # macOS/Linux
```

On Windows, set them with `setx` or in your terminal session.

### YouTube upload

1. In Google Cloud Console, enable the **YouTube Data API v3** and create an **OAuth client ID (Desktop app)**.
2. Download it as `client_secret.json` into the project folder.
3. On the first upload a browser window asks you to sign in. A `token.pickle` is saved so later runs don't ask again.

`client_secret.json`, `token.pickle`, `.env`, and generated media are all git-ignored.

## Run

```bash
python daily_pipeline.py
```

Then approve or reject stories and videos from Telegram as they arrive.

Individual steps can also be run on their own for testing, for example `python news_pipeline.py` to see today's ranked stories without generating any video.

## Notes

- Uploaded videos are set to **public**. Change `privacyStatus` in `youtube_upload.py` to `"private"` or `"unlisted"` while testing.
- Uses the `google-generativeai` SDK with `gemini-2.5-flash`.
