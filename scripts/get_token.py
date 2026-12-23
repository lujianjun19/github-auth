#!/usr/bin/env python3
"""
GitHub Device Flow — session-scoped token helper.

Usage:
  python3 get_token.py            # get (or reuse) token; prints to stdout
  python3 get_token.py --start    # request a device code and return at once
  python3 get_token.py --wait     # after --start: wait for authorization
  python3 get_token.py --status   # show cache state without triggering auth
  python3 get_token.py --clear    # delete local caches; tokens stay valid
  python3 get_token.py --revoke   # revoke tokens on GitHub, then delete them

--workflow selects a separate token that may also push workflow files.  With
--clear or --revoke it limits the action to that token.

Token is cached in TOKEN_FILE until /tmp is cleaned (usually at reboot, but
that depends on the system).  On first call the script runs the Device Flow, shows
the user the verification URL + code, polls until authorization completes,
then saves the token.  Subsequent calls return the cached token instantly.
"""

import argparse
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
WORKFLOW_SCOPE = "repo workflow"  # only with --workflow, cached separately
TOKEN_FILE  = "/tmp/.github_auth_token"  # lasts until /tmp is cleaned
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


def _token_file(workflow: bool) -> str:
    return TOKEN_FILE + ("_workflow" if workflow else "")


def _pending_file(workflow: bool) -> str:
    return _token_file(workflow) + ".pending"


def _load_cached(path: str | None = None) -> str | None:
    """Return the cached token, or None if not present.

    The cache path (default TOKEN_FILE) is a predictable name in a shared directory, so only a private
    regular file owned by the current user is trusted; anything else aborts.
    """
    path = path or TOKEN_FILE
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError as e:  # symlink, or another user's private file
        _refuse(path, e.strerror)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            _refuse(path, "not a private regular file owned by you")
        return os.read(fd, 4096).decode().strip() or None
    finally:
        os.close(fd)


def _refuse(path: str, reason: str):
    print(f"❌  Refusing to use {path}: {reason}. Remove it and retry.",
          file=sys.stderr)
    sys.exit(1)


def _save_token(token: str, path: str | None = None) -> None:
    # mkstemp creates a new 0600 file; the rename is atomic and replaces
    # the path itself instead of following a symlink.
    path = path or TOKEN_FILE
    fd, tmp = tempfile.mkstemp(prefix=".github_auth_token.",
                               dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w") as f:
            f.write(token)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def _remove(path: str) -> bool:
    try:
        os.remove(path)
        return True
    except FileNotFoundError:
        return False


def _clear_token(modes=(False, True)) -> None:
    removed = False
    for workflow in modes:
        removed = _remove(_token_file(workflow)) or removed
        _remove(_pending_file(workflow))
    if removed:
        print("🗑️  GitHub session token cleared.", file=sys.stderr)
    else:
        print("ℹ️  No cached token found.", file=sys.stderr)


def _revoke_token(modes=(False, True)) -> None:
    tokens = [t for t in (_load_cached(_token_file(w)) for w in modes) if t]
    if not tokens:
        print("ℹ️  No cached token to revoke.", file=sys.stderr)
        return
    # Must be unauthenticated: GitHub answers 403 to authenticated requests.
    req = urllib.request.Request(
        REVOKE_URL,
        data=json.dumps({"credentials": tokens}).encode(),
        headers={"Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=15).close()
    except urllib.error.URLError as e:  # includes HTTPError
        print(f"❌  Revocation failed, token kept in cache: {e}", file=sys.stderr)
        sys.exit(1)
    print("✅  GitHub accepted the revocation request.", file=sys.stderr)
    _clear_token(modes)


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


def _usable_token(path: str) -> str | None:
    """Return the cached token unless GitHub rejects it."""
    tok = _load_cached(path)
    if tok and _is_rejected(tok):
        print("⚠️   GitHub rejected the cached token; authorizing again.", file=sys.stderr)
        return None
    return tok


def _request_code(scope: str) -> dict:
    """Ask for a device code, show it to the user and return the polling state."""
    print("🔐 Requesting device code from GitHub...", file=sys.stderr)
    r = _post(DEVICE_URL, {"client_id": CLIENT_ID, "scope": scope})
    expires_in = r.get("expires_in", 900)

    print(file=sys.stderr)
    print("=" * 62, file=sys.stderr)
    print(f"  🌐  Open in browser : {r['verification_uri']}", file=sys.stderr)
    print(f"  🔑  Enter code      : {r['user_code']}", file=sys.stderr)
    print(f"  🔓  Requested scope : {scope}", file=sys.stderr)
    print("=" * 62, file=sys.stderr)
    print(f"  ⏳  Code valid for {expires_in}s", file=sys.stderr)
    print(file=sys.stderr)

    return {"device_code": r["device_code"],
            "interval": r.get("interval", 5),
            "expires_at": time.time() + expires_in}


def _poll(pending: dict) -> str:
    """Block until the user authorizes. Returns the token or exits."""
    interval = pending["interval"]
    while time.time() < pending["expires_at"]:
        time.sleep(interval)
        sys.stderr.write(".")
        sys.stderr.flush()

        poll = _post(TOKEN_URL, {
            "client_id":   CLIENT_ID,
            "device_code": pending["device_code"],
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


def _device_flow(scope: str) -> str:
    """Run Device Authorization Flow; block until authorized. Returns token."""
    return _poll(_request_code(scope))


def _start(workflow: bool) -> None:
    if _usable_token(_token_file(workflow)):
        print("✅  Already authorized; no code needed.", file=sys.stderr)
        return
    pending = _request_code(WORKFLOW_SCOPE if workflow else SCOPE)
    _save_token(json.dumps(pending), _pending_file(workflow))
    flag = " --workflow" if workflow else ""
    print(f"  ▶   After authorizing, run: get_token.py --wait{flag}", file=sys.stderr)


def _wait(workflow: bool) -> None:
    pending = _load_cached(_pending_file(workflow))
    if not pending:
        if _load_cached(_token_file(workflow)):
            print("✅  Already authorized.", file=sys.stderr)
            return
        print("❌  No pending authorization. Run --start first.", file=sys.stderr)
        sys.exit(1)
    try:
        token = _poll(json.loads(pending))
    except SystemExit:  # denied or expired: the code is useless now
        _remove(_pending_file(workflow))
        raise
    _save_token(token, _token_file(workflow))
    _remove(_pending_file(workflow))
    print("💾  Token cached for this session.", file=sys.stderr)


def _status() -> None:
    for workflow in (False, True):
        name = "workflow token" if workflow else "token"
        if _load_cached(_token_file(workflow)):
            print(f"✅  Cached {name} present.", file=sys.stderr)
        elif _load_cached(_pending_file(workflow)):
            print(f"⏳  Authorization pending for the {name}; run --wait.", file=sys.stderr)
        else:
            print(f"ℹ️   No cached {name}.", file=sys.stderr)


# ── main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    # Unknown or abbreviated options must fail: the default action prints a token.
    parser = argparse.ArgumentParser(
        description=__doc__, allow_abbrev=False,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group()
    for name in ("start", "wait", "status", "clear", "revoke"):
        action.add_argument(f"--{name}", action="store_true")
    parser.add_argument("--workflow", action="store_true")
    args = parser.parse_args()
    modes = (True,) if args.workflow else (False, True)

    if args.clear:
        _clear_token(modes)
    elif args.revoke:
        _revoke_token(modes)
    elif args.status:
        _status()
    elif args.start:
        _start(args.workflow)
    elif args.wait:
        _wait(args.workflow)
    else:
        path = _token_file(args.workflow)
        tok = _usable_token(path)
        if tok:
            print("ℹ️   Reusing cached GitHub token.", file=sys.stderr)
        else:
            tok = _device_flow(WORKFLOW_SCOPE if args.workflow else SCOPE)
            _save_token(tok, path)
            print("💾  Token cached for this session.", file=sys.stderr)

        # Only the token goes to stdout — callers capture it.
        print(tok)


if __name__ == "__main__":
    main()
