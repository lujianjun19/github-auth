#!/usr/bin/env python3
"""
GitHub Device Flow — session-scoped token helper.

Usage:
  python3 get_token.py            # get (or reuse) token; prints to stdout
  python3 get_token.py --clear    # delete the local cache; token stays valid
  python3 get_token.py --revoke   # revoke the token on GitHub, then delete it
  python3 get_token.py --status   # show cache state without triggering auth

Token is cached in TOKEN_FILE until /tmp is cleaned (usually at reboot, but
that depends on the system).  On first call the script runs the Device Flow, shows
the user the verification URL + code, polls until authorization completes,
then saves the token.  Subsequent calls return the cached token instantly.
"""

import sys
import os
import http.client
import json
import stat
import tempfile
import time
import urllib.error
import urllib.request
import urllib.parse

# ── config ──────────────────────────────────────────────────────────────────
# GitHub CLI's public OAuth App — supports device flow with repo scope.
CLIENT_ID   = "178c6fc778ccc68e1d6a"
SCOPE       = "repo"
TOKEN_FILE  = "/tmp/.pi_github_token"  # lasts until /tmp is cleaned
DEVICE_URL  = "https://github.com/login/device/code"
TOKEN_URL   = "https://github.com/login/oauth/access_token"
REVOKE_URL  = "https://api.github.com/credentials/revoke"
USER_URL    = "https://api.github.com/user"

# ── helpers ──────────────────────────────────────────────────────────────────

def _post(url: str, payload: dict) -> dict:
    data = urllib.parse.urlencode(payload).encode()
    req  = urllib.request.Request(url, data=data,
                                  headers={"Accept": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=15).read())


def _load_cached() -> str | None:
    """Return the cached token, or None if not present.

    TOKEN_FILE is a predictable name in a shared directory, so only a private
    regular file owned by the current user is trusted; anything else aborts.
    """
    try:
        fd = os.open(TOKEN_FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError as e:  # symlink, or another user's private file
        _refuse(e.strerror)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            _refuse("not a private regular file owned by you")
        return os.read(fd, 4096).decode().strip() or None
    finally:
        os.close(fd)


def _refuse(reason: str):
    print(f"❌  Refusing to use {TOKEN_FILE}: {reason}. Remove it and retry.",
          file=sys.stderr)
    sys.exit(1)


def _save_token(token: str) -> None:
    # mkstemp creates a new 0600 file; the rename is atomic and replaces
    # TOKEN_FILE itself instead of following a symlink.
    fd, tmp = tempfile.mkstemp(prefix=".pi_github_token.",
                               dir=os.path.dirname(TOKEN_FILE))
    try:
        with os.fdopen(fd, "w") as f:
            f.write(token)
        os.replace(tmp, TOKEN_FILE)
    except BaseException:
        os.unlink(tmp)
        raise


def _clear_token() -> None:
    try:
        os.remove(TOKEN_FILE)
        print("🗑️  GitHub session token cleared.", file=sys.stderr)
    except FileNotFoundError:
        print("ℹ️  No cached token found.", file=sys.stderr)


def _revoke_token() -> None:
    token = _load_cached()
    if not token:
        print("ℹ️  No cached token to revoke.", file=sys.stderr)
        return
    # Must be unauthenticated: GitHub answers 403 to authenticated requests.
    req = urllib.request.Request(
        REVOKE_URL,
        data=json.dumps({"credentials": [token]}).encode(),
        headers={"Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=15).close()
    except urllib.error.URLError as e:  # includes HTTPError
        print(f"❌  Revocation failed, token kept in cache: {e}", file=sys.stderr)
        sys.exit(1)
    print("✅  GitHub accepted the revocation request.", file=sys.stderr)
    _clear_token()


def _is_rejected(token: str) -> bool:
    """True only on HTTP 401; network errors and other statuses keep the token."""
    req = urllib.request.Request(USER_URL)
    # Unredirected: never forward the token to wherever a redirect points.
    req.add_unredirected_header("Authorization", f"Bearer {token}")
    try:
        urllib.request.urlopen(req, timeout=15).close()
    except urllib.error.HTTPError as e:
        return e.code == 401
    except (OSError, http.client.HTTPException):
        pass
    return False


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

    if "--revoke" in args:
        _revoke_token()
        return

    if "--status" in args:
        tok = _load_cached()
        if tok:
            print("✅  Cached token present.", file=sys.stderr)
        else:
            print("ℹ️   No cached token — run without --status to authenticate.",
                  file=sys.stderr)
        return

    tok = _load_cached()
    if tok and _is_rejected(tok):
        print("⚠️   GitHub rejected the cached token; authorizing again.", file=sys.stderr)
        tok = None

    if tok:
        print("ℹ️   Reusing cached GitHub token.", file=sys.stderr)
    else:
        tok = _device_flow()
        _save_token(tok)
        print("💾  Token cached for this session.", file=sys.stderr)

    # Only the token goes to stdout — callers capture it.
    print(tok)


if __name__ == "__main__":
    main()
