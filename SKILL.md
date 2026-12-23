---
name: github-auth
description: Obtain a session-scoped GitHub OAuth token via Device Flow (browser URL + code). Use this skill whenever a GitHub personal access token is needed — for git push/pull over HTTPS, GitHub API calls, or any operation requiring GitHub credentials. The token is cached in /tmp, so Device Flow normally runs once until /tmp is cleaned or the token is revoked.
compatibility: Requires Linux or macOS, Python 3.10+ and internet access to github.com. No extra Python packages needed.
---

# GitHub Auth — Device Flow

Provides a session-cached GitHub OAuth token without requiring a pre-configured Personal Access Token.

## When to use

- `git push` / `git pull` over HTTPS needs credentials
- GitHub REST or GraphQL API calls need a Bearer token
- Any task that says "authenticate with GitHub"

---

## Running the script

In the commands below, replace `<skill-dir>` with the absolute path of the
directory that contains this `SKILL.md`. Commands run from the user's project,
so a relative `scripts/` path would not be found.

---

## Get a token (runs Device Flow on first call, returns cached token on subsequent calls)

```bash
TOKEN=$(python3 "<skill-dir>/scripts/get_token.py")
```

**All human-readable output goes to stderr** (the terminal shows it).  
**Only the raw token is written to stdout**, so `$TOKEN` captures it cleanly.

**Always capture stdout as shown.** Running the script bare prints the token,
which in an agent session puts it into the conversation log.

On first call the script will print:

```
============================================================
  🌐  Open in browser : https://github.com/login/device
  🔑  Enter code      : XXXX-XXXX
============================================================
  ⏳  Code valid for 899s — polling…
```

Wait for the user to complete authorization in the browser.  The script
blocks and polls automatically.  When authorization succeeds it prints
`✅  Authorization successful.` and the token is both returned and cached.

On subsequent calls within the same session it prints:

```
ℹ️   Reusing cached GitHub token.
```

and returns the cached value immediately — **no browser action needed**.

Before reusing it, the script checks the token against the GitHub API. If GitHub
rejects it (HTTP 401, e.g. revoked), Device Flow runs again. If the check cannot
be completed (network error, rate limit), the cached token is returned.

---

## Agents: authorize in two steps

If your agent shows command output only after the command ends, the user never
sees the code while the script above is waiting, and a sandbox may kill a
background copy. Use two separate commands instead. Neither prints the token.

1. Request a code. The command returns at once:

   ```bash
   python3 "<skill-dir>/scripts/get_token.py" --start
   ```

2. Show the user the URL and code, then **end your turn** and wait for them to
   say they have authorized.
3. Collect the token:

   ```bash
   python3 "<skill-dir>/scripts/get_token.py" --wait
   ```

4. Use it with `TOKEN=$(...)` as shown below.

If `--start` reports that you are already authorized, skip to step 4. If
`--wait` is cut off by a command timeout or a network error, run it again; the
code stays pending until it expires.

---

## Push workflow files

GitHub rejects a push that creates or changes `.github/workflows/` unless the
token has the `workflow` scope. Add `--workflow` to request it, only when a
push needs it:

```bash
python3 "<skill-dir>/scripts/get_token.py" --start --workflow
# user authorizes
python3 "<skill-dir>/scripts/get_token.py" --wait --workflow
TOKEN=$(python3 "<skill-dir>/scripts/get_token.py" --workflow)
```

This token is cached separately, so other calls keep using the `repo`-only one.
Revoke it when the push is done:

```bash
python3 "<skill-dir>/scripts/get_token.py" --revoke --workflow
```

---

## Use the token for git push / pull

```bash
TOKEN=$(python3 "<skill-dir>/scripts/get_token.py") &&
TOKEN="$TOKEN" GIT_TERMINAL_PROMPT=0 timeout 120 git \
  -c credential.helper= \
  -c 'credential.https://github.com.helper=!f() { echo username=x-access-token; echo "password=$TOKEN"; }; f' \
  push origin <branch-or-tag>
```

Use the same prefix for `pull`, `fetch` and `ls-remote`.

- `-c credential.helper=` disables the configured helpers, so none of them
  prompts or stores the token.
- The inline helper reads the token from the environment, keeping it out of the
  command line and the remote URL, and answers only for `https://github.com`.
- `GIT_TERMINAL_PROMPT=0` and `timeout` make git fail instead of hanging.
- If `origin` is an SSH remote, replace it with
  `https://github.com/OWNER/REPO.git`.

---

## Use the token for GitHub API calls

```bash
TOKEN=$(python3 "<skill-dir>/scripts/get_token.py")
printf 'Authorization: Bearer %s\n' "$TOKEN" |
  curl -s -H @- https://api.github.com/user
```

The header is passed on stdin, so the token does not show up in the process
list.

---

## Check cache status (no auth triggered)

```bash
python3 "<skill-dir>/scripts/get_token.py" --status
```

---

## Clear the session token (logout)

Delete the local caches only. **The tokens stay valid on GitHub.** Add
`--workflow` to clear only that token.

```bash
python3 "<skill-dir>/scripts/get_token.py" --clear
```

---

## Revoke the token

Invalidate the cached tokens on GitHub and delete the caches, for example when
one may have leaked. This cannot be undone, and GitHub notifies the account
owner. Add `--workflow` to revoke only that token.

```bash
python3 "<skill-dir>/scripts/get_token.py" --revoke
```

GitHub only acknowledges the request and processes it afterwards.

---

## Notes

- The cache files are `/tmp/.github_auth_token` and, for `--workflow`,
  `/tmp/.github_auth_token_workflow` (mode 0600). A `.pending` file next to them
  holds the device code between `--start` and `--wait`.
- The intended session boundary is a reboot, but not every system empties
  `/tmp` then. Run `--clear` or `--revoke` when you need the token gone.
- The `repo` scope grants read and write access to every repository the account
  can reach, and any process running as your user can read the cache file.
- The OAuth App used is the public GitHub CLI app (`178c6fc778ccc68e1d6a`),
  which supports Device Flow with `repo` scope.
- GitHub OAuth tokens have no fixed lifetime, but can be revoked; a rejected
  cached token is replaced automatically.
- Never echo `$TOKEN` in logs; always redact when showing command output.
