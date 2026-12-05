"""What the app does itself in the control room: Speaker B, the external
input, Mute FX and talkback, as what the outputs carry while one of them
is on. No window is involved.
"""

import pytest

from oscmix_desk_app import demo, monitoring, panels, quickviews, windowviews
from oscmix_desk_app.monitoring import Feed, Source
from oscmix_desk_app.values import SILENT

#: The example's mix for Monitors, its main out, as it is kept.
MAIN_MIX = (Source("input", 0, -6.0, 0), Source("input", 2, -9.0, 0),
            Source("input", 4, -14.0, 0), Source("playback", 0, 0.0, 0),
            Source("playback", 3, -10.0, 0))
#: And for the phones.
PHONES_MIX = (Source("input", 0, -3.0, 0), Source("input", 2, -12.0, 0),
              Source("input", 5, -12.0, 0), Source("playback", 0, -4.0, 0),
              Source("playback", 3, 0.0, 0))
#: The choice after the last output, and after the last input: none.
NO_OUTPUT = 10
NO_INPUT = 12


@pytest.fixture
def board():
    return demo.demo_board()


def test_with_none_of_the_four_on_an_output_carries_its_mix_as_it_is_kept(board):
    feeds = monitoring.feeds(board.mixer)
    assert len(feeds) == 10
    assert feeds[0] == Feed(MAIN_MIX, -6.0)
    assert feeds[1] == Feed((Source("playback", 1, 0.0, 0),), SILENT)
    assert feeds[3] == Feed(PHONES_MIX, -10.0)
    assert feeds[4] == Feed((), SILENT)
    assert [monitoring.on(board.mixer, key) for key in monitoring.KEYS] == [False] * 4


def test_a_solo_leaves_only_the_soloed_channels_in_every_mix(board):
    mixer = board.mixer
    board.press("input", 0, "solo")
    feeds = monitoring.feeds(mixer)
    assert feeds[0] == Feed((Source("input", 0, -6.0, 0),), -6.0)
    assert feeds[3] == Feed((Source("input", 0, -3.0, 0),), -10.0)
    assert feeds[1] == Feed()
    # A second solo is heard beside the first; the mix as it is kept stays whole.
    board.press("playback", 3, "solo")
    feeds = monitoring.feeds(mixer)
    assert feeds[0] == Feed((Source("input", 0, -6.0, 0), Source("playback", 3, -10.0, 0)), -6.0)
    assert feeds[3].sources == (Source("input", 0, -3.0, 0), Source("playback", 3, 0.0, 0))
    kept = monitoring.kept(mixer)
    assert (kept[0], kept[3]) == (Feed(MAIN_MIX, -6.0), Feed(PHONES_MIX, -10.0))
    board.press("input", 0, "solo")
    board.press("playback", 3, "solo")
    feeds = monitoring.feeds(mixer)
    assert (feeds[0], feeds[1], feeds[3]) == (kept[0], kept[1], kept[3])


def test_talkback_and_the_external_input_are_heard_beside_a_solo(board):
    mixer = board.mixer
    board.press("playback", 0, "solo")
    board.press_room("talkback")
    phones = monitoring.feeds(mixer)[3]
    assert phones.sources == (Source("playback", 0, -24.0, 0), Source("input", 1, 0.0, 0))
    board.press_room("extinput")
    assert monitoring.feeds(mixer)[0].sources == (Source("input", 6, 0.0, 0),)
    # What the four do is no part of the mix as it is kept.
    assert monitoring.kept(mixer)[3] == Feed(PHONES_MIX, -10.0)


def test_the_output_of_speaker_b_is_silent_until_it_plays_the_main_mix(board):
    mixer = board.mixer
    # What was mixed for the output itself counts for nothing while it is
    # the second pair of speakers.
    mixer.set_send("playback", 0, 2, level=-30.0)
    assert monitoring.feeds(mixer)[2] == Feed()
    board.press_room("speakerb")
    feeds = monitoring.feeds(mixer)
    assert (feeds[0], feeds[2]) == (Feed(), Feed(MAIN_MIX, -6.0))
    assert board.message == "Speaker B on: Speakers B plays the main mix, Monitors is silent"
    assert board.history.undo_label == "Speaker B"
    board.press_room("speakerb")
    feeds = monitoring.feeds(mixer)
    assert (feeds[0], feeds[2]) == (Feed(MAIN_MIX, -6.0), Feed())
    assert board.message == "Speaker B off: Monitors plays the main mix, Speakers B is silent"
    board.undo()
    assert mixer.room.speakerb is True


def test_an_output_that_is_no_longer_speaker_b_carries_its_own_mix_again(board):
    board.mixer.set_send("playback", 0, 2, level=-30.0)
    board.assign_room("speakerbout", NO_OUTPUT)
    assert board.mixer.room.speakerbout is None
    assert board.history.undo_label == "Speaker B output"
    assert monitoring.feeds(board.mixer)[2] == Feed((
        Source("input", 0, -6.0, 0), Source("input", 2, -9.0, 0), Source("input", 4, -14.0, 0),
        Source("playback", 0, -30.0, 0), Source("playback", 3, -10.0, 0)), SILENT)
    board.assign_room("speakerbout", 1)
    assert board.mixer.room.speakerbout == 1
    assert monitoring.feeds(board.mixer)[1] == Feed()


def test_a_hand_that_mixes_for_the_second_pair_is_told_that_its_mix_is_not_heard(board):
    note = ("Speakers B is the second pair of speakers: it plays the main mix, and its own "
            "mix is not heard")
    board.mix_for(3)
    assert (board.message, board.said) == ("", 0)
    board.mix_for(2)
    assert (board.message, board.said) == (note, 1)
    # A column's head of the matrix makes the mix as the toolbar does.
    board.choose_column(0)
    board.choose_column(2)
    assert board.said == 2
    board.assign_room("speakerbout", 1)
    assert board.message == note.replace("Speakers B", "Out 3/4")
    # Another place given says nothing of the pair, and with no second
    # pair there is nothing to say.
    board.assign_room("extsource", 0)
    assert board.said == 3
    board.assign_room("speakerbout", NO_OUTPUT)
    board.mix_for(1)
    assert board.said == 3


def test_the_external_input_takes_the_place_of_the_main_mix_effects_and_all(board):
    board.press_room("extinput")
    feeds = monitoring.feeds(board.mixer)
    assert feeds[0] == Feed((Source("input", 6, 0.0, 0),), SILENT)
    assert feeds[3] == Feed(PHONES_MIX, -10.0)
    assert board.message == "Ext. input on: the main out plays SPDIF alone"
    assert board.history.undo_label == "Ext. input"
    # Its gain is the level it arrives with; with Speaker B on it plays
    # there.
    board.step_room("extgain", -1, False)
    board.press_room("speakerb")
    feeds = monitoring.feeds(board.mixer)
    assert (feeds[0], feeds[2]) == (Feed(), Feed((Source("input", 6, -1.0, 0),), SILENT))
    board.press_room("extinput")
    assert monitoring.feeds(board.mixer)[2] == Feed(MAIN_MIX, -6.0)
    assert board.message == "Ext. input off: the main out plays its mix"


def test_mute_fx_takes_the_effects_from_the_main_out_and_from_no_other(board):
    board.press_room("mutefx")
    feeds = monitoring.feeds(board.mixer)
    assert feeds[0] == Feed(MAIN_MIX, SILENT)
    assert feeds[3] == Feed(PHONES_MIX, -10.0)
    assert board.message == "Mute FX on: no reverb and no echo on the main out"
    assert board.history.undo_label == "Mute FX"
    board.press_room("mutefx")
    assert monitoring.feeds(board.mixer)[0] == Feed(MAIN_MIX, -6.0)
    assert board.message == "Mute FX off: reverb and echo are back on the main out"


def test_talkback_speaks_to_the_phones_and_lowers_everything_else_there(board):
    mixer = board.mixer
    board.press_room("talkback")
    feeds = monitoring.feeds(mixer)
    assert feeds[3] == Feed((
        Source("input", 0, -23.0, 0), Source("input", 2, -32.0, 0), Source("input", 5, -32.0, 0),
        Source("playback", 0, -24.0, 0), Source("playback", 3, -20.0, 0),
        Source("input", 1, 0.0, 0)), SILENT)
    assert feeds[0] == Feed(MAIN_MIX, -6.0)
    assert board.message == "Talkback on: Mic 2 speaks to Phones, the rest 20 dB lower"
    assert board.history.undo_label == "Talkback"
    # What the talkback input sends to the phones anyway gives way to its
    # voice at 0 dB: it is there once.
    mixer.set_send("input", 1, 3, level=-9.0)
    assert [source for source in monitoring.feeds(mixer)[3].sources
            if (source.row, source.at) == ("input", 1)] == [Source("input", 1, 0.0, 0)]
    board.press_room("talkback")
    assert board.message == "Talkback off"
    assert monitoring.feeds(mixer)[3].sources[1] == Source("input", 1, -9.0, 0)


def test_what_talkback_lowers_below_a_faders_reach_is_silent(board):
    board.turn_room("talkdim", 9 / 65)
    assert board.mixer.room.talkdim == -56.0
    board.press_room("talkback")
    # -3, -4 and 0 dB are still levels 56 dB lower; -12 dB is not.
    assert monitoring.feeds(board.mixer)[3] == Feed((
        Source("input", 0, -59.0, 0), Source("playback", 0, -60.0, 0),
        Source("playback", 3, -56.0, 0), Source("input", 1, 0.0, 0)), SILENT)
    # With nothing lowered the effects' return still gives way to the voice.
    board.turn_room("talkdim", 1.0)
    assert monitoring.feeds(board.mixer)[3] == Feed(
        (*PHONES_MIX, Source("input", 1, 0.0, 0)), SILENT)
    assert board.mixer.channel("output", 3).settings.fx == -10.0
    board.press_room("talkback")
    board.press_room("talkback")
    assert board.message == "Talkback on: Mic 2 speaks to Phones"


@pytest.mark.parametrize(("request_", "argument", "key", "lacks"), [
    ("pick_main", (NO_OUTPUT,), "speakerb", "Speaker B needs a main out"),
    ("assign_room", ("speakerbout", NO_OUTPUT), "speakerb",
     "Speaker B needs its output: choose it in the Device window"),
    ("assign_room", ("speakerbout", 0), "speakerb",
     "Speaker B needs an output other than the main out"),
    ("pick_main", (NO_OUTPUT,), "extinput", "Ext. input needs a main out"),
    ("assign_room", ("extsource", NO_INPUT), "extinput",
     "Ext. input needs its input: choose it in the Device window"),
    ("pick_main", (NO_OUTPUT,), "mutefx", "Mute FX needs a main out"),
    ("pick_phones", (NO_OUTPUT,), "talkback",
     "Talkback needs a phones output of its own: choose it in the preferences"),
    ("pick_phones", (0,), "talkback",
     "Talkback needs a phones output of its own: choose it in the preferences"),
    ("assign_room", ("talksource", NO_INPUT), "talkback",
     "Talkback needs its input: choose it in the Device window"),
])
def test_a_key_that_lacks_something_says_so_and_switches_nothing(board, request_, argument,
                                                                 key, lacks):
    getattr(board, request_)(*argument)
    before = board.history.undo_label
    board.press_room(key)
    assert board.message == lacks
    assert getattr(board.mixer.room, key) is False
    assert board.history.undo_label == before
    assert monitoring.needs(board.mixer, key) == lacks
    view = quickviews.room_view(board)
    assert (view[key], view[key + "_needs"]) == (False, lacks)


def test_what_is_on_rests_while_it_lacks_something_and_goes_on_after(board):
    mixer = board.mixer
    board.press_room("speakerb")
    board.press_room("talkback")
    board.assign_room("speakerbout", NO_OUTPUT)
    board.pick_phones(NO_OUTPUT)
    assert (mixer.room.speakerb, mixer.room.talkback) == (True, True)
    assert (monitoring.on(mixer, "speakerb"), monitoring.on(mixer, "talkback")) == (False, False)
    feeds = monitoring.feeds(mixer)
    assert (feeds[0], feeds[3]) == (Feed(MAIN_MIX, -6.0), Feed(PHONES_MIX, -10.0))
    view = quickviews.room_view(board)
    assert (view["speakerb"], view["talkback"]) == (False, False)
    board.assign_room("speakerbout", 2)
    board.pick_phones(3)
    feeds = monitoring.feeds(mixer)
    assert (feeds[0], feeds[2]) == (Feed(), Feed(MAIN_MIX, -6.0))
    assert feeds[3].sources[-1] == Source("input", 1, 0.0, 0)
    assert quickviews.room_view(board)["speakerb"] is True


def test_the_app_does_these_four_and_no_other(board):
    assert monitoring.KEYS == ("speakerb", "extinput", "mutefx", "talkback")
    with pytest.raises(ValueError, match="the app does no such thing: dim"):
        monitoring.needs(board.mixer, "dim")
    with pytest.raises(ValueError, match="no such place of the control room: mainout"):
        board.assign_room("mainout", 1)


def test_the_two_settings_of_the_app_turn_as_knobs_in_a_faders_steps(board):
    board.turn_room("extgain", 1.0)
    assert board.mixer.room.extgain == 6.0
    assert board.history.undo_label == "Ext. input gain"
    board.turn_room("extgain", 0.0)
    # The lower end is a level, as with Dim: the gain does not mute.
    assert board.mixer.room.extgain == -65.0
    board.step_room("talkdim", 1, True)
    assert board.mixer.room.talkdim == -19.5
    board.turn_room("talkdim", 1.0)
    assert board.mixer.room.talkdim == 0.0
    assert board.history.undo_label == "Talkback dim"


def test_the_control_room_panel_shows_the_four_keys_lit_and_ready(board):
    view = quickviews.room_view(board)
    for key in monitoring.KEYS:
        assert (view[key], view[key + "_needs"]) == (False, "")
    board.press_room("extinput")
    board.press_room("talkback")
    view = quickviews.room_view(board)
    assert [view[key] for key in monitoring.KEYS] == [False, True, False, True]


def test_the_strips_show_the_second_pair_and_which_of_the_two_is_silent(board):
    def roles():
        return [(view["role"], view["role_silent"])
                for view in panels.strip_views(board, "output")][:4]

    assert roles() == [("MAIN", False), ("", False), ("SPK B", True), ("PH", False)]
    board.press_room("speakerb")
    assert roles() == [("MAIN", True), ("", False), ("SPK B", False), ("PH", False)]
    board.assign_room("speakerbout", NO_OUTPUT)
    assert roles() == [("MAIN", False), ("", False), ("", False), ("PH", False)]
    # The main out itself is no second pair: it plays on, marked as before.
    board.assign_room("speakerbout", 0)
    assert roles() == [("MAIN", False), ("", False), ("", False), ("PH", False)]
    assert monitoring.feeds(board.mixer)[0] == Feed(MAIN_MIX, -6.0)
    assert [view["role_silent"] for view in panels.strip_views(board, "input")] == [False] * 12


def test_the_device_window_shows_what_the_four_are_given(board):
    view = windowviews.device_window(board)
    assert (view["speakerb_name"], view["speakerb_at"]) == ("Speakers B (5/6)", 2)
    assert (view["ext_name"], view["ext_at"]) == ("SPDIF", 6)
    assert (view["talk_name"], view["talk_at"]) == ("Mic 2", 1)
    assert windowviews.input_choices(board) == [
        "Vocal Mic", "Mic 2", "Guitar DI", "Inst 4", "Synth", "Line 7/8", "SPDIF", "AES",
        "ADAT 1/2", "ADAT 3/4", "ADAT 5/6", "ADAT 7/8", "None"]
    board.assign_room("speakerbout", NO_OUTPUT)
    board.assign_room("extsource", NO_INPUT)
    board.assign_room("talksource", 0)
    view = windowviews.device_window(board)
    assert (view["speakerb_name"], view["speakerb_at"]) == ("None", 10)
    assert (view["ext_name"], view["ext_at"]) == ("None", 12)
    assert (view["talk_name"], view["talk_at"]) == ("Vocal Mic", 0)
