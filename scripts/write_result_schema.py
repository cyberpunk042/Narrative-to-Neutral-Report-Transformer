"""Write the JSON Schema file of the result format. See factualreport/result.py for the rules."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from factualreport.result import SCHEMA_FILE, schema  # noqa: E402

if __name__ == "__main__":
    SCHEMA_FILE.write_text(json.dumps(schema(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(SCHEMA_FILE)
