# Contributing

Issues and pull requests are welcome. For security problems, follow
[SECURITY.md](SECURITY.md) instead.

## Development

There is nothing to build or install. Run the tests with:

```bash
python3 -m unittest discover -s tests
```

## Guidelines

- Use the Python standard library only, and keep Python 3.10 working.
- Only the token may go to stdout; no part of it may go to stderr or logs.
- Tests must run offline and must not touch the real token cache.
- Update `SKILL.md` and `CHANGELOG.md` when behaviour changes.
- Keep each commit to one change.
- Never commit credentials. If you do, revoke them first; rewriting history is
  not enough.
