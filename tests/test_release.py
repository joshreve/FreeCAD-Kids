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
    assert len(release.versions()) == 3          # package, preference pack, pyproject
    assert release.version()


def test_package_metadata_is_well_formed_apart_from_the_repository_url():
    found = _release().problems(require_clean=False)
    assert all(release_problem.endswith("(the repository URL)") for release_problem in found)
