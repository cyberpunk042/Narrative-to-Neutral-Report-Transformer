"""Pipeline versioning (B6): versions live side by side, the record names one.

Design: docs/future/MultiOutputMode.md — V1 today, a version 2 only when a
fundamental flaw justifies rerouting parts of the pipeline to it. A version is
not a package version; it names a whole set of pipelines.
"""

import pytest

from factualreport import Engine, Options
from ntnrt.pipelines import (
    CURRENT_PIPELINE_VERSION,
    PIPELINE_VERSIONS,
    pipeline_for,
)

TEXT = "Officer Smith brutally grabbed my arm."


@pytest.fixture(scope="module")
def engine():
    return Engine()


class TestRegistry:
    def test_only_version_one_exists_today(self):
        assert PIPELINE_VERSIONS == ("1",)
        assert CURRENT_PIPELINE_VERSION == "1"

    def test_every_pipeline_belongs_to_a_version(self):
        from ntnrt.pipelines import PIPELINE_VERSION_OF, PIPELINES

        assert set(PIPELINE_VERSION_OF) == set(PIPELINES)
        assert all(v in PIPELINE_VERSIONS for v in PIPELINE_VERSION_OF.values())

    def test_pipeline_for_returns_the_named_pipeline(self):
        assert pipeline_for("1", "default").id == "default"
        assert pipeline_for("1", "raw").id == "raw"

    def test_an_unknown_version_is_refused(self):
        with pytest.raises(KeyError):
            pipeline_for("2", "default")

    def test_a_missing_pipeline_in_a_version_is_refused(self):
        # No version 2 exists, so no pipeline can be named in it
        with pytest.raises(KeyError):
            pipeline_for("1", "nonexistent")


class TestOptions:
    def test_the_default_version_is_one(self):
        assert Options().pipeline_version == "1"

    def test_an_unknown_version_is_an_error(self):
        with pytest.raises(ValueError, match="pipeline_version"):
            Options(pipeline_version="99")

    def test_the_version_is_an_option_of_the_request(self):
        options = Options(pipeline_version="1", mode="report")
        assert options.pipeline_version == "1"


class TestRecord:
    def test_the_record_names_the_pipeline_version(self, engine):
        record = engine.run(TEXT).record
        assert record.versions["pipeline"] == "1"

    def test_the_version_travels_through_asdict(self, engine):
        import json

        record = engine.run(TEXT).record
        data = record.as_dict()
        assert json.loads(json.dumps(data))["versions"]["pipeline"] == "1"


class TestEngine:
    def test_the_same_version_gives_the_same_report(self, engine):
        one = engine.run(TEXT, Options(pipeline_version="1"))
        two = engine.run(TEXT, Options(pipeline_version="1"))
        assert one.text == two.text
        assert one.record.versions["pipeline"] == two.record.versions["pipeline"] == "1"

    def test_an_unknown_version_is_refused_by_the_engine(self, engine):
        with pytest.raises(ValueError, match="pipeline_version"):
            engine.run(TEXT, Options(pipeline_version="99"))

    def test_every_mode_works_on_version_one(self, engine):
        for mode in ("report", "structured", "raw"):
            report = engine.run(TEXT, Options(mode=mode, pipeline_version="1"))
            assert report.status in ("success", "partial"), mode
            assert report.record.versions["pipeline"] == "1"

    def test_the_steps_match_the_version_one_pipeline(self, engine):
        from ntnrt.pipelines import PIPELINES

        report = engine.run(TEXT, Options(mode="report", pipeline_version="1"))
        assert report.record.steps == [step.__name__ for step in PIPELINES["default"].passes]
