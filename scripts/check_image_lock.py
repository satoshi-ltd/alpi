import re
import sys
from importlib.metadata import PackageNotFoundError, version

try:
    from packaging.markers import Marker
except ImportError:
    from pip._vendor.packaging.markers import Marker

LINE = re.compile(r"^([A-Za-z0-9_.-]+)==([^\s;\\]+)\s*(?:;\s*(.+?))?\s*\\?$")


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def mismatches(locked_text: str, installed=version) -> list[str]:
    found = []
    for raw in locked_text.splitlines():
        line = raw.strip()
        match = LINE.match(line)
        if not match:
            if line[:1].isalnum():
                found.append(f"unreadable requirement: {line}")
            continue
        name, wanted, marker = match.groups()
        if marker and not Marker(marker).evaluate():
            continue
        try:
            got = installed(name)
        except PackageNotFoundError:
            found.append(f"{norm(name)}: locked {wanted}, not installed")
            continue
        if got != wanted:
            found.append(f"{norm(name)}: locked {wanted}, installed {got}")
    return found


def main(path: str) -> int:
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if not any(LINE.match(line.strip()) for line in text.splitlines()):
        print(f"{path}: no pinned requirement found", file=sys.stderr)
        return 2
    found = mismatches(text)
    for line in found:
        print(line, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
