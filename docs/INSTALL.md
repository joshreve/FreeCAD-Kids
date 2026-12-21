# Installing Kids for FreeCAD

This guide is for anyone installing Kids for a child: a parent, a teacher or
whoever looks after the computer. Kids is an ordinary FreeCAD addon. It adds
a child's interface to FreeCAD and leaves FreeCAD itself unchanged.

## What you need

- **FreeCAD 1.1 or newer.** Tested on FreeCAD 1.1.1 and 26.3.0, on Windows 11.
  Linux and macOS should work the same way but have not been tested yet.
- Nothing else. Kids has no Python packages to download.

## Install it

Use one of the two ways below, then restart FreeCAD.

### With the Addon Manager (recommended)

Until Kids is listed in FreeCAD's addon catalogue, tell the Addon Manager
where to find it:

1. Open **Edit > Preferences > Addon Manager**.
2. Under **Custom repositories**, click **+** and enter:
   - Repository URL: `https://github.com/joshreve/FreeCAD-Kids`
   - Branch: `main`
3. Click **OK** to close Preferences.
4. Open **Tools > Addon manager**, find **Kids**, and click **Install**.
5. Restart FreeCAD.

Updates come through the Addon Manager like any other addon.

### By hand, from a zip file

1. Download `freecad-kids-<version>.zip` from the
   [Releases page](https://github.com/joshreve/FreeCAD-Kids/releases). Or,
   for the latest unreleased work, use **Code > Download ZIP** on the
   [project page](https://github.com/joshreve/FreeCAD-Kids); that zip's
   folder is called `FreeCAD-Kids-main`, so rename it in step 3.
2. Find FreeCAD's addon folder (`Mod`). Each FreeCAD version has its own:

   | FreeCAD | Windows |
   |---|---|
   | 26.3 | `%APPDATA%\FreeCAD\v26-3\Mod` |
   | 1.1 | `%APPDATA%\FreeCAD\v1-1\Mod` |

   On any system, this line in FreeCAD's Python console (**View > Panels >
   Python console**) prints the folder:

   ```python
   import os, FreeCAD; print(os.path.join(FreeCAD.getUserAppDataDir(), "Mod"))
   ```

   Create the `Mod` folder if it does not exist yet.
3. Extract the zip into `Mod`, and name the extracted folder `freecad-kids`.
   It must contain `package.xml` directly, not inside another folder:
   `Mod\freecad-kids\package.xml`.
4. Restart FreeCAD.

## Check that it works

After the restart:

- **Kids** is in the workbench list.
- A **Kids mode** button sits beside the workbench selector. Click it: the
  menus and toolbars give way to the shelf of shapes, and the start gallery
  offers a fresh model, the lessons and recent files. A first-run tour shows
  a child around (**Kids > Show me around** shows it again).
- **FreeCAD mode** at the end of the Kids toolbar puts the normal FreeCAD
  interface back, with the same files still open.

## Set the computer up for a child

All of this is optional.

### Start FreeCAD in kids mode

**Edit > Preferences > General > Preference packs**: choose **Kids** and
click **Apply**. From then on FreeCAD:

- starts in kids mode;
- uses millimetres;
- uses Tinkercad-style mouse navigation;
- autosaves every 5 minutes;
- does not pop up its log window on warnings or errors.

FreeCAD saves a backup of the settings the pack replaces. To go back,
**Revert to Backup Config** in the same section puts them back.

### Levels, opening files and the printer

**Edit > Preferences > Kids**:

- **Highest level**: the most a child is offered (Blocks; Shapes, which
  includes drawing outlines; or Build, which adds joining shapes so they
  turn and slide). Files made at a higher level open at this one, and the
  lessons above it are not offered;
  the files themselves are not changed. Use it to keep a child or a class on
  one level.
- **Open kids files in kids mode**: a file made in kids mode switches
  FreeCAD into kids mode when it is opened. Turn it off to open every file in
  the current mode.
- **Printer**: the size of your 3D printer's bed. **Print** warns about a
  model too big for it, and offers to shrink the print.

These are defaults, not locks. A child can still reach FreeCAD's menus, and
anyone can change these settings.

## Files

A kids model is an ordinary FreeCAD file (`.FCStd`). It opens in stock FreeCAD
on a computer without Kids installed, and is fully editable there. A lesson
is copied to `Documents\FreeCAD Kids` when a child starts it, so the original
stays as it was. **Print** writes a 3MF with a
part per colour for PrusaSlicer or OrcaSlicer, or an STL. A toy with moving
parts (level 4) prints in pieces laid out apart, to put together after.

## If the interface gets stuck

If FreeCAD's menus or toolbars stay hidden after leaving kids mode, open the
Python console (**View > Panels > Python console**) and run:

```python
from freecad.kids.shell import restore_from_disk; restore_from_disk()
```

That puts back exactly what kids mode hid.

## Uninstall

1. Click **FreeCAD mode** first, so the normal interface is showing.
2. If you applied the Kids preference pack: **Edit > Preferences > General >
   Preference packs > Revert to Backup Config**, or at least change the
   start-up workbench (also under **General**) to the one FreeCAD should
   open in.
3. Remove Kids with **Tools > Addon manager** (select Kids, **Uninstall**), or
   by deleting the `freecad-kids` folder from `Mod`.
4. Restart FreeCAD.

Kids keeps its settings under `Mod/Kids` in FreeCAD's parameters. They are
harmless left behind. To remove them, **Tools > Edit parameters**, then
`BaseApp > Preferences > Mod` and delete `Kids`.

Files made in kids mode keep working: they are ordinary FreeCAD files.
