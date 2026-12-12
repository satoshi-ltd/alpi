import json
import os
import subprocess
from functools import lru_cache

import agent_marks as am
import marks

SCOUT = ("arch", marks.accent_of("arch"))


@lru_cache(maxsize=None)
def quiet():
    script = f"import {{QUIET}} from {json.dumps(os.path.join(am.COMMON, 'quietMarks.mjs'))};process.stdout.write(JSON.stringify(QUIET));"
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def quiet_mark(kind, owner=None, size=72):
    spec = quiet()[kind]
    if spec["own"] and owner:
        return marks.shape_mark(owner[0], owner[1], size, spec["state"], seed="quiet-" + kind)
    return marks.twin(size, spec["state"], seed="quiet-" + kind)
