#!/usr/bin/env python3
"""
GitHub Device Flow — session-scoped token helper.

Usage:
  python3 get_token.py            # get (or reuse) token; prints to stdout
  python3 get_token.py --clear    # revoke session cache (logout)
  python3 get_token.py --status   # show cache state without triggering auth

Token is cached in TOKEN_FILE for the lifetime of the OS session (/tmp is
cleared on reboot).  On first call the script runs the Device Flow, shows
the user the verification URL + code, polls until authorization completes,
then saves the token.  Subsequent calls return the cached token instantly.
"""

import sys
import os
import json
import time
import urllib.request
import urllib.parse

# ── config ──────────────────────────────────────────────────────────────────
# GitHub CLI's public OAuth App — supports device flow with repo scope.
CLIENT_ID   = "178c6fc778ccc68e1d6a"
SCOPE       = "repo"
TOKEN_FILE  = "/tmp/.pi_github_token"  # session lifetime (cleared on reboot)
DEVICE_URL  = "https://github.com/login/device/code"
TOKEN_URL   = "https://github.com/login/oauth/access_token"

# ── helpers ──────────────────────────────────────────────────────────────────

def _post(url: str, payload: dict) -> dict:
    data = urllib.parse.urlencode(payload).encode()
    req  = urllib.request.Request(url, data=data,
                                  headers={"Accept": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=15).read())


def _load_cached() -> str | None:
    """Return the cached token, or None if not present."""
    try:
        with open(TOKEN_FILE) as f:
            tok = f.read().strip()
            return tok if tok else None
    except FileNotFoundError:
        return None


def _save_token(token: str) -> None:
    with open(TOKEN_FILE, "w") as f:
        f.write(token)
    os.chmod(TOKEN_FILE, 0o600)


def _clear_token() -> None:
    try:
        os.remove(TOKEN_FILE)
        print("🗑️  GitHub session token cleared.", file=sys.stderr)
    except FileNotFoundError:
        print("ℹ️  No cached token found.", file=sys.stderr)


def _device_flow() -> str:
    """Run Device Authorization Flow; block until authorized. Returns token."""
    print("🔐 Requesting device code from GitHub...", file=sys.stderr)
    r = _post(DEVICE_URL, {"client_id": CLIENT_ID, "scope": SCOPE})

    device_code      = r["device_code"]
    user_code        = r["user_code"]
    verification_uri = r["verification_uri"]
    interval         = r.get("interval", 5)
    expires_in       = r.get("expires_in", 900)

    print(file=sys.stderr)
    print("=" * 62, file=sys.stderr)
    print(f"  🌐  Open in browser : {verification_uri}", file=sys.stderr)
    print(f"  🔑  Enter code      : {user_code}", file=sys.stderr)
    print("=" * 62, file=sys.stderr)
    print(f"  ⏳  Code valid for {expires_in}s — polling…", file=sys.stderr)
    print(file=sys.stderr)

    deadline = time.time() + expires_in
    while time.time() < deadline:
        time.sleep(interval)
        sys.stderr.write(".")
        sys.stderr.flush()

        poll = _post(TOKEN_URL, {
            "client_id":   CLIENT_ID,
            "device_code": device_code,
            "grant_type":  "urn:ietf:params:oauth:grant-type:device_code",
        })

        if "access_token" in poll:
            print("\n✅  Authorization successful.", file=sys.stderr)
            return poll["access_token"]

        err = poll.get("error", "")
        if err == "authorization_pending":
            continue
        if err == "slow_down":
            interval += 5
            continue
        if err == "expired_token":
            print("\n❌  Device code expired. Re-run to start over.", file=sys.stderr)
            sys.exit(1)
        if err == "access_denied":
            print("\n❌  Authorization denied by user.", file=sys.stderr)
            sys.exit(1)
        print(f"\n⚠️   Unexpected response: {poll}", file=sys.stderr)

    print("\n❌  Timed out waiting for authorization.", file=sys.stderr)
    sys.exit(1)


# ── main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    args = sys.argv[1:]

    if "--clear" in args:
        _clear_token()
        return

    if "--status" in args:
        tok = _load_cached()
        if tok:
            print(f"✅  Cached token present: {tok[:6]}…{tok[-4:]}", file=sys.stderr)
        else:
            print("ℹ️   No cached token — run without --status to authenticate.",
                  file=sys.stderr)
        return

    tok = _load_cached()
    if tok:
        print(f"ℹ️   Reusing cached GitHub token ({tok[:6]}…{tok[-4:]})", file=sys.stderr)
    else:
        tok = _device_flow()
        _save_token(tok)
        print("💾  Token cached for this session.", file=sys.stderr)

    # Only the token goes to stdout — callers capture it.
    print(tok)


if __name__ == "__main__":
    main()
