"""Write the JSON Schema files of the result and of the details. See factualreport/result.py for the rules."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from factualreport import details, result  # noqa: E402

if __name__ == "__main__":
    for part in (result, details):
        content = json.dumps(part.schema(), indent=2, ensure_ascii=False) + "\n"
        part.SCHEMA_FILE.write_text(content, encoding="utf-8", newline="\n")
        print(part.SCHEMA_FILE)
