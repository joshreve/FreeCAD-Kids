"""Write the lesson files into freecad/kids/resources/lessons.

Run from the repo with the dev venv after changing freecad.kids.lessons.build:

    .venv-263/Scripts/python tools/make_lessons.py

Each lesson file is built by the same code a child's clicks run, so it is an
ordinary kids file at its level.
"""
import FreeCAD  # noqa: I001  (first: FreeCAD's start-up resets modules imported before it)
import os

from freecad.kids import lessons


def main():
    os.makedirs(lessons.LESSON_DIR, exist_ok=True)
    for lesson in lessons.LESSONS:
        doc = FreeCAD.newDocument(lesson.key)
        try:
            lessons.build(doc, lesson.key)
            doc.Label = lesson.title
            path = lessons.template_path(lesson.key)
            doc.saveAs(path)
            print("wrote", os.path.relpath(path))
        finally:
            FreeCAD.closeDocument(doc.Name)


if __name__ == "__main__":
    main()
