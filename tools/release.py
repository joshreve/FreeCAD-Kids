"""Release helper for freecad-kids. Plain Python: no FreeCAD needed.

    python tools/release.py check          # ready to release? (exit 1 if not)
    python tools/release.py bump 0.2.0     # set the version and today's date
    python tools/release.py zip            # dist/freecad-kids-<version>.zip

The version lives in five places that must agree: package.xml (the package
and its preference pack, which the Addon Manager reads), pyproject.toml,
``freecad.kids.__version__`` and ``freecad.kids.doc.APP_VERSION`` (stamped
into every kids file's Meta).
``zip`` packs the committed tree with ``git archive``, so the files marked
``export-ignore`` in .gitattributes (tests, probes, developer notes) are left
out, as they are from GitHub's own zips; the folder inside is
``freecad-kids/``, ready to extract into FreeCAD's Mod folder.
See docs/RELEASE.md.
"""
import datetime
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE = os.path.join(ROOT, "package.xml")
PYPROJECT = os.path.join(ROOT, "pyproject.toml")
#: Python files holding the version as ``NAME = "x.y.z"``.
PY_VERSIONS = ((os.path.join(ROOT, "freecad", "kids", "__init__.py"), "__version__"),
               (os.path.join(ROOT, "freecad", "kids", "doc.py"), "APP_VERSION"))
#: Files that must not ship with a placeholder left in them.
PLACEHOLDER = "REPLACE_ME"
PLACEHOLDER_FILES = ("package.xml", "README.md", os.path.join("docs", "INSTALL.md"))
NAME = "freecad-kids"

_VERSION_TAG = re.compile(r"<version>([^<]*)</version>")
_DATE_TAG = re.compile(r"<date>([^<]*)</date>")
_PYPROJECT_VERSION = re.compile(r'^version\s*=\s*"([^"]*)"', re.M)
_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def _py_version(name):
    return re.compile(r'^%s\s*=\s*"([^"]*)"' % name, re.M)


def _read(path):
    with open(path, encoding="utf-8", newline="") as f:     # line endings kept as they are
        return f.read()


def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def versions():
    """Every version written down: {"package.xml #1": "0.1.0", ...}."""
    found = {}
    for i, v in enumerate(_VERSION_TAG.findall(_read(PACKAGE)), 1):
        found["package.xml #%d" % i] = v.strip()
    m = _PYPROJECT_VERSION.search(_read(PYPROJECT))
    found["pyproject.toml"] = m.group(1) if m else None
    for path, name in PY_VERSIONS:
        m = _py_version(name).search(_read(path))
        found["%s %s" % (os.path.basename(path), name)] = m.group(1) if m else None
    return found


def version():
    """The one version, or ValueError if the files disagree."""
    found = set(versions().values())
    if len(found) != 1:
        raise ValueError("versions disagree: %r" % versions())
    return found.pop()


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def problems(require_clean=True):
    """Why this tree is not ready to release (empty: ready)."""
    out = []
    try:
        v = version()
        if not _SEMVER.match(v):
            out.append("version %r is not MAJOR.MINOR.PATCH" % v)
    except ValueError as exc:
        out.append(str(exc))
        v = None
    dates = _DATE_TAG.findall(_read(PACKAGE))
    if len(dates) != 1:
        out.append("package.xml needs exactly one <date>")
    else:
        try:
            datetime.date.fromisoformat(dates[0].strip())
        except ValueError:
            out.append("package.xml <date> %r is not YYYY-MM-DD" % dates[0])
    for name in PLACEHOLDER_FILES:
        if PLACEHOLDER in _read(os.path.join(ROOT, name)):
            out.append("%s still says %s (the repository URL)" % (name, PLACEHOLDER))
    if require_clean:
        status = _git("status", "--porcelain", "--untracked-files=no")
        if status.returncode != 0:
            out.append("git status failed: " + status.stderr.strip())
        elif status.stdout.strip():
            out.append("uncommitted changes to tracked files")
        if v and _git("rev-parse", "-q", "--verify", "refs/tags/v" + v).returncode == 0:
            out.append("tag v%s already exists: bump the version" % v)
    return out


def bump(new, today=None):
    """Write ``new`` everywhere the version lives, and today's date."""
    if not _SEMVER.match(new):
        raise ValueError("version must be MAJOR.MINOR.PATCH, not %r" % new)
    today = today or datetime.date.today().isoformat()
    pkg = _VERSION_TAG.sub("<version>%s</version>" % new, _read(PACKAGE))
    pkg = _DATE_TAG.sub("<date>%s</date>" % today, pkg)
    _write(PACKAGE, pkg)
    _write(PYPROJECT, _PYPROJECT_VERSION.sub('version = "%s"' % new, _read(PYPROJECT), count=1))
    for path, name in PY_VERSIONS:
        _write(path, _py_version(name).sub('%s = "%s"' % (name, new), _read(path), count=1))


def make_zip():
    v = version()
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    path = os.path.join(ROOT, "dist", "%s-%s.zip" % (NAME, v))
    r = _git("archive", "--format=zip", "--prefix=%s/" % NAME, "-o", path, "HEAD")
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())
    return path


def main(argv):
    if len(argv) >= 1 and argv[0] == "check":
        found = problems()
        for p in found:
            print("NOT READY: " + p)
        if not found:
            print("Ready to release %s." % version())
        return 1 if found else 0
    if len(argv) == 2 and argv[0] == "bump":
        bump(argv[1])
        print("Version %s, dated today. Commit it, then: tools/release.py check" % argv[1])
        return 0
    if len(argv) == 1 and argv[0] == "zip":
        print(make_zip())
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
