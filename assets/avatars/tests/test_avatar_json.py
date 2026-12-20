"""The bundle of personas the website reads is made from the folders under personas/, whatever they are."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import write_avatar_json as script  # noqa: E402


def persona(repo: pathlib.Path, persona_id: str, order: float, avatar: dict | None = None, **change) -> pathlib.Path:
    folder = repo / "personas" / persona_id
    folder.mkdir(parents=True)
    data = {"schema": "anyspeed.persona/1", "id": persona_id, "name": persona_id.title(), "style": "Test", "voice_brief": "made up", "order": order, "fictional": True}
    (folder / "persona.json").write_text(json.dumps({**data, **change}))
    if avatar is not None:
        (folder / "avatar.json").write_text(json.dumps(avatar))
    return folder


def bundle_of(wanted: dict, repo: pathlib.Path) -> list[dict]:
    return json.loads(wanted[repo / script.WEB_COPY])["personas"]


def test_the_repository_is_up_to_date():
    wanted, skipped = script.build()
    assert skipped == []
    for path, text in wanted.items():
        assert path.read_text() == text, f"{path} is out of date: run assets/avatars/write_avatar_json.py"
    assert [row["persona"]["id"] for row in bundle_of(wanted, script.REPO)][:4] == ["rashed", "layan", "zayn", "nova"]


def test_a_fifth_folder_joins_the_bundle_without_a_change_here(tmp_path):
    # "guest-five" is made up for this test; it is not one of AVATARS and brings its own avatar.json.
    own = {"schema": "anyspeed.persona.avatar/1", "persona_id": "guest-five", "model_url": "/models/personas/guest-five.glb", "poster_url": None}
    persona(tmp_path, "zayn", 3)
    guest = persona(tmp_path, "guest-five", 2, avatar=own)
    persona(tmp_path, "rashed", 1)

    wanted, skipped = script.build(tmp_path)

    assert skipped == []
    rows = bundle_of(wanted, tmp_path)
    assert [row["persona"]["id"] for row in rows] == ["rashed", "guest-five", "zayn"]
    assert rows[1]["avatar"] == own                                   # copied as it is
    assert guest / "avatar.json" not in wanted                        # and never overwritten
    assert json.loads(wanted[tmp_path / "personas" / "zayn" / "avatar.json"]) == rows[2]["avatar"]
    assert rows[2]["avatar"]["model_url"] == "/models/personas/zayn.glb"
    assert rows[2]["avatar"]["poster_url"] is None                    # no poster file in this made-up repository


def test_folders_that_are_not_ready_are_left_out_and_named(tmp_path):
    persona(tmp_path, "rashed", 1)
    persona(tmp_path, "no-avatar", 5)
    persona(tmp_path, "renamed", 6, avatar={}, id="other")
    (tmp_path / "personas" / "notes").mkdir()                         # a folder without persona.json is not a persona

    wanted, skipped = script.build(tmp_path)

    assert [row["persona"]["id"] for row in bundle_of(wanted, tmp_path)] == ["rashed"]
    assert skipped == ["no-avatar: no avatar.json yet", 'renamed: persona.json is for "other"']
