# Source: Cloudflare Workers AI, Flux. Free, scriptable, batch.

**Tool:** `tools/flux-image.py`. Needs a Workers AI API token in `CLOUDFLARE_WORKERS_AI_TOKEN` (and your account ID; see the script's `--help`).

**Use for:** unattended batch plates, background fields, generated 16:9 backdrops. The default model `flux-2-klein-4b` is natively 16:9.

**Budget:** the free daily allowance is measured in neurons and runs out after roughly 80 images at 1920-wide sizes (HTTP 429; resets 00:00 UTC). Budget a big batch as a day's allowance.

**Do NOT use for:** reference locking or character work. Flux does none; faces and recurring characters go to agy or Flow.

**Rules:**
- Width snaps to a multiple of 16, so a requested 1080 comes back 1072. Resize to the exact size after generating.
- Output moderation (error 3030) can fire on plainly benign prompts. Reword in plainer, more literal object language and re-run; switching models isn't the fix.
