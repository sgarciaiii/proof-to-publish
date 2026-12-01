# Source: a real frame from the footage (routing row 1)

**Not a model.** Extract a real frame from the video's own export.

**Use when:** the subject is hardware, a screen, a dashboard, a terminal, a place, a dish: anything that was actually on camera.

**Why it outranks every generator in "real thing" niches:** where viewers photograph their own hardware or work, an AI-illustrated tile reads as a low-quality signal to cold strangers. A real frame of the actual thing avoids that entirely.

```bash
ffmpeg -v error -y -ss <SECONDS> -i "<video export>" -frames:v 1 \
  -vf "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720" "<out.png>"
```

**Pick the timestamp by looking, not guessing:** extract 3 or 4 candidates across the video and read them. The frame that carries the video's single strongest visual moment wins.

**Constraint:** limited to what was shot. If no frame carries the concept, say so and route to row 2 rather than forcing a weak frame.
