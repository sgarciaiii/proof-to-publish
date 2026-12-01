# Source: Google Flow (Nano Banana Pro). The exception, not the rule.

Runs in the browser with your Google account; higher tiers and 4K depend on your Google plan (check what your plan shows; don't assume).

**Use when, and only when, one of these is true:**
- The concept genuinely needs 4K (a thumbnail doesn't; 1280x720 is the spec).
- It needs reference locking to one recurring character, which Flux can't do and agy does less reliably.
- The browser-side Flow image editor is the right tool for the edit.

**The friction:** Flow runs through a browser, by hand or by browser automation. That's why agy is the default: same model family, no browser to babysit.

**Landing the file:** download it, move it into the video's `thumbnails/` folder under the concept's name, then run the sidecar so the size is measured, not assumed.

**Text:** Flow makes the image; add the words in HTML with `tools/thumbnail.py` (or any editor). Generated text is unreliable.
