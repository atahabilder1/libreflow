# Contributing

Bug reports and pull requests are welcome.

When reporting a transcription or typing problem, please include your distro,
desktop environment, GPU (or "CPU"), the model from your config, and the
relevant part of `libreflow -v` output.

## Development setup

```sh
python3 -m venv --system-site-packages .venv
. .venv/bin/activate
pip install -e '.[dev]'

ruff check .
pytest
```

Stop the background service while running a dev copy, or both will type:
`systemctl --user stop libreflow`.

The tests cover the logic that doesn't need a mic or display (config,
silence detection, prompts, spacing). Changes to the hotkey state machine
in `app.py` need a manual test: tap vs. hold, Alt+Tab during the hold,
releasing mid-word, and re-pressing during the release tail.
