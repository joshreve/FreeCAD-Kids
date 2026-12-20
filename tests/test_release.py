"""The release metadata: one version everywhere, and a sane package.xml."""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _release():
    spec = importlib.util.spec_from_file_location(
        "release", os.path.join(ROOT, "tools", "release.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_version_agrees():
    release = _release()
    assert len(release.versions()) == 5    # package, preference pack, pyproject, two in code
    assert None not in release.versions().values()
    assert release.version()


def test_package_metadata_is_well_formed():
    assert _release().problems(require_clean=False) == []
