# Releasing freecad-kids

This guide is for the maintainer: how a version gets from this repository to
people's FreeCAD. Installing it is in [INSTALL.md](INSTALL.md).

## How it reaches users

FreeCAD's Addon Manager installs straight from the GitHub repository's
`main` branch. It reads `package.xml` at the root for the name, version,
icon, minimum FreeCAD version, the workbench (`KidsWorkbench`) and the Kids
preference pack (`Kids/Kids.cfg`). A user sees an update when the version in
`package.xml` on `main` is newer than the one they have. So a release is:
a version bump on `main`, a tag, and optionally a GitHub release with a zip
for people installing by hand.

There is nothing to build: the addon is plain Python and resources.

## One-time setup

1. Create the GitHub repository (for example `freecad-kids`) and push `main`:

   ```bash
   git remote add origin https://github.com/<account>/freecad-kids.git
   git push -u origin main
   ```

2. Replace `REPLACE_ME` with the account in `package.xml` (repository,
   readme, bug tracker) and in `docs/INSTALL.md`. `tools/release.py check`
   refuses to pass until this is done.
3. The repository must be **public** for the Addon Manager to install from it.
4. CI (`.github/workflows/ci.yml`) runs ruff and the headless tests in the
   `freecad/freecad` container on every push and pull request.

## Each release

1. On `main`, with everything committed, run the tests on every FreeCAD you
   support:

   ```bash
   .venv-263/Scripts/python -m pytest tests -q
   .venv/Scripts/python -m pytest tests -q
   ```

   Probe anything GUI-facing that changed in the real FreeCAD GUI, with a
   scratch profile (`-u`/`-s` copies of `user.cfg`/`system.cfg`).
2. If `freecad.kids.lessons.build` changed, regenerate the lesson files:
   `tools/make_lessons.py` (see its docstring), and commit them.
3. Bump the version (semantic: MAJOR.MINOR.PATCH) and date, then commit:

   ```bash
   python tools/release.py bump 0.2.0
   git commit -am "Release 0.2.0"
   ```

4. Check, tag and push:

   ```bash
   python tools/release.py check
   git tag -a v0.2.0 -m "freecad-kids 0.2.0"
   git push origin main v0.2.0
   ```

5. Optional, for installing by hand: build the zip and attach it to a GitHub
   release for the tag.

   ```bash
   python tools/release.py zip      # dist/freecad-kids-0.2.0.zip
   ```

   The zip holds a single `freecad-kids/` folder, ready to extract into
   `Mod`. `.gitattributes` leaves out the tests, probes, tools and developer
   notes, as it does from GitHub's own "Download ZIP".

## Getting listed in the Addon Manager

Until then, users add the repository by hand (Custom repositories; see
INSTALL.md). To appear in every user's Addon Manager, the addon must be
added to FreeCAD's addon catalogue, kept in the
[FreeCAD-addons](https://github.com/FreeCAD/FreeCAD-addons) repository:
follow the submission steps in its README (a pull request adding an entry
with the repository URL and branch). The FreeCAD 26.3 Addon Manager reads that
catalogue through a cache (`addon_catalog_cache_url` in its preferences,
`https://addons.freecad.org/addon_catalog_cache.zip`), so a listing can take
a while to appear.

## Version rules

- `freecadmin` in `package.xml` is 1.1.0: both test suites pass on 1.1.1.
  Raise it if a feature needs a newer FreeCAD.
- No Python dependencies (`pyproject.toml` `dependencies = []`). The 26.3
  Addon Manager only installs packages pinned in FreeCAD's own constraints
  file, so keep it that way (see `docs/ENVIRONMENT.md`).
- The file format does not change between versions: kids files are ordinary
  FreeCAD files. Anything that would change what a file contains needs the
  interchangeability tests (`tests/test_interchange_*`) to stay green.
