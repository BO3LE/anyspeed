"""Finding the singing in a preview (studio.singing). Only made-up signals: nothing is separated here."""
import numpy as np

from studio import audio, singing


def tone(seconds: float, level: float, hz: float = 220.0) -> np.ndarray:
    t = np.arange(int(seconds * audio.SR)) / audio.SR
    return (level * np.sin(2 * np.pi * hz * t)).astype(np.float32)


def test_the_window_is_put_where_the_singing_is():
    vocals = np.concatenate([np.zeros(10 * audio.SR, np.float32), tone(15, 0.2), np.zeros(5 * audio.SR, np.float32)])
    found = singing.best_window(vocals, vocals + tone(30, 0.2, 90.0))
    assert found["start_s"] == 10.0 and found["sung"] == 1.0 and 0.45 < found["share"] < 0.55


def test_what_leaks_into_the_vocal_of_an_instrumental_is_not_singing():
    music = tone(30, 0.5, 90.0)
    assert singing.best_window(0.05 * music, music)["sung"] == 0.0
    assert singing.best_window(np.zeros_like(music), music) == {"start_s": 0.0, "sung": 0.0, "share": 0.0}


def test_short_and_empty_recordings_are_one_window():
    assert singing.best_window(tone(4, 0.2), tone(4, 0.2)) == {"start_s": 0.0, "sung": 1.0, "share": 1.0}
    assert singing.best_window(np.zeros(0), np.zeros(0)) == {"start_s": 0.0, "sung": 0.0, "share": 0.0}


def test_the_table_survives_a_round_trip_and_a_bad_file_only_hides_the_hint(tmp_path):
    path = tmp_path / "singing.json"
    assert singing.read_table(path) == {}
    rows = {"000134": {"start_s": 6.5, "sung": 0.9, "share": 0.4}}
    singing.write_table(rows, path)
    assert singing.read_table(path) == rows
    path.write_text("not json")
    assert singing.read_table(path) == {}
