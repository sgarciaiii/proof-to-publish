#!/usr/bin/env python3
"""Needs: a Cloudflare account with Workers AI (required): CLOUDFLARE_ACCOUNT_ID and
CLOUDFLARE_WORKERS_AI_TOKEN (an API token with Account > Workers AI > Read), from the environment
or a `.env` file at the repo root. No Python packages beyond the standard library.

Generate an image with Cloudflare Workers AI (Flux): a free-tier, fully scriptable image engine.

Good for: batch or unattended stills (b-roll, thumbnail backgrounds) where a chat-based image tool
would need a browser. Not good for: a recurring character, since there is no reference image locking.

Free tier: about 10,000 neurons a day per account. Roughly 80 images at 1920x1072 use up the whole
day: the API then answers HTTP 429 with code 4006 until the reset at 00:00 UTC. Budget a long video's
stills as one day's allowance.

Usage:
  python3 tools/flux-image.py "a red apple on a white table" --out apple.png
  python3 tools/flux-image.py "..." --width 1080 --height 1920 --out short-bg.png
  python3 tools/flux-image.py "..." --model flux-1-schnell            # fastest, square only

Models (short names):
  flux-2-klein-4b  DEFAULT. multipart API, supports width/height (16:9, 9:16 etc.).
  flux-1-schnell   JSON API, prompt + steps only, 1024x1024 fixed. Fastest and cheapest.
  flux-2-klein-9b  multipart API. WARNING: output moderation false-positives on benign prompts
  flux-2-dev       (error 3030; a plain "small computer on a desk" prompt was flagged 3 times out of 3
                   across 9b and dev while 4b and schnell passed the identical prompt). Use 4b unless a
                   specific image needs the bigger model AND survives the filter.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

SUITE_ROOT = Path(__file__).resolve().parent.parent

MODELS = {
    "flux-1-schnell": ("@cf/black-forest-labs/flux-1-schnell", "json"),
    "flux-2-klein-4b": ("@cf/black-forest-labs/flux-2-klein-4b", "multipart"),
    "flux-2-klein-9b": ("@cf/black-forest-labs/flux-2-klein-9b", "multipart"),
    "flux-2-dev": ("@cf/black-forest-labs/flux-2-dev", "multipart"),
}


def env_value(name: str) -> str | None:
    """The variable from the environment, else from a repo-root .env line NAME=value."""
    val = os.getenv(name)
    if val:
        return val
    env_file = SUITE_ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.strip().startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'") or None
    return None


def run_model(token: str, account: str, model_id: str, mode: str, prompt: str,
              width: int, height: int, steps: int) -> bytes:
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model_id}"
    if mode == "json":
        body = json.dumps({"prompt": prompt, "steps": steps}).encode()
        headers = {"Content-Type": "application/json"}
    else:
        boundary = uuid.uuid4().hex
        fields = {"prompt": prompt, "width": str(width), "height": str(height)}
        parts = "".join(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
            for k, v in fields.items()
        )
        body = (parts + f"--{boundary}--\r\n").encode()
        headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            payload = json.loads(r.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode()[:400]
        hint = ""
        if '"code":3030' in detail:
            hint = ("\nhint: 3030 = output moderation flag; flux-2-klein-9b/dev false-positive often. "
                    "Retry with --model flux-2-klein-4b or flux-1-schnell")
        elif e.code == 429 or '"code":4006' in detail:
            hint = "\nhint: the account's daily free allowance is used up; it resets at 00:00 UTC"
        sys.exit(f"error: HTTP {e.code} from Workers AI: {detail}{hint}")
    except urllib.error.URLError as e:
        sys.exit(f"error: could not reach Workers AI: {e.reason}")
    img_b64 = (payload.get("result") or {}).get("image")
    if not img_b64:
        sys.exit(f"error: no image in response; errors: {payload.get('errors')}")
    return base64.b64decode(img_b64)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt", help="text prompt for the image")
    ap.add_argument("--out", default="flux-out.png", help="output PNG path (default: flux-out.png)")
    ap.add_argument("--model", default="flux-2-klein-4b", choices=sorted(MODELS),
                    help="model short name (default: flux-2-klein-4b)")
    ap.add_argument("--width", type=int, default=1280, help="width, flux-2 models only (default: 1280)")
    ap.add_argument("--height", type=int, default=720, help="height, flux-2 models only (default: 720)")
    ap.add_argument("--steps", type=int, default=8, help="steps, flux-1-schnell only (default/max: 8)")
    ap.add_argument("--account", default=None,
                    help="Cloudflare account ID (default: CLOUDFLARE_ACCOUNT_ID from the environment or .env)")
    args = ap.parse_args()

    account = args.account or env_value("CLOUDFLARE_ACCOUNT_ID")
    if not account:
        sys.exit("error: no Cloudflare account ID. Set CLOUDFLARE_ACCOUNT_ID (environment or repo-root .env) "
                 "or pass --account. It is on the Cloudflare dashboard's Workers AI page.")
    token = env_value("CLOUDFLARE_WORKERS_AI_TOKEN")
    if not token:
        sys.exit("error: CLOUDFLARE_WORKERS_AI_TOKEN not set (environment or repo-root .env). "
                 "Create an API token with Account > Workers AI > Read.")

    model_id, mode = MODELS[args.model]
    if mode == "json" and (args.width, args.height) != (1280, 720):
        print("note: flux-1-schnell ignores width/height (fixed 1024x1024)", file=sys.stderr)

    png = run_model(token, account, model_id, mode, args.prompt,
                    args.width, args.height, args.steps)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(png)
    print(f"{out} ({len(png)} bytes, {args.model})")


if __name__ == "__main__":
    main()
