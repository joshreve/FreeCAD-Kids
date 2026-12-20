"""The first-run walkthrough's steps, per level."""
from freecad.kids import walkthrough as w


def titles(steps):
    return [s.title for s in steps]


def test_every_level_starts_with_welcome_and_ends_with_the_way_out():
    for level in (1, 2, 3, 4):
        steps = w.steps_for(level)
        assert steps[0].title == "Welcome to kids mode"
        assert steps[-1].target == w.SWITCH


def test_the_picker_step_needs_a_picker():
    assert "Ways to build" in titles(w.steps_for(2))
    assert "Ways to build" not in titles(w.steps_for(2, picker_shown=False))
    assert "Ways to build" not in titles(w.steps_for(1))


def test_level_1_talks_about_blocks():
    (shelf_step,) = [s for s in w.steps_for(1) if s.target == w.SHELF]
    assert "Blocks" in shelf_step.text
    (shelf_step,) = [s for s in w.steps_for(3) if s.target == w.SHELF]
    assert "Click a shape" in shelf_step.text


def test_steps_are_short_enough_to_read():
    for step in w.STEPS:
        for text in (step.text, step.text_blocks, step.text_build):
            assert len(text.split()) <= 40
        assert len(step.title) <= 30


def test_build_is_shown_only_where_it_is_offered():
    assert "Make it move" in titles(w.steps_for(4))
    assert "Make it move" not in titles(w.steps_for(2))
    (picker,) = [s for s in w.steps_for(2) if s.target == w.PICKER]
    assert "Build" in picker.text                    # the picker offers it
    (picker,) = [s for s in w.steps_for(2, offered=[1, 2]) if s.target == w.PICKER]
    assert "Build" not in picker.text                # a ceiling of Shapes


def test_level_1_names_only_the_tools_it_offers():
    steps = w.steps_for(1)
    assert "Put shapes together" not in titles(steps)
    (view_step,) = [s for s in steps if s.target == w.VIEW]
    assert "Resize" not in view_step.text and "Hole" not in view_step.text
    assert "Put shapes together" in titles(w.steps_for(2))
