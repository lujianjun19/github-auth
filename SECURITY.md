# Security Policy

## Reporting a vulnerability

Please do not open a public issue. Use **Security → Report a vulnerability** on
this repository (GitHub private vulnerability reporting).

Never include a real token, device code or other credential in a report.

Only the latest commit on `main` is supported.

## Security model

- The token has the `repo` scope: read and write access to every repository the
  account can reach, including private ones.
- It is stored unencrypted in `/tmp/.github_auth_token`, mode 0600. Other users
  cannot read it; any process running as you, and root, can.
- `--workflow` requests an additional token that can also change GitHub Actions
  workflows, which run with the repository's secrets. It is cached in
  `/tmp/.github_auth_token_workflow`; revoke it once you are done.
- Between `--start` and `--wait`, a `.pending` file holds the device code.
  Whoever reads it can collect the token once you authorize.
- Authorization uses the public OAuth client ID of GitHub CLI, so GitHub shows
  the request as coming from **GitHub CLI**, not from this skill. A client ID is
  not a secret. Only enter a device code that you started yourself.
- The git example in `SKILL.md` passes the token in the environment, which git
  hooks of that repository inherit. Do not use it in a repository whose hooks
  you do not trust.

## If a token may have leaked

Run `python3 scripts/get_token.py --revoke`. If the cache is already gone,
revoke **GitHub CLI** under
[Settings → Applications](https://github.com/settings/applications); this also
signs out GitHub CLI itself.
