# github-auth

An agent skill that gets a session-cached GitHub OAuth token through Device
Flow. See [SKILL.md](SKILL.md) for usage.

## Requirements

- Linux or macOS (including WSL)
- Python 3.10 or later, no extra packages
- `git` and `curl` for the examples in `SKILL.md`

## Install

Clone this repository, then link it into the skills directory your agent reads.
Many agents read `~/.agents/skills/`:

```bash
mkdir -p ~/.agents/skills
ln -s "$(pwd)" ~/.agents/skills/github-auth
```

For an agent with its own skills directory, link it there instead. The skill
does not depend on where it is installed.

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
