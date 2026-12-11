"""The reverb and the echo of the desk: the range and the steps of every
knob, how each one reads, which values a type of reverb uses, and how
the board keeps a change. No window is involved.

Where the service declares a range for the Fireface UCX II it is the
range here; the first test holds the two against each other. The other
ranges are those of the upstream controls and are written out.
"""

import pytest

from oscmix_desk.devices import UCX2
from oscmix_desk_app import demo, effects, knobs
from oscmix_desk_app.board import Board
from oscmix_desk_app.effects import Echo, Reverb
from oscmix_desk_app.mixer import Channel, Mixer


@pytest.fixture
def mixer():
    return demo.demo_mixer()


def register(path):
    return next(row for row in UCX2.registers if row.template == path)


@pytest.mark.parametrize("path", sorted(effects.PARAMETERS))
def test_a_knob_is_a_register_of_the_service_and_keeps_its_declared_range(path):
    spec = effects.PARAMETERS[path]
    declared = register("/" + path.replace(".", "/"))
    if declared.lo is not None:
        assert (spec.low, spec.high) == (declared.lo, declared.hi)
    if declared.scale is not None:
        # The knob moves in the steps the backend holds, or in whole
        # multiples of them.
        assert round(spec.step / declared.scale, 6) == round(spec.step / declared.scale)
    assert spec.unit == declared.unit or declared.unit == ""


def test_the_lists_offer_what_the_service_accepts():
    assert register("/reverb/type").choices == effects.REVERB_TYPES
    assert register("/echo/type").choices == effects.ECHO_TYPES
    assert register("/echo/highcut").choices == effects.ECHO_HIGHCUTS


@pytest.mark.parametrize(("path", "low", "high", "step"), [
    ("reverb.predelay", 0, 999, 1), ("reverb.lowcut", 20, 500, 1),
    ("reverb.highcut", 2000, 20000, 100), ("reverb.highdamp", 2000, 20000, 100),
    ("reverb.attack", 5, 400, 1), ("reverb.hold", 5, 400, 1), ("reverb.release", 5, 400, 1),
    ("reverb.smooth", 0, 100, 1), ("reverb.roomscale", 0.5, 3.0, 0.01),
    ("reverb.time", 0.1, 4.9, 0.1), ("reverb.width", 0.0, 1.0, 0.01),
    ("reverb.volume", -65.0, 6.0, 0.1), ("echo.delay", 0.0, 2.0, 0.001),
    ("echo.feedback", 0, 100, 1), ("echo.width", 0.0, 1.0, 0.01),
    ("echo.volume", -65.0, 6.0, 0.1),
])
def test_a_knob_runs_over_the_range_of_the_upstream_controls(path, low, high, step):
    spec = effects.PARAMETERS[path]
    assert (spec.low, spec.high, spec.step) == (low, high, step)


def test_every_value_of_an_effect_has_its_knob():
    assert len(effects.PARAMETERS) == 16


@pytest.mark.parametrize(("path", "text", "spoken"), [
    ("reverb.predelay", "18", "18 ms"), ("reverb.lowcut", "100", "100 Hz"),
    ("reverb.highcut", "9k", "9000 Hz"), ("reverb.smooth", "50", "50"),
    ("reverb.roomscale", "1.00", "1.00"), ("reverb.time", "1.2", "1.2 s"),
    ("reverb.volume", "\u22126.0", "\u22126.0 dB"), ("echo.delay", "0.420", "0.420 s"),
    ("echo.feedback", "35", "35"), ("echo.width", "1.00", "1.00"),
    ("echo.volume", "\u221212.0", "\u221212.0 dB"),
])
def test_a_knob_reads_short_on_its_disc_and_with_its_unit_when_spoken(
        mixer, path, text, spoken):
    spec = effects.PARAMETERS[path]
    assert knobs.text(mixer, spec) == text
    assert knobs.spoken(mixer, spec) == spoken


def test_a_volume_ends_at_its_lower_end_and_is_never_silence(mixer):
    # The control socket refuses a level that is not finite.
    knobs.turn(mixer, effects.PARAMETERS["reverb.volume"], 0.0)
    assert mixer.reverb.volume == -65.0
    knobs.step(mixer, effects.PARAMETERS["reverb.volume"], -3, False)
    assert mixer.reverb.volume == -65.0
    knobs.turn(mixer, effects.PARAMETERS["echo.volume"], 1.0)
    assert mixer.echo.volume == 6.0


def test_a_knob_turns_over_its_whole_range_in_its_own_steps(mixer):
    knobs.turn(mixer, effects.PARAMETERS["reverb.roomscale"], 0.5)
    assert mixer.reverb.roomscale == 1.75
    knobs.turn(mixer, effects.PARAMETERS["reverb.predelay"], 1.0)
    assert mixer.reverb.predelay == 999
    assert isinstance(mixer.reverb.predelay, int)
    knobs.turn(mixer, effects.PARAMETERS["echo.delay"], 0.25)
    assert mixer.echo.delay == 0.5


def test_a_step_is_a_sixtieth_of_the_way_and_a_fine_one_the_smallest(mixer):
    delay = effects.PARAMETERS["echo.delay"]
    knobs.step(mixer, delay, 1, False)
    assert mixer.echo.delay == 0.453
    knobs.step(mixer, delay, -1, True)
    assert mixer.echo.delay == 0.452
    feedback = effects.PARAMETERS["echo.feedback"]
    knobs.step(mixer, feedback, 2, False)
    assert mixer.echo.feedback == 39
    knobs.step(mixer, feedback, 1, True)
    assert mixer.echo.feedback == 40


def test_a_high_cut_steps_by_a_semitone_and_lies_on_the_hundreds(mixer):
    highcut = effects.PARAMETERS["reverb.highcut"]
    knobs.step(mixer, highcut, 1, False)
    assert mixer.reverb.highcut == 9500
    knobs.step(mixer, highcut, -1, True)
    assert mixer.reverb.highcut == 9400
    # At the lower end a fine step is less than a hundred hertz: it
    # moves by one of the knob's steps all the same.
    knobs.turn(mixer, highcut, 0.0)
    knobs.step(mixer, highcut, 1, True)
    assert mixer.reverb.highcut == 2100
    assert knobs.text(mixer, highcut) == "2.1k"


def test_a_double_click_has_no_value_to_return_to(mixer):
    # No neutral value is made up for an effect.
    for spec in effects.PARAMETERS.values():
        assert spec.neutral is None
    knobs.reset(mixer, effects.PARAMETERS["reverb.volume"])
    assert mixer.reverb.volume == -6.0


@pytest.mark.parametrize(("kind", "shown"), [
    ("Small Room", ("roomscale", "predelay", "lowcut", "highcut", "smooth")),
    ("Thicker", ("roomscale", "predelay", "lowcut", "highcut", "smooth")),
    ("Envelope", ("attack", "hold", "release", "predelay", "lowcut")),
    ("Gated", ("hold", "release", "predelay", "lowcut", "highcut")),
    ("Space", ("time", "predelay", "lowcut", "highcut", "highdamp")),
])
def test_a_panel_shows_the_values_the_type_of_reverb_uses_first(kind, shown):
    assert effects.quick(kind) == tuple("reverb." + field for field in shown)


def test_a_type_uses_the_values_the_upstream_interfaces_leave_switched_on():
    assert [kind for kind in effects.REVERB_TYPES if effects.uses(kind, "roomscale")] == list(
        effects.REVERB_TYPES[:12])
    assert [kind for kind in effects.REVERB_TYPES if effects.uses(kind, "attack")] == [
        "Envelope"]
    assert [kind for kind in effects.REVERB_TYPES if effects.uses(kind, "release")] == [
        "Envelope", "Gated"]
    assert [kind for kind in effects.REVERB_TYPES if effects.uses(kind, "highdamp")] == [
        "Space"]
    assert all(effects.uses(kind, "width") for kind in effects.REVERB_TYPES)


def test_a_switch_and_a_list_set_their_effect(mixer):
    effects.switch(mixer, "reverb")
    effects.switch(mixer, "echo")
    assert (mixer.reverb.on, mixer.echo.on) == (False, True)
    effects.choose(mixer, "reverb.type", 14)
    effects.choose(mixer, "echo.type", 2)
    effects.choose(mixer, "echo.highcut", 3)
    assert (mixer.reverb.kind, mixer.echo.kind, mixer.echo.highcut) == (
        "Space", "Pong Echo", "8kHz")
    with pytest.raises(ValueError, match="no such effect: chorus"):
        effects.switch(mixer, "chorus")
    with pytest.raises(ValueError, match=r"no such choice: reverb\.volume"):
        effects.choose(mixer, "reverb.volume", 0)


def test_what_is_touched_has_a_name():
    assert effects.name("reverb.predelay") == "Reverb pre-delay"
    assert effects.name("echo.highcut") == "Echo high cut"
    assert effects.name("reverb.type") == "Reverb type"
    assert effects.name("echo") == "Echo"
    assert effects.caption("reverb.roomscale") == "Room scale"


def test_a_desk_starts_with_both_effects_off():
    mixer = Mixer([Channel("output", 0, "Main", "Analog")])
    assert (mixer.reverb, mixer.echo) == (Reverb(), Echo())
    assert (mixer.reverb.on, mixer.echo.on) == (False, False)


def test_a_change_of_an_effect_is_a_step_that_undo_takes_back():
    board = demo.demo_board()
    board.turn_effect("reverb.predelay", 0.5)
    assert board.mixer.reverb.predelay == 500
    assert board.history.undo_label == "Reverb pre-delay"
    board.switch_effect("echo")
    board.pick_effect("reverb.type", 13)
    assert board.history.undo_label == "Reverb type"
    board.undo()
    assert board.mixer.reverb.kind == "Medium Room"
    board.undo()
    assert board.mixer.echo.on is False
    board.undo()
    assert board.mixer.reverb.predelay == 18
    board.redo()
    assert board.mixer.reverb.predelay == 500


def test_the_steps_of_a_wheel_on_one_knob_are_one_step_of_the_history():
    moments = iter([0.0, 0.1, 0.2, 5.0])
    board = Board(demo.demo_mixer(), clock=lambda: next(moments))
    board.step_effect("echo.feedback", 1, False)
    board.step_effect("echo.feedback", 1, False)
    board.step_effect("echo.feedback", 1, True)
    assert board.mixer.echo.feedback == 40
    board.undo()
    assert board.mixer.echo.feedback == 35
    assert board.history.undo_label == ""


def test_a_knob_no_effect_has_is_refused():
    board = demo.demo_board()
    with pytest.raises(ValueError, match=r"no such knob: reverb\.damp"):
        board.turn_effect("reverb.damp", 0.5)
    with pytest.raises(ValueError, match=r"no such knob: eq\.band1gain"):
        board.step_effect("eq.band1gain", 1, False)


def test_a_snapshot_keeps_the_effects_and_leaves_the_control_room():
    board = demo.demo_board()
    board.store_mode()
    board.press_snapshot(4)
    board.pick_effect("reverb.type", 14)
    board.turn_effect("echo.volume", 1.0)
    board.press_room("dim")
    board.pick_main(3)
    board.press_snapshot(4)
    assert (board.mixer.reverb.kind, board.mixer.echo.volume) == ("Medium Room", -12.0)
    # How the room listens is no part of a mix.
    assert (board.mixer.room.dim, board.mixer.room.mainout) == (True, 3)
