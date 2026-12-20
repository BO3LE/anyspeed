"""The read-only account check: what it prints, what it sends, and that it never shows the key."""
from __future__ import annotations

from studio import account

from .conftest import FAKE_KEY, live


def test_without_a_key_nothing_is_sent(settings, fake, capsys):
    assert account.main([], settings=settings) == 2
    assert "No key yet" in capsys.readouterr().out
    assert fake.requests == []


def test_it_reads_the_plan_and_the_personas_and_only_sends_gets(settings, fake, capsys):
    code = account.main([], settings=live(settings, fake))
    printed = capsys.readouterr().out
    assert code == 0
    assert "plan: free" in printed and "Free plan with no paid billing" in printed
    assert "could not be listed" in printed                      # the stand-in server has no voice list
    assert "rashed   voice-rashed-test (not checked against the account)" in printed
    assert "layan    no voice id yet" in printed
    assert FAKE_KEY not in printed
    assert fake.requests and all(method == "GET" for method, _ in fake.requests)


def test_a_listed_voice_is_matched_to_its_persona(settings, fake, capsys, monkeypatch):
    voices = [{"voice_id": "voice-rashed-test", "name": "Deep", "category": "generated", "labels": {"gender": "male"}},
              {"voice_id": "other", "name": "Someone", "category": "premade", "labels": {}}]
    monkeypatch.setattr(account, "_voices", lambda client: voices)
    assert account.main([], settings=live(settings, fake)) == 0
    printed = capsys.readouterr().out
    assert "2 in the account" in printed and "voice-rashed-test (in the account)" in printed
    assert "nova     voice-nova-test (NOT in the account)" in printed


def test_a_paid_plan_is_reported_as_not_usable(settings, fake, capsys):
    fake.subscription_response = {"tier": "creator"}
    assert account.main([], settings=live(settings, fake)) == 1
    assert "Not usable for live conversion" in capsys.readouterr().out


def test_another_host_is_refused_before_anything_is_sent(settings, fake, capsys):
    import dataclasses
    wrong = dataclasses.replace(live(settings, fake), elevenlabs_base_url="https://example.com")
    assert account.main([], settings=wrong) == 2
    assert "Nothing was sent" in capsys.readouterr().out and fake.requests == []
