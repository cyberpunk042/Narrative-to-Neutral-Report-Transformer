# Changelog

What changed for people and programs that use NTNRT. The layout follows [Keep a Changelog](https://keepachangelog.com/).

Two numbers matter:

- **The version** below, of the whole package. Under 1.0 anything may change, because the reports are pre-alpha.
- **The result format** (`format_version` in the JSON). Within 1.x, saved results stay readable: see [`factualreport/result.py`](factualreport/result.py).

## [0.4.0] - 2026-12-24

The first release. **Pre-alpha: a person must compare every report with the original narrative.** In our tests about 1 act in 3 is missing from the events, and about 1 accusation in 4 passes as fact.

### Added

- **`factualreport`, the Engine for other programs:** `Engine().run(text, Options(…))` gives a report, its data and a record of how it was made.
- **A stable result format** with a JSON Schema, now 1.2: `report.to_json()` or `--format result`.
- **Input checks.** Another language, an empty text or more than 100,000 characters is refused, with the reason. A single foreign sentence is listed as not analyzed.
- **`certainty`.** Each item can say how the narrator put it ("maybe", "I think", "she said"), and the report has the section SAID WITH A RESERVATION.
- **Rules of your own** for another field, checked when they are loaded: `load_adapter("housing.yaml")`.
- **Clean report:** replaces the names and numbers it finds.
- **AI review**, off unless asked for.

### Changed

- **One command installs everything**, the English language model included.
- **`Engine()` fails at once** if the language model is missing. Before, every report came back as an `error`.
- **Silent when used from another program.** Set `NTNRT_LOG_LEVEL=info`, or call `ntnrt.core.logging.configure_logging("info")`, to get the log back.
- The Engine has no version number of its own any more. `versions.engine` in a record is the package version.

### Known limits

- English only. The language check lets about 2 in 100 foreign texts pass, nearly always with a warning.
- The clean report misses some names.
- No real AI model has been tested with the review; only its checks have.
