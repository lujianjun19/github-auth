# github-auth

An agent skill that gets a session-cached GitHub OAuth token through Device
Flow. See [SKILL.md](SKILL.md) for usage.

## Requirements

- Linux or macOS (including WSL)
- Python 3.10 or later, no extra packages
- `git` and `curl` for the examples in `SKILL.md`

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
- `tests/`: offline unit tests

## Test

```bash
python3 -m unittest discover -s tests
```

## Security

The token grants `repo` access and is cached unencrypted in `/tmp`. Read
[SECURITY.md](SECURITY.md) before using it.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md).

## License

[MIT](LICENSE)
