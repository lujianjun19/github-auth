# github-auth

An agent skill that gets a session-cached GitHub OAuth token through Device
Flow. See [SKILL.md](SKILL.md) for usage.

## Install

`SKILL.md` refers to the script as
`~/.pi/agent/skills/github-auth/scripts/get_token.py`, so link this repository
to that directory (move any existing copy out of `skills/` first):

```bash
ln -s "$(pwd)" ~/.pi/agent/skills/github-auth
```

## Layout

- `SKILL.md`: skill description and instructions
- `scripts/get_token.py`: Device Flow and token cache (Python 3, stdlib only)
