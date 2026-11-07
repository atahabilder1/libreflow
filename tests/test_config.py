import pytest

from libreflow.config import Config, ConfigError, Hotkey, from_dict, load


def test_defaults_when_file_missing(tmp_path):
    cfg = load(tmp_path / "nope.toml")
    assert cfg == Config()
    assert [h.key for h in cfg.hotkeys] == ["caps_lock"]


def test_sections_map_to_fields():
    cfg = from_dict({
        "model": {"name": "small", "device": "cpu"},
        "typing": {"delay_ms": 5, "auto_space": False},
        "vocabulary": {"words": ["LibreFlow", "Tahabilder"]},
    })
    assert cfg.model == "small"
    assert cfg.device == "cpu"
    assert cfg.typing_delay_ms == 5
    assert cfg.auto_space is False
    assert cfg.vocabulary == ["LibreFlow", "Tahabilder"]


def test_multiple_hotkeys():
    cfg = from_dict({"hotkey": [
        {"key": "caps_lock", "language": "en"},
        {"key": "left_alt", "language": "bn", "hold": 0.5},
    ]})
    assert [(h.keycode, h.language) for h in cfg.hotkeys] == [(66, "en"), (64, "bn")]


def test_raw_keycode():
    assert Hotkey(key="191").keycode == 191


@pytest.mark.parametrize("data, msg", [
    ({"modle": {}}, "unknown section"),
    ({"model": {"size": "small"}}, "unknown option"),
    ({"model": {"device": "tpu"}}, "device"),
    ({"hotkey": [{"key": "space"}]}, "unknown hotkey"),
    ({"hotkey": [{"key": "caps_lock", "lang": "en"}]}, "bad [[hotkey]]"),
    ({"hotkey": []}, "at least one"),
    ({"hotkey": [{"key": "caps_lock"}, {"key": "66"}]}, "more than one"),
])
def test_invalid_config(data, msg):
    with pytest.raises(ConfigError, match=msg.replace("[", r"\[")):
        from_dict(data)


def test_empty_microphone_means_default():
    assert from_dict({"audio": {"microphone": ""}}).microphone is None


def test_example_config_is_valid():
    from pathlib import Path

    example = Path(__file__).parent.parent / "config.example.toml"
    cfg = load(example)
    assert cfg.hotkeys[0].key == "caps_lock"


def test_to_toml_round_trips(tmp_path):
    from libreflow.config import save

    cfg = from_dict({
        "model": {"name": "large-v3-turbo"},
        "audio": {"microphone": 3},
        "vocabulary": {"words": ['Say "hi"', "C:\\path"]},
        "hotkey": [{"key": "caps_lock", "language": "en"},
                   {"key": "left_alt", "language": "bn", "hold": 0.5}],
    })
    path = save(cfg, tmp_path / "config.toml")
    assert load(path) == cfg

    cfg.model = "small"
    save(cfg, path)
    assert (tmp_path / "config.toml.bak").exists()
    assert load(path).model == "small"
