# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added

- Import of the `github-auth` skill.
- `--revoke` to revoke the cached token on GitHub.
- `--start` and `--wait` to authorize in two steps, for agents that cannot
  show output from a running command.
- `--workflow` for a separately cached token that can push workflow files.
- Offline unit tests and repository documentation.

### Changed

- `SKILL.md` no longer assumes an agent-specific install path.
- The cache file is now `/tmp/.github_auth_token`.
- Unknown options are now an error instead of printing the token.
- A cached token that GitHub rejects triggers Device Flow again.
- The git example supplies the token through a temporary credential helper.

### Security

- The token cache is written atomically and only trusted if it is a private
  regular file owned by the current user.
- Token fragments are no longer printed.
- The token is kept out of command lines and is not forwarded on redirects.
