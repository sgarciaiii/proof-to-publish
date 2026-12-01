"""Shared channel config for every script in tools/.

Every script reads your channels from ONE file, `channels.json` at the repo root
(or the path in the YT_CHANNELS_FILE environment variable). Copy
`channels.example.json` to `channels.json` and fill it in.

The channel-ID gate is not optional. Each channel entry MUST carry its real
channel ID (starts with "UC", 24 characters; YouTube Studio -> Settings ->
Channel -> Advanced settings). Every script checks that the OAuth token it is
about to use belongs to that ID before it reads or writes anything. If you run
more than one channel, this is what stops an upload landing on the wrong one.

OAuth tokens live in ~/.config/<slug>-youtube/ (one folder per channel, never
shared), created by `python3 tools/youtube-uploader.py --setup --channel <slug>`.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

SUITE_ROOT = Path(__file__).resolve().parent.parent
CHANNEL_ID_RE = re.compile(r"^UC[0-9A-Za-z_-]{22}$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class ConfigError(SystemExit):
    pass


def config_path() -> Path:
    env = os.environ.get("YT_CHANNELS_FILE")
    return Path(env).expanduser() if env else SUITE_ROOT / "channels.json"


def _help_requested() -> bool:
    return any(a in ("-h", "--help") for a in sys.argv[1:])


def load() -> dict:
    """Return {slug: cfg}. cfg keys: slug, name, handle, channel_id, creds_dir,
    token, playlist_id, playlist_name. Exits with a plain message on a bad file,
    except when only --help was asked for: help must work before setup."""
    try:
        return _load()
    except ConfigError:
        if _help_requested():
            return {"__default__": None}
        raise


def _load() -> dict:
    path = config_path()
    if not path.exists():
        raise ConfigError(
            f"✗ No channel config at {path}.\n"
            f"  Copy channels.example.json to channels.json and fill in your channel(s).")
    try:
        raw = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise ConfigError(f"✗ {path} is not valid JSON: {e}")
    chans = raw.get("channels") or {}
    if not chans:
        raise ConfigError(f"✗ {path} has no channels. Add at least one under \"channels\".")
    out = {}
    for slug, c in chans.items():
        if not SLUG_RE.match(slug):
            raise ConfigError(f"✗ channel slug '{slug}': use lowercase letters, digits and hyphens.")
        cid = (c.get("channel_id") or "").strip()
        if not CHANNEL_ID_RE.match(cid):
            raise ConfigError(
                f"✗ channel '{slug}': channel_id '{cid}' is not a real channel ID.\n"
                f"  It starts with UC and is 24 characters (Studio -> Settings -> Channel -> Advanced).\n"
                f"  The ID gate cannot be skipped: every script refuses to run without it.")
        creds = Path.home() / ".config" / f"{slug}-youtube"
        out[slug] = {
            "slug": slug,
            "name": c.get("name") or slug,
            "handle": c.get("handle") or "",
            "channel_id": cid,
            "creds_dir": creds,
            "token": creds / "token.json",
            "playlist_id": c.get("default_playlist_id") or None,
            "playlist_name": c.get("default_playlist_name") or None,
        }
    default = raw.get("default")
    if default and default not in out:
        raise ConfigError(f"✗ \"default\": '{default}' is not one of your channels ({', '.join(out)}).")
    out["__default__"] = default or (next(iter(out)) if len(out) == 1 else None)
    return out


def channels() -> dict:
    """{slug: cfg} without the default marker."""
    return {k: v for k, v in load().items() if k != "__default__"}


def default_slug() -> str | None:
    return load()["__default__"]


def resolve(slug: str | None) -> dict:
    """The cfg for `slug`, or the default channel when slug is None."""
    data = load()
    slug = slug or data["__default__"]
    if not slug:
        names = ", ".join(k for k in data if k != "__default__")
        raise ConfigError(f"✗ You have more than one channel and no \"default\". Pass --channel ({names}).")
    if slug not in data or slug == "__default__":
        names = ", ".join(k for k in data if k != "__default__")
        raise ConfigError(f"✗ Unknown channel '{slug}'. Yours: {names}")
    return data[slug]


def creds_from(token: Path):
    """Load and refresh an OAuth token file. Exits with a setup hint if missing."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    if not token.exists():
        slug = token.parent.name.removesuffix("-youtube")
        raise ConfigError(f"✗ No token at {token}. Run: python3 tools/youtube-uploader.py --setup --channel {slug}")
    data = json.loads(token.read_text())
    creds = Credentials(
        token=data.get("token"),
        refresh_token=data.get("refresh_token"),
        token_uri=data.get("token_uri", "https://oauth2.googleapis.com/token"),
        client_id=data.get("client_id"),
        client_secret=data.get("client_secret"),
        scopes=data.get("scopes"),
    )
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        data["token"] = creds.token
        token.write_text(json.dumps(data, indent=2))
    return creds


def assert_token_channel(youtube, cfg: dict) -> None:
    """The gate. Refuse unless the token's own channel is cfg's channel."""
    items = youtube.channels().list(part="id", mine=True).execute().get("items", [])
    mine = items[0]["id"] if items else None
    if mine != cfg["channel_id"]:
        raise ConfigError(
            f"✗ CHANNEL GATE: the token at {cfg['token']} belongs to {mine}, "
            f"but '{cfg['slug']}' is {cfg['channel_id']}. Refusing.\n"
            f"  Re-run: python3 tools/youtube-uploader.py --setup --channel {cfg['slug']}")


# ── Video IDs that start with a hyphen ────────────────────────────────────────
# An 11-character YouTube ID may begin with '-'. argparse reads such a token as
# an option flag and the script dies with "argument required". This swaps each
# ID-shaped token for a placeholder before argparse sees it and puts it back
# after, so it also covers an ID passed as a flag value. The second character
# must not be '-', or an 11-character long flag like --thumbnail would match.
_YT_ID_RE = re.compile(r"^-[A-Za-z0-9_][A-Za-z0-9_-]{9}$")


def parse_args_with_id_guard(parser, argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    swapped = {}
    for i, tok in enumerate(argv):
        if _YT_ID_RE.match(tok):
            placeholder = f"__ytid{len(swapped)}__"
            swapped[placeholder] = tok
            argv[i] = placeholder
    args = parser.parse_args(argv)
    for name, val in vars(args).items():
        if isinstance(val, str) and val in swapped:
            setattr(args, name, swapped[val])
        elif isinstance(val, list):
            setattr(args, name, [swapped.get(v, v) if isinstance(v, str) else v for v in val])
    return args


def run(main) -> None:
    """Run a script's main() and turn API errors into one readable line instead
    of a traceback. Exit 2 on an API error."""
    try:
        from googleapiclient.errors import HttpError
    except ImportError:  # the catalog's default mode runs without Google libraries
        HttpError = ()
    try:
        rc = main()
    except HttpError as e:  # type: ignore[misc]
        status = getattr(getattr(e, "resp", None), "status", "?")
        reason = ""
        try:
            details = json.loads(e.content.decode()).get("error", {})
            reason = (details.get("errors") or [{}])[0].get("reason", "") or details.get("status", "")
            message = re.sub(r"<[^>]+>", "", details.get("message", ""))
        except Exception:
            message = str(e)
        print(f"✗ YouTube API error {status} {reason}: {message}".rstrip(), file=sys.stderr)
        if reason in ("quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded"):
            print("  Your Google Cloud project's daily API quota is used up. It resets at midnight "
                  "Pacific time. Every script spends quota, writes and searches far more than reads.",
                  file=sys.stderr)
        sys.exit(2)
    sys.exit(rc if isinstance(rc, int) else 0)


if __name__ == "__main__":
    print("Needs: the standard library to read channels.json; the google-auth package (requirements.txt)\n"
          "to load a token (creds_from).\n\n"
          "ytchannels.py is a library, not a command: the shared channel config and channel-ID check every YouTube script imports.")
