# AI Creative Studio MVP (feature branch)

## Current scope

- `/video-studio/creative-brief` drafts a concept and 2–3 distinct scene prompts through OpenAI.
- A user may click **Generate scene MP4 (paid)** for one scene at a time.
- Each click starts one Runway Dev task using Seedance 2.5 Flash, downloads its expiring result immediately, and converts it with FFmpeg to a vertical 1080×1920 H.264/AAC MP4.
- The generated clip appears in the existing Edited Vertical Videos download list.
- Existing real-source AI Montage is unchanged.
- TikTok publishing remains manual.

This is a first integration milestone, not yet a full multi-scene automatic final-video assembler. The scene prompts/transition notes are currently storyboard guidance; they are not automatically applied between clips.

## Required server environment

- `OPENAI_API_KEY`: existing key for creative brief generation.
- `RUNWAYML_API_SECRET`: Runway Dev API key, stored as a Railway secret/environment variable only.
- Optional `OPENAI_CREATIVE_MODEL` and `RUNWAY_VIDEO_MODEL` overrides.

No provider key is committed to GitHub. No Railway variables or Production deployment were changed in this feature work.

## Cost / paid actions

The UI asks for confirmation before each paid scene request. At the published Seedance 2.5 Flash 720p rate, a 5-second scene is estimated at about $1.00; provider minimums and pricing can change. The app does not automatically retry failed or timed-out generations. A user can intentionally request several scenes separately, so the per-click confirmation is not a total-project spending cap.

Runway task API version: `2024-11-06`. Output URLs are temporary; the adapter downloads the MP4 into persistent `/data/edited` storage before the provider URL expires.

## Testing

Run:

```bash
python -m unittest discover -s tests -v
```

Runway API behavior is tested with mocked HTTP responses; real generation requires a configured key and provider credits.
