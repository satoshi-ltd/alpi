from __future__ import annotations

import json
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    from alpi.speech.engine import Engine, SpeechError, decode

    root, audio, language = argv
    try:
        out = Engine(Path(root)).transcribe(decode(Path(audio)), language)
    except (SpeechError, OSError, ValueError) as e:
        print(" ".join(str(e).split()) or type(e).__name__, file=sys.stderr)
        return 1
    json.dump(out, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
