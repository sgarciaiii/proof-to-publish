# narrator/

For the optional VoiceStudio narrator only (recording the lines yourself needs nothing here: see `../README.md`, Narration). Put the narrator's reference read here; none ships with this repo.

- `ref.wav`: a 3 to 10 second WAV of the voice (VoiceStudio refuses a longer reference)
- `ref.txt`: the exact words spoken in it

Only use a voice you have the right to clone. No recording: `python3 -I narrator.py --design` makes a synthetic one here. A project can override this folder with its own `<project>/narrator/`. See `../README.md`, section VoiceStudio (optional).
