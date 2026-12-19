"""Level-specific shelves: what each level offers, and how documents get stamped."""
from freecad.kids import blocks, catalog, placement
from freecad.kids import doc as kdoc


def test_level_1_is_blocks_alone():
    assert catalog.shapes_for_level(1) == []
    assert catalog.tools_for_level(1) == ["Blocks", "Reference"]


def test_level_2_adds_the_shapes_and_draw_and_keeps_blocks():
    assert len(catalog.shapes_for_level(2)) == len(catalog.SHAPES)
    assert catalog.tools_for_level(2) == ["Draw", "Blocks", "Reference"]


def test_every_shelf_tool_and_shape_belongs_to_a_level_that_ships():
    assert all(s.level in kdoc.LEVEL_NAMES for s in catalog.SHAPES)
    assert all(level in kdoc.LEVEL_NAMES for level in catalog.TOOL_LEVELS.values())


def test_the_picker_offers_levels_up_to_the_ceiling():
    assert kdoc.picker_levels() == [1, 2, 4]
    assert kdoc.picker_levels(4) == [1, 2, 4]
    assert kdoc.picker_levels(3) == [1, 2]
    assert kdoc.picker_levels(2) == [1, 2]
    assert kdoc.picker_levels(1) == [1]


def test_draw_and_lift_files_show_as_shapes_and_build_as_build(doc):
    kdoc.set_level(doc, 3)
    assert kdoc.shown_level(doc) == 2
    assert kdoc.resolve_open_mode(doc) == (True, 2)
    kdoc.set_level(doc, 4)
    assert kdoc.shown_level(doc) == 4
    assert kdoc.resolve_open_mode(doc, ceiling=3) == (True, 2)
    assert kdoc.shown_level(doc, ceiling=1) == 1


def test_a_document_not_yet_stamped_shows_the_level_last_picked(doc):
    assert kdoc.shown_level(doc, default=1) == 1
    assert kdoc.shown_level(doc, default=2) == 2
    assert kdoc.shown_level(doc, ceiling=1, default=2) == 1
    kdoc.set_level(doc, 1)
    assert kdoc.shown_level(doc, default=2) == 1


def test_the_first_thing_made_decides_the_level(doc):
    assert kdoc.stamp(doc, 3) == 3
    assert kdoc.stamp(doc, 1) == 3          # already stamped: unchanged
    assert kdoc.level_of(doc) == 3


def test_a_shape_stamps_a_new_document_with_the_shelf_level(doc):
    placement.create(doc, catalog.BY_KEY["Box"], level=3)
    assert kdoc.level_of(doc) == 3


def test_a_block_stamps_a_new_document_with_the_shelf_level(doc):
    blocks.start(doc, (0, 0, 0), level=1)
    assert kdoc.level_of(doc) == 1


def test_making_things_never_changes_a_kids_file_level(doc):
    kdoc.set_level(doc, 1)
    placement.create(doc, catalog.BY_KEY["Box"], level=3)
    assert kdoc.level_of(doc) == 1


def test_the_action_bar_offers_tools_by_level():
    assert catalog.actions_for_level(1) == {"Move", "Colour", "Duplicate", "Drop"}
    two = catalog.actions_for_level(2)
    assert two > catalog.actions_for_level(1)
    assert catalog.actions_for_level(3) == two
    assert catalog.actions_for_level(4) == two | {"Join", "Unjoin"}
    assert catalog.actions_for_level(4) == set(catalog.ACTION_LEVELS)
    assert all(level in kdoc.LEVEL_NAMES for level in catalog.ACTION_LEVELS.values())


def test_the_toolbar_follows_the_action_bar_levels():
    from freecad.kids import commands
    assert set(commands.COMMAND_ACTIONS.values()) <= set(catalog.ACTION_LEVELS)
    assert set(commands.COMMAND_ACTIONS) | {"Kids_Grid"} == set(commands.BUILD_COMMANDS)
    assert commands.offered("Kids_Move", level=1)
    assert not commands.offered("Kids_ToggleHole", level=1)
    assert commands.offered("Kids_ToggleHole", level=2)
    assert commands.offered("Kids_Grid", level=1)


def test_picking_a_level_is_not_an_undo_step(doc):
    """FreeCAD drops a transaction that only changes Meta (26.3, measured).

    So a level pick is not undone by Ctrl+Z: the picker takes it back. If a
    FreeCAD starts recording Meta, the picker could open a transaction.
    """
    doc.UndoMode = 1
    kdoc.set_level(doc, 2)
    doc.openTransaction("Pick level")
    kdoc.set_level(doc, 1)
    doc.commitTransaction()
    assert doc.UndoCount == 0
