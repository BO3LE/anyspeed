"""``python -m studio``: start the Studio on 127.0.0.1 (default port 8100), or look after its data.

    python -m studio                     start the service
    python -m studio personas            list every persona folder and what each still needs
    python -m studio personas new ID --name NAME --style STYLE --voice-brief BRIEF
                                         add a character: writes persona.json and voice.json
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys

# One BLAS thread: the Studio's arrays are small, and the laptop may be busy with other work.
for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")

from anyspeed_contracts import ContractError  # noqa: E402

from .config import BIND_HOST, Settings  # noqa: E402


def serve() -> int:
    import uvicorn

    from .app import create_app

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)       # no request lines for calls to the provider
    settings = Settings.load()
    uvicorn.run(create_app(settings), host=BIND_HOST, port=settings.port, log_level="info")
    return 0


def personas_list(args: argparse.Namespace) -> int:
    from .personas import describe

    report = describe(Settings.load().personas_dir)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"personas in {report['root']}")
        for p in report["personas"]:
            ready = [label for label, ok in (("voice.json", p["voice_json"]), ("local voice", p["local_dsp"]),
                                             ("ElevenLabs voice", p["elevenlabs_voice"]), ("avatar", p["avatar"])) if ok]
            print(f"  {p['order']:>2}  {p['id']:<12} {p['name']:<12} ready: {', '.join(ready) or 'nothing'}")
            if p["design_attempt_credits"] and not p["elevenlabs_voice"]:
                print(f"        one voice-design attempt costs {p['design_attempt_credits']} credits (the characters of its preview text)")
            for item in p["todo"]:
                print(f"        to do: {item}")
        for s in report["skipped"]:
            print(f"  skipped {s['folder']}: {s['reason']}")
        for note in report["notes"]:
            print(f"  note: {note}")
    return 1 if report["skipped"] else 0


def personas_new(args: argparse.Namespace) -> int:
    from .personas import create_persona

    root = Settings.load().personas_dir
    try:
        folder = create_persona(root, args.id, name=args.name, style=args.style, voice_brief=args.voice_brief, order=args.order,
                                formant_ratio=args.formant_ratio, tilt_db_per_octave=args.tilt, preview_language=args.language)
    except (ContractError, ValueError) as exc:
        print(f"not created: {exc}", file=sys.stderr)
        return 2
    print(f"created {folder}")
    print("  The persona must be an original, fictional character: no real person's name, voice or likeness.")
    print("  It can sing now with the local and mock providers. Still to do, by hand:")
    print("    - voice.json: tune local-dsp (formant_ratio, tilt_db_per_octave); write the voice-design prompt and preview text")
    print("    - an ElevenLabs voice needs a free voice slot; paste its id into voice.json when it exists")
    print("    - the avatar (avatar.json and the model) belongs to the web app's side")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m studio", description="The AnySpeed Studio service (local only).")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("serve", help="start the service (the default)")
    personas = commands.add_parser("personas", help="list the persona folders, or add one")
    personas.add_argument("--json", action="store_true", help="print the report as JSON")
    personas.set_defaults(run=personas_list)
    actions = personas.add_subparsers(dest="action")
    new = actions.add_parser("new", help="add a character")
    new.add_argument("id", help="lower-case slug; becomes the folder name")
    new.add_argument("--name", required=True)
    new.add_argument("--style", required=True, help="musical style, a few words")
    new.add_argument("--voice-brief", required=True, help="the voice in a few words, e.g. 'soft, breathy female'")
    new.add_argument("--order", type=int, default=None, help="position in lists (default: after the last one)")
    new.add_argument("--formant-ratio", type=float, default=1.0, help="local timbre: below 1 darker, above 1 brighter")
    new.add_argument("--tilt", type=float, default=0.0, help="local timbre: spectral tilt in dB per octave")
    new.add_argument("--language", default="en", help="language of the voice-design preview text")
    new.set_defaults(run=personas_new)
    args = parser.parse_args(argv)
    if args.command in (None, "serve"):
        return serve()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
