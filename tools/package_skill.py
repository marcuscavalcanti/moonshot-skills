"""Build a reproducible portable skill ZIP from committed, allowlisted files only."""

import hashlib
import json
from pathlib import Path
import subprocess
import zipfile
import re

ROOT = Path(__file__).resolve().parent.parent
PREFIX = "skills/agent-flow-metrics/"


def main():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT)

    def committed(name):
        return git("show", "HEAD:" + name)

    meta = json.loads(committed(".claude-plugin/plugin.json"))
    version = meta["version"]
    if json.loads(committed(".codex-plugin/plugin.json"))["version"] != version:
        raise SystemExit("Plugin versions disagree")
    common = committed(PREFIX + "scripts/common.py").decode()
    if f'VERSION = "{version}"' not in common:
        raise SystemExit("Engine version disagrees")
    files = (
        git("ls-tree", "-r", "--name-only", "HEAD", "--", PREFIX).decode().splitlines()
    )
    target = ROOT / "dist"
    target.mkdir(exist_ok=True)
    output = target / f"agent-flow-metrics-v{version}.zip"
    allowed = r"(SKILL\.md|LICENSE\.txt|agents/openai\.yaml|scripts/[\w-]+\.py|examples/[\w-]+\.(?:csv|jsonl|json|txt)|references/[\w-]+\.md|assets/kit-design/[\w.-]+\.(?:svg|md|html|css|mjs))"
    with zipfile.ZipFile(output, "w") as archive:
        for name in sorted(files):
            rel = name.removeprefix(PREFIX)
            if not re.fullmatch(allowed, rel):
                raise SystemExit("Unrecognized package member: " + rel)
            entry = zipfile.ZipInfo("agent-flow-metrics/" + rel)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, committed(name))
    with zipfile.ZipFile(output) as archive:
        names = archive.namelist()
        if archive.testzip() or any(
            "agent-flow-metrics/" + rel not in names
            for rel in (
                "SKILL.md",
                "LICENSE.txt",
                "scripts/flow.py",
                "assets/kit-design/modelo.html",
                "assets/kit-design/conferir.mjs",
            )
        ):
            raise SystemExit("Invalid package")
    checksum = hashlib.sha256(output.read_bytes()).hexdigest()
    (target / "SHA256SUMS").write_text(f"{checksum}  {output.name}\n", encoding="ascii")
    print(output.name, checksum)


if __name__ == "__main__":
    main()
