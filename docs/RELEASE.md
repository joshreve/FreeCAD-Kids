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

## The repository

- **https://github.com/joshreve/FreeCAD-Kids**, branch `main`, remote
  `origin`. It must stay **public**: the Addon Manager cannot install from a
  private repository.
- `package.xml` (repository, readme, bug tracker) and `docs/INSTALL.md`
  carry its URL. If the repository ever moves, change them together;
  `tools/release.py check` refuses a release while a `REPLACE_ME`
  placeholder is left.
- The licence is LGPL-2.1-or-later, like FreeCAD's: `LICENSE` is the full
  text, unedited, so GitHub detects it; the copyright notice is in the
  README.
- CI (`.github/workflows/ci.yml`) runs on every push to `main`, every tag
  and every pull request:
  - **lint**: ruff, pinned to the version used locally. Raise the pin on
    purpose, after fixing what a newer ruff finds.
  - **test**: the headless tests against conda-forge's FreeCAD on Linux.
    That is a third FreeCAD build besides the two tested locally on Windows,
    and whichever version conda-forge has, so a failure there can be a
    difference between builds rather than a bug.

## Each release

1. On `main`, with everything committed, run the tests on every FreeCAD you
   support:

   ```bash
   .venv-263/Scripts/python -m pytest tests -q
   .venv/Scripts/python -m pytest tests -q
   ```

   To run CI's Linux checks first (ruff and the tests against conda-forge's
   FreeCAD) on the working tree, from Windows:

   ```powershell
   wsl -d Ubuntu-24.04 -- bash /mnt/e/Users/jashreve/git/freecad-kids/tools/ci_linux.sh
   ```

   The first run builds its environment in `~/fck-ci` in WSL (1-2 GB).

   Probe anything GUI-facing that changed in the real FreeCAD GUI, with a
   scratch profile (`-u`/`-s` copies of `user.cfg`/`system.cfg`).
2. If `freecad.kids.lessons.build` changed, regenerate the lesson files:
   `tools/make_lessons.py` (see its docstring), and commit them.
3. Bump the version (semantic: MAJOR.MINOR.PATCH) and date, then commit:

   ```bash
   python tools/release.py bump 0.2.0
   git commit -am "Release 0.2.0"
   ```

4. Push `main` and wait for CI to pass on that commit (the Actions tab, or
   the badge in the README). Then check, tag and push the tag:

   ```bash
   git push origin main
   python tools/release.py check
   git tag -a v0.2.0 -m "freecad-kids 0.2.0"
   git push origin v0.2.0
   ```

5. Build the zip for installing by hand:

   ```bash
   python tools/release.py zip      # dist/freecad-kids-0.2.0.zip
   ```

   The zip holds a single `freecad-kids/` folder, ready to extract into
   `Mod`. `.gitattributes` leaves out the tests, probes, tools and developer
   notes, as it does from GitHub's own "Download ZIP".
6. Publish a GitHub release for the tag: on the repository page, **Releases >
   Draft a new release**, choose the tag, title it `freecad-kids 0.2.0`,
   write what changed for the people installing it, attach the zip, and
   **Publish release**. With the GitHub CLI installed, the same is:

   ```bash
   gh release create v0.2.0 dist/freecad-kids-0.2.0.zip --title "freecad-kids 0.2.0" --notes-file notes.md
   ```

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
