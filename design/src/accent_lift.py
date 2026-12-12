import json
import os
import subprocess
from functools import lru_cache

import agent_marks as am


@lru_cache(maxsize=None)
def _eval(expr):
    script = (f"import {{liftOf, liftTintAmount}} from {json.dumps(os.path.join(am.COMMON, 'lift.mjs'))};"
              f"import {{COMPOSER_LIGHT, composerLightTones}} from {json.dumps(os.path.join(am.COMMON, 'composerLight.mjs'))};"
              f"process.stdout.write(JSON.stringify({expr}));")
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def lift_of(hex_):
    return _eval(f"liftOf({json.dumps(hex_)})")


def tint_amount(amount):
    return _eval(f"liftTintAmount({json.dumps(amount)})")


def light_tones(accent, theme, warm=False):
    return _eval(f"composerLightTones({json.dumps(accent)}, {json.dumps(theme)}, {json.dumps(warm)})")


def light_spec():
    return _eval("COMPOSER_LIGHT")


def light_dark(light, dark):
    return f"light-dark({light}, {dark})"

