from libreflow.recorder import tail_is_quiet

NOISE = 0.01
SPEECH = 0.2


def test_waits_for_enough_chunks_after_release():
    rms = [SPEECH] * 10 + [NOISE]  # only one quiet chunk since release
    assert not tail_is_quiet(rms, since=10, quiet_chunks=2)


def test_quiet_after_speech_ends():
    rms = [NOISE] * 3 + [SPEECH] * 10 + [NOISE, NOISE]
    assert tail_is_quiet(rms, since=13, quiet_chunks=2)


def test_still_talking_after_release():
    rms = [NOISE] * 3 + [SPEECH] * 10 + [SPEECH, SPEECH]
    assert not tail_is_quiet(rms, since=13, quiet_chunks=2)


def test_threshold_adapts_to_a_quiet_mic():
    # Same shape, ten times quieter overall (e.g. a far-away webcam mic).
    rms = [NOISE / 10] * 3 + [SPEECH / 10] * 10 + [NOISE / 10] * 2
    assert tail_is_quiet(rms, since=13, quiet_chunks=2)


def test_too_short_to_judge():
    assert not tail_is_quiet([SPEECH, NOISE, NOISE], since=1, quiet_chunks=2)
