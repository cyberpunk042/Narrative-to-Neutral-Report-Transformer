"""
Does an installed package work? Run it in an environment that holds nothing else:

    python -I scripts/check_install.py README.md [v0.4.0]

It runs the Python example of the README, as written, and the command lines.
-I keeps the program files next to this script from being taken for the package.
"""

import json
import re
import subprocess
import sys
import sysconfig
from pathlib import Path


def output(*command: str) -> str:
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
    if done.returncode or done.stderr:
        sys.exit(f"{command[:3]} ended with {done.returncode}:\n{done.stdout}\n{done.stderr}")
    return done.stdout


def main(readme: str, tag: str | None = None) -> None:
    import factualreport
    import ntnrt

    installed = Path(sysconfig.get_path("purelib")).resolve()
    for package in (factualreport, ntnrt):
        assert installed in Path(package.__file__).resolve().parents, f"Not the installed one: {package.__file__}"
    assert tag in (None, f"v{ntnrt.__version__}"), f"The tag is {tag}, the package {ntnrt.__version__}"

    text = Path(readme).read_text(encoding="utf-8").split("### From Python")[1]
    example = re.search(r"```python\n(.*?)```", text, re.DOTALL)
    assert example, "The README has no Python example"
    said = output(sys.executable, "-I", "-X", "utf8", "-c", example[1])
    assert "Officer 1 grabbed Reporter's arm." in said, said

    ntnrt_command = str(Path(sysconfig.get_path("scripts")) / "ntnrt")
    assert output(ntnrt_command, "--version").strip() == f"ntnrt {ntnrt.__version__}"
    result = json.loads(output(ntnrt_command, "transform", "Maybe he hit the door.", "--format", "result"))
    assert result["record"]["versions"]["ntnrt"] == ntnrt.__version__
    # The Platform is in the same package. Without a Redis server only its help can be tried
    assert "submit" in output(str(Path(sysconfig.get_path("scripts")) / "fr"), "--help")
    print(f"ntnrt {ntnrt.__version__} works on {sys.platform}, Python {sys.version.split()[0]}")


if __name__ == "__main__":
    main(*sys.argv[1:])
