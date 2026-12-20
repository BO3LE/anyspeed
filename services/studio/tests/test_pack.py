"""Demo packs: what goes in, what stays out, and that an existing folder is never damaged."""
import json
from pathlib import Path

import pytest

from anyspeed_contracts import ELEVENLABS_ATTRIBUTION, Performance
from studio.pack import INDEX_SCHEMA, PackError, build_pack, main


def make(folder: Path, performance_id: str, *, persona: str = "layan", maqam: str | None = None, origin: str = "local", provider: str = "local-dsp",
         kind: str = "library", title: str = "Street Music", track_id: str | None = "000134", start_s: float = 10.0,
         created_at: str = "2026-12-20T09:00:00Z", files: tuple[str, ...] = ("audio.mp3", "visemes.json", "expression.json", "pitch.json"), **over) -> Path:
    """A finished performance as the Studio writes it."""
    target = folder / performance_id
    target.mkdir(parents=True)
    manifest = {
        "schema": "anyspeed.performance/1", "id": performance_id, "persona_id": persona, "maqam_id": maqam,
        "source": {"kind": kind, "title": title, "artist": "AWOL", "license": "CC BY-NC-SA 3.0", "license_url": "https://creativecommons.org/licenses/by-nc-sa/3.0/",
                   "track_id": track_id if kind == "library" else None, "start_s": start_s, "duration_s": 12.0},
        "audio_url": "audio.mp3", "audio_mime": "audio/mpeg", "duration_s": 12.0, "visemes_url": "visemes.json", "expression_url": "expression.json",
        "pitch_url": "pitch.json", "origin": origin, "provider": provider, "credits_estimated": 0, "credits_charged": 0,
        "attribution": ELEVENLABS_ATTRIBUTION if provider == "elevenlabs" else None, "created_at": created_at, **over,
    }
    (target / "performance.json").write_text(json.dumps(manifest), encoding="utf-8")
    for name in files:
        (target / name).write_bytes(b"x" * 100)
    return target


def read_index(out: Path) -> list[str]:
    data = json.loads((out / "index.json").read_text(encoding="utf-8"))
    assert data["schema"] == INDEX_SCHEMA
    return data["performances"]


def test_a_pack_holds_each_performance_with_only_the_files_the_stage_reads(tmp_path):
    source, out = tmp_path / "performances", tmp_path / "pack"
    make(source, "aaaa1111", maqam="bayati", warnings=["Tonic detected as 197.4 Hz."])
    report = build_pack(source, out)
    [listed] = read_index(out)
    folder = out / Path(listed).parent
    assert sorted(p.name for p in folder.iterdir()) == ["audio.mp3", "expression.json", "performance.json", "visemes.json"]
    manifest = json.loads((folder / "performance.json").read_text(encoding="utf-8"))
    assert manifest["pitch_url"] is None                           # the file was not copied, so the manifest does not name it
    assert manifest["warnings"] == ["Tonic detected as 197.4 Hz."]
    Performance.from_dict(manifest)                                # still a valid contract manifest
    assert folder.name == "layan-000134-bayati-aaaa1111"
    assert report.included[0]["bytes"] == sum(p.stat().st_size for p in folder.iterdir())
    assert report.total_bytes == report.included[0]["bytes"]


def test_the_index_is_ordered_by_persona_then_song_then_maqam(tmp_path):
    source, out = tmp_path / "performances", tmp_path / "pack"
    make(source, "p1", persona="nova", title="B")
    make(source, "p2", persona="rashed", maqam="saba", title="A")
    make(source, "p3", persona="rashed", maqam=None, title="A")
    make(source, "p4", persona="rashed", maqam="nahawand", title="A")
    make(source, "p5", persona="mariam", title="A")                # a persona added later comes after the built-in four
    make(source, "p6", persona="layan", title="Z")
    build_pack(source, out)
    assert [Path(item).parent.name.rsplit("-", 1)[1] for item in read_index(out)] == ["p3", "p4", "p2", "p6", "p1", "p5"]


def test_mock_results_and_test_tones_stay_out_unless_asked_for(tmp_path):
    source, out = tmp_path / "performances", tmp_path / "pack"
    make(source, "real1")
    make(source, "mock1", origin="mock", provider="mock")
    make(source, "tone1", kind="sample", title="Studio test tone")
    report = build_pack(source, out)
    assert [item["id"] for item in report.included] == ["real1"]
    reasons = {item["id"]: item["reason"] for item in report.skipped}
    assert "mock" in reasons["mock1"] and "test tone" in reasons["tone1"]

    report = build_pack(source, out, origins=("local", "mock"), with_samples=True)
    assert sorted(item["id"] for item in report.included) == ["mock1", "real1", "tone1"]


def test_a_local_result_labelled_as_a_conversion_never_gets_in(tmp_path):
    source, out = tmp_path / "performances", tmp_path / "pack"
    make(source, "honest")
    make(source, "lying", origin="live", provider="local-dsp")
    make(source, "nocredit", origin="cached", provider="elevenlabs", attribution=None)
    report = build_pack(source, out)
    assert [item["id"] for item in report.included] == ["honest"]
    assert {item["id"] for item in report.skipped} == {"lying", "nocredit"}
    assert all("not acceptable" in item["reason"] for item in report.skipped)


def test_a_converted_performance_keeps_its_attribution(tmp_path):
    source, out = tmp_path / "performances", tmp_path / "pack"
    make(source, "conv", origin="cached", provider="elevenlabs")
    build_pack(source, out)
    manifest = json.loads((out / read_index(out)[0]).read_text(encoding="utf-8"))
    assert manifest["attribution"] == ELEVENLABS_ATTRIBUTION and manifest["origin"] == "cached"


def test_an_unfinished_or_damaged_performance_is_left_out_with_the_reason(tmp_path):
    source, out = tmp_path / "performances", tmp_path / "pack"
    make(source, "good")
    make(source, "noaudio", files=("visemes.json", "expression.json"))
    (source / "empty").mkdir()
    make(source, "odd", audio_url="../../secrets.wav")
    report = build_pack(source, out)
    assert [item["id"] for item in report.included] == ["good"]
    reasons = {item["id"]: item["reason"] for item in report.skipped}
    assert "audio.mp3 is missing" in reasons["noaudio"]
    assert "no such finished performance" in reasons["empty"]
    assert "not a plain file name" in reasons["odd"]


def test_chosen_ids_are_all_or_nothing(tmp_path):
    source, out = tmp_path / "performances", tmp_path / "pack"
    make(source, "one")
    make(source, "two", maqam="hijaz")
    make(source, "mock1", origin="mock", provider="mock")
    report = build_pack(source, out, ids=["two", "one", "two"])
    assert sorted(item["id"] for item in report.included) == ["one", "two"]
    with pytest.raises(PackError, match="mock1"):
        build_pack(source, tmp_path / "other", ids=["one", "mock1"])
    assert not (tmp_path / "other").exists()
    with pytest.raises(PackError, match="missing-id"):
        build_pack(source, tmp_path / "other", ids=["missing-id"])
    with pytest.raises(PackError, match="not a performance id"):
        build_pack(source, tmp_path / "other", ids=["../one"])


def test_nothing_to_pack_is_an_error_and_writes_nothing(tmp_path):
    source, out = tmp_path / "performances", tmp_path / "pack"
    make(source, "mock1", origin="mock", provider="mock")
    with pytest.raises(PackError, match="nothing to pack"):
        build_pack(source, out)
    assert not out.exists()
    with pytest.raises(PackError, match="nothing to pack"):
        build_pack(tmp_path / "no-such-folder", out)


def test_rebuilding_replaces_the_old_pack_and_nothing_else(tmp_path):
    source, out = tmp_path / "performances", tmp_path / "pack"
    make(source, "one")
    make(source, "two", maqam="hijaz")
    build_pack(source, out)
    first = set(p.name for p in out.iterdir())
    build_pack(source, out, ids=["two"])
    assert set(p.name for p in out.iterdir()) == {"index.json", "layan-000134-hijaz-two"}
    assert "layan-000134-as-sung-one" in first


def test_a_folder_holding_anything_else_is_refused_and_left_untouched(tmp_path):
    source = tmp_path / "performances"
    make(source, "one")
    # Somebody's folder with their own files in it.
    theirs = tmp_path / "theirs"
    theirs.mkdir()
    (theirs / "thesis.docx").write_bytes(b"important")
    with pytest.raises(PackError, match="not a pack made by this tool"):
        build_pack(source, theirs)
    assert (theirs / "thesis.docx").read_bytes() == b"important"

    # A real pack into which someone has put a file of their own.
    out = tmp_path / "pack"
    build_pack(source, out)
    (out / "notes.txt").write_text("keep me")
    before = sorted(p.name for p in out.iterdir())
    with pytest.raises(PackError, match="notes.txt"):
        build_pack(source, out)
    assert sorted(p.name for p in out.iterdir()) == before and (out / "notes.txt").read_text() == "keep me"

    with pytest.raises(PackError, match="not a folder"):
        build_pack(source, theirs / "thesis.docx")


def test_the_command_line_reports_what_it_did(tmp_path, capsys):
    source, out = tmp_path / "performances", tmp_path / "pack"
    make(source, "one")
    make(source, "mock1", origin="mock", provider="mock")
    assert main(["--from", str(source), "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "1 performances" in printed and "left out mock1" in printed and "[local]" in printed
    assert main(["--from", str(source), "--out", str(tmp_path / "x"), "--id", "mock1"]) == 1
    assert "No pack was written" in capsys.readouterr().err
    assert main(["--from", str(source), "--out", str(out), "--origin", "mock", "--with-pitch"]) == 0
    folder = out / Path(read_index(out)[0]).parent
    assert (folder / "pitch.json").is_file()
    assert json.loads((folder / "performance.json").read_text())["pitch_url"] == "pitch.json"


def test_without_a_source_the_command_reads_the_studios_own_performances(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path / "var"))
    make(tmp_path / "var" / "performances", "one")
    assert main(["--out", str(tmp_path / "pack")]) == 0
    assert "1 performances" in capsys.readouterr().out
    assert len(read_index(tmp_path / "pack")) == 1


# ---------------------------------------------------------------- contract 1.2: the original excerpt

WITH_ORIGINAL = ("audio.mp3", "visemes.json", "expression.json", "pitch.json", "original.mp3")


def test_the_original_excerpt_travels_with_its_performance(tmp_path):
    source, out = tmp_path / "performances", tmp_path / "pack"
    make(source, "aaaa1111", original_url="original.mp3", files=WITH_ORIGINAL)
    (source / "aaaa1111" / "original.mp3").write_bytes(b"the song as it was")
    report = build_pack(source, out)
    folder = out / Path(read_index(out)[0]).parent
    assert sorted(p.name for p in folder.iterdir()) == ["audio.mp3", "expression.json", "original.mp3", "performance.json", "visemes.json"]
    assert (folder / "original.mp3").read_bytes() == b"the song as it was"
    manifest = json.loads((folder / "performance.json").read_text(encoding="utf-8"))
    assert manifest["original_url"] == "original.mp3" and Performance.from_dict(manifest).original_url == "original.mp3"
    assert report.included[0]["original"] is True
    assert report.included[0]["bytes"] == sum(p.stat().st_size for p in folder.iterdir())


def test_a_performance_without_an_original_is_packed_with_none(tmp_path):
    source, out = tmp_path / "performances", tmp_path / "pack"
    make(source, "older")                                           # written before 1.2: no original_url at all
    make(source, "lost", persona="nova", original_url="original.mp3")      # names one, but the file has gone
    report = build_pack(source, out)
    assert sorted(item["id"] for item in report.included) == ["lost", "older"] and not report.skipped
    for listed in read_index(out):
        folder = out / Path(listed).parent
        assert json.loads((folder / "performance.json").read_text(encoding="utf-8"))["original_url"] is None
        assert not list(folder.glob("original.*"))
    assert [item["original"] for item in report.included] == [False, False]


def test_an_original_that_is_not_a_plain_file_name_is_refused(tmp_path, capsys):
    source, out = tmp_path / "performances", tmp_path / "pack"
    make(source, "good", original_url="original.mp3", files=WITH_ORIGINAL)
    (tmp_path / "secret.mp3").write_bytes(b"not part of any performance")
    make(source, "sly", original_url="../../secret.mp3")
    make(source, "away", original_url="https://example.com/original.mp3")
    report = build_pack(source, out)
    assert [item["id"] for item in report.included] == ["good"]
    assert all("not a plain file name" in item["reason"] for item in report.skipped) and len(report.skipped) == 2
    assert not list(out.rglob("secret.mp3"))
    assert main(["--from", str(source), "--out", str(out), "--id", "good"]) == 0
    assert "(no original to compare)" not in capsys.readouterr().out
