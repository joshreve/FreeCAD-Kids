"""freecad-kids: a children's interface to FreeCAD.

Kids mode is a UI layer, never a file format. Every document it writes is an
ordinary FreeCAD document built from standard object types, so the same file
opens in either interface with no conversion step.

This module is imported on the App side and must not import any GUI module.
"""

__version__ = "0.1.0"
