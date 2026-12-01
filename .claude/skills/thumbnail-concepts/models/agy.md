# Source: agy (Google's Antigravity CLI), Nano Banana. The default generator.

**Binary:** `agy` on your PATH. It's per-machine: check with `command -v agy` before relying on it.

**Why it's the default for thumbnails:** same model family as Google Flow, fully scriptable with no browser automation, and its 1376x768 output cap exceeds the 1280x720 thumbnail spec. The cap that rules it out for 4K b-roll doesn't bind here.

## It misreports its own output size

agy is capped at 1376x768 but reports whatever size you asked for. Ask for 4K and it says it made 4K. **Never trust its self-report; measure the file:**

```bash
python3 .claude/skills/thumbnail-concepts/scripts/sidecar.py <image> --engine agy --model nano-banana ...
```

The sidecar records measured pixels. Below 1280x720 means under spec for YouTube: regenerate or upscale deliberately, and note which.

**Good for:** photoreal stills, hardware, objects, scenes; a new face shot generated from a face reference image you pass it by file name.
**Not for:** anything that must stay locked to one recurring character across many images; that's Flow.
