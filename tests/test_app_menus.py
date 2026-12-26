"""The menu bar and the keys of the app in its window, driven by pointer
and key events without a display.

Every test starts from the example desk in a window of its own.
"""

import contextlib
import time
import urllib.error

import pytest
from app_window import (
    AVAILABLE,
    DOWN,
    ESCAPE,
    F2,
    F11,
    REASON,
    RETURN,
    RIGHT,
    UP,
    running,
)

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

MENUS = ("File", "Edit", "View", "Desk", "Mixer", "Device", "Window", "Help")


@pytest.fixture
def window():
    with running() as shown:
        yield shown


def value(window, name):
    return window.named(name).value


def choose(window, menu, line):
    """Open a menu and press one of its lines."""
    window.click(window.named("%s menu" % menu))
    window.click(window.named("%s menu: %s" % (menu, line)))


def test_the_menu_bar_stands_above_the_toolbar_with_its_eight_menus(window):
    bar, tools = window.named("Menu bar"), window.named("Toolbar")
    assert (bar.x, bar.y, bar.width) == (0, 0, window.width)
    assert tools.y == bar.bottom
    titles = [window.named("%s menu" % title) for title in MENUS]
    assert [title.x for title in titles] == sorted(title.x for title in titles)
    for title in titles:
        assert bar.y <= title.y
        assert title.bottom <= bar.bottom
    # A closed menu shows none of its lines.
    assert not window.has("File menu: Quit")


def test_a_line_of_a_menu_does_its_command_and_the_menu_closes(window):
    choose(window, "View", "Matrix")
    assert window.has("Matrix")
    assert not window.has("View menu: Mixer")
    window.click(window.named("View menu"))
    assert window.named("View menu: Matrix").checked is True
    assert window.named("View menu: Mixer").checked is False
    assert window.named("View menu: Matrix").value == "X"
    window.click(window.named("View menu: Mixer"))
    assert not window.has("Matrix")
    assert window.has("Vocal Mic send")


def test_undo_in_the_menu_says_what_it_would_do_and_waits_while_there_is_nothing(window):
    window.click(window.named("Edit menu"))
    undo = window.named("Edit menu: Undo")
    assert (undo.enabled, undo.value) == (False, "Ctrl+Z")
    window.click(undo)
    assert window.has("Edit menu: Undo") is False
    window.scroll(window.named("Out 3/4 volume"), up=True)
    window.click(window.named("Edit menu"))
    undo = window.named("Edit menu: Undo Out 3/4 volume")
    assert undo.enabled is True
    window.click(undo)
    assert value(window, "Out 3/4 volume") == "\u221210.0"
    window.click(window.named("Edit menu"))
    assert window.named("Edit menu: Redo Out 3/4 volume").enabled is True
    assert window.named("Edit menu: Undo").enabled is False


def test_the_mixer_menu_recalls_a_snapshot_and_tells_a_layout_from_it(window):
    window.click(window.named("Mixer menu"))
    assert window.named("Mixer menu: Snapshot Tracking").checked is True
    assert window.named("Mixer menu: Layout Tracking").checked is False
    assert window.named("Mixer menu: Snapshot Snapshot 5").enabled is False
    assert window.named("Mixer menu: Snapshot Mixing").value == "Ctrl+2"
    window.click(window.named("Mixer menu: Snapshot Mixing"))
    assert value(window, "Monitors volume") == "\u22129.0"
    choose(window, "Mixer", "Layout Tracking")
    assert not window.has("Mic 2")
    choose(window, "Mixer", "Show all channels")
    assert window.has("Mic 2")


def test_the_menus_open_the_windows_and_the_window_menu_lists_them(window):
    choose(window, "Mixer", "Effects\u2026")
    choose(window, "Device", "Control room settings\u2026")
    assert window.named("Device").description == "in front"
    window.click(window.named("Window menu"))
    assert window.named("Window menu: Device").checked is True
    assert window.named("Window menu: Effects: reverb and echo").checked is False
    window.click(window.named("Window menu: Effects: reverb and echo"))
    assert window.named("Effects: reverb and echo").description == "in front"
    choose(window, "File", "Close window")
    assert not window.has("Effects: reverb and echo")
    assert window.has("Device")
    choose(window, "Window", "Close all windows")
    assert not window.has("Device")
    window.click(window.named("Window menu"))
    assert window.named("Window menu: No open windows").enabled is False


def test_the_help_menu_opens_the_list_of_keys(window):
    choose(window, "Help", "Keyboard and mouse")
    frame = window.named("Keyboard and mouse")
    assert window.inside(frame, "Ctrl+Z").value == "Undo"
    assert window.inside(frame, "Ctrl+1 \u2026 Ctrl+8").value == "Recall snapshot 1 to 8"
    assert window.inside(frame, "Double-click a fader").value == "0 dB"
    keyboard, pointer = window.inside(frame, "Keyboard"), window.inside(frame, "Pointer")
    assert keyboard.bottom < pointer.y
    assert pointer.bottom < frame.bottom
    # Seventeen lines of keys in one card, thirteen of the pointer in the other.
    rows = window.of_kind("KeyRow")
    for card, count in ((keyboard, 17), (pointer, 13)):
        inside = [row for row in rows if card.y < row.y and row.bottom < card.bottom]
        assert len(inside) == count
        assert [row.y for row in inside] == sorted(row.y for row in inside)
        for row in inside:
            assert card.x < row.x
            assert row.right < card.right
    assert len(rows) == 30


def test_the_list_of_keys_fits_the_smallest_window():
    with running(width=840, height=672) as small:
        choose(small, "Help", "Keyboard and mouse")
        frame = small.named("Keyboard and mouse")
        assert frame.x >= 0
        assert frame.y >= small.named("Toolbar").bottom
        assert frame.right <= small.width
        # Its room ends above the status bar.
        assert frame.bottom <= small.named("Status bar").y


def test_the_help_menu_shows_the_notices_of_the_app_and_its_license():
    # The smallest window: the notices must be read whole there too.
    with running(width=840, height=672) as small:
        choose(small, "Help", "About oscmix-desk")
        frame = small.named("About oscmix-desk")
        assert frame.y >= small.named("Toolbar").bottom
        assert frame.bottom <= small.named("Status bar").y
        assert frame.right <= small.width
        for card in ("oscmix-desk", "License", "Parts under other licenses", "License texts"):
            shown = small.inside(frame, card)
            assert frame.x < shown.x
            assert shown.bottom < frame.bottom
        copyright_line = small.inside(frame, "Copyright (C) 2026 oscmix-desk contributors")
        people = small.inside(frame, "Contributors: Simon Buttadauro (relative23)")
        assert copyright_line.bottom <= people.y
        assert people.bottom < small.inside(frame, "License").y
        backend = small.inside(
            frame, "contributors: Michael Forney, meg33, David Honour, Simon Buttadauro "
            "(relative23).")
        assert small.inside(frame, "Parts under other licenses").y < backend.y
        assert backend.bottom < small.inside(frame, "License texts").y
        warranty = small.inside(frame, "MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.")
        assert warranty.bottom < small.inside(frame, "Parts under other licenses").y


def test_the_about_window_shows_the_maker_and_opens_the_project_s_addresses():
    with running(width=840, height=672) as small:
        choose(small, "Help", "About oscmix-desk")
        card = small.inside(small.named("About oscmix-desk"), "oscmix-desk")
        maker = small.named("by relative23")
        page = small.named("GitHub: github.com/relative23/oscmix-desk")
        support = small.named("Support: github.com/relative23/oscmix-desk/issues")
        # The logo stands beside the lines, not over them, and is drawn: the
        # ground of its tile, the red bar in the tile and the one behind the word,
        # at seven eighths of their size as everything in the smallest window.
        assert small.inside(card, "Contributors: Simon Buttadauro (relative23)").right <= maker.x
        assert support.right <= maker.x
        assert maker.right < card.right
        assert maker.bottom < page.y
        picture = small.picture()
        place = [(x, y) for x in range(round(maker.x), round(maker.right))
                 for y in range(round(maker.y), round(maker.bottom))]
        red = [x for x, y in place
               if picture.pixel(x, y)[0] - picture.pixel(x, y)[2] > 80]
        assert sum(picture.pixel(x, y) == (0xe8, 0xe6, 0xe3) for x, y in place) > 700
        assert sum(x < maker.x + 40 for x in red) > 35
        assert sum(x > maker.x + 92 for x in red) > 45
        assert page.bottom <= support.y
        assert support.bottom < card.bottom
        # An address is underlined under the pointer, and a press opens it.
        def underlined(link):
            shown = small.picture()
            return max(sum(shown.pixel(x, round(link.bottom) - up) == (0x6a, 0xaa, 0xf0)
                           for x in range(round(link.x), round(link.right))) for up in (1, 2))
        assert underlined(support) < 20
        small.point(support.x + 100, support.y + 9)
        assert underlined(support) > 175
        opened = "Opening https://github.com/relative23/oscmix-desk%s in the browser"
        def said():
            return small.named("Status message").value
        small.click(support)
        assert said() == opened % "/issues"
        small.click(page)
        assert said() == opened % ""
        # The address that has the keyboard opens with Return and the space
        # bar, and an assistive tool opens one by its action.
        for step in (lambda: small.key(RETURN), lambda: small.key(" ")):
            small.act(support)
            assert said() == opened % "/issues"
            step()
            assert said() == opened % ""


def test_an_open_menu_takes_the_arrow_keys_return_and_escape(window):
    window.click(window.named("View menu"))
    window.key(DOWN)
    window.key(DOWN)
    window.key(RETURN)
    assert window.has("Matrix")
    assert not window.has("View menu: Mixer")
    # Up from nowhere is the last line; lines that wait are passed over.
    window.click(window.named("Edit menu"))
    window.key(UP)
    window.key(RETURN)
    assert window.has("Preferences")
    window.click(window.named("File menu"))
    assert window.has("File menu: Quit")
    window.key(ESCAPE)
    assert not window.has("File menu: Quit")
    # Escape closed the menu and nothing else.
    assert window.has("Preferences")


def test_x_switches_between_the_mixer_and_the_matrix(window):
    window.key("x")
    assert window.has("Matrix")
    assert window.named("Show the matrix").checked is True
    window.key("X", shift=True)
    assert not window.has("Matrix")


def test_undo_and_redo_have_their_keys(window):
    window.scroll(window.named("Out 3/4 volume"), up=True)
    window.key("z", control=True)
    assert value(window, "Out 3/4 volume") == "\u221210.0"
    window.key("z", control=True, shift=True)
    assert value(window, "Out 3/4 volume") == "\u22129.5"
    window.key("z", control=True)
    window.key("y", control=True)
    assert value(window, "Out 3/4 volume") == "\u22129.5"


def test_the_keys_of_the_selected_strip_mute_solo_move_and_go_on(window):
    window.click(window.named("Guitar DI select"))
    window.key("m")
    window.key("s")
    assert window.named("Guitar DI mute").checked is True
    assert window.named("Guitar DI solo").checked is True
    window.key(UP)
    assert value(window, "Guitar DI send") == "\u22128.5"
    assert window.named("Undo").description == "Undo Guitar DI send"
    window.key(RIGHT)
    assert window.named("Inst 4 select").checked is True
    assert window.named("Guitar DI select").checked is False
    window.key(DOWN)
    assert value(window, "Inst 4 send") == "\u2212\u221e"
    assert value(window, "Guitar DI send") == "\u22128.5"


def test_a_control_under_the_hand_keeps_the_arrow_keys_to_itself(window):
    window.click(window.named("Guitar DI select"))
    # The knob takes the keyboard: the arrow turns it, not the fader.
    window.click(window.named("Guitar DI pan"))
    window.key(UP)
    assert value(window, "Guitar DI pan") == "R5"
    assert value(window, "Guitar DI send") == "\u22129.0"
    # A letter is no key of a knob: it reaches the app.
    window.key("m")
    assert window.named("Guitar DI mute").checked is True
    # Choosing the strip again gives the arrow keys back to the strip.
    window.click(window.named("Guitar DI select"))
    window.key(UP)
    assert value(window, "Guitar DI send") == "\u22128.5"
    assert value(window, "Guitar DI pan") == "R5"


def test_typing_a_name_is_not_taken_for_the_apps_keys(window):
    window.click(window.named("Mic 2 select"))
    window.click(window.named("Mic 2 settings panel"))
    window.click(window.named("Mic 2 name"))
    for sign in "xms":
        window.key(sign)
    window.key(RETURN)
    assert window.has("Mic 2xms select")
    assert not window.has("Matrix")
    assert window.named("Mic 2xms mute").checked is False
    assert window.named("Mic 2xms solo").checked is False


def test_f2_asks_for_the_name_of_the_selected_channel(window):
    window.key(F2)
    assert not window.has("Mic 2 Settings")
    window.click(window.named("Mic 2 select"))
    window.key(F2)
    assert window.has("Mic 2 Settings")
    # The name field has the keyboard with the whole name chosen: what
    # is typed takes the name's place.
    for sign in "Kick":
        window.key(sign)
    window.key(RETURN)
    assert window.has("Kick select")
    assert window.has("Kick Settings")
    assert not window.has("Mic 2 select")


def test_the_settings_of_a_channel_are_copied_and_pasted_by_key(window):
    window.click(window.named("Vocal Mic select"))
    window.key("c", control=True)
    window.click(window.named("Mic 2 select"))
    assert window.named("Mic 2 EQ panel").description == "off"
    window.key("v", control=True)
    assert window.named("Mic 2 EQ panel").description == "on"
    assert window.named("Mic 2 dynamics panel").description == "on"
    assert window.named("Undo").description == "Undo Paste settings to Mic 2"
    choose(window, "Edit", "Reset channel")
    assert window.named("Mic 2 EQ panel").description == "off"
    assert window.named("Undo").description == "Undo Reset Mic 2"


def test_the_keys_open_close_and_leave(window):
    window.key(",", control=True)
    assert window.has("Preferences")
    window.key("2", control=True)
    assert value(window, "Monitors volume") == "\u22129.0"
    window.click(window.named("Effects window"))
    window.key("w", control=True)
    assert not window.has("Effects: reverb and echo")
    assert window.has("Preferences")
    # Escape ends choosing a group first, and then closes the window.
    window.click(window.named("Choose a group, then click the strips that belong to it"))
    window.key(ESCAPE)
    assert window.named("Choose a group, then click the strips that belong to it").checked is False
    assert window.has("Preferences")
    window.key(ESCAPE)
    assert not window.has("Preferences")


def test_f11_asks_for_the_full_screen_and_the_menu_shows_it(window):
    window.key(F11)
    window.click(window.named("View menu"))
    assert window.named("View menu: Full screen").checked is True
    window.click(window.named("View menu: Full screen"))
    window.click(window.named("View menu"))
    assert window.named("View menu: Full screen").checked is False


def answers(window):
    """Whether the app still answers."""
    try:
        window.picture()
    except (urllib.error.URLError, ConnectionError, OSError):
        return False
    return True


def test_quit_ends_the_app(window):
    assert answers(window)
    # The app may be gone before the keys are let go.
    with contextlib.suppress(urllib.error.URLError, ConnectionError, OSError):
        window.key("q", control=True)
    for _ in range(100):
        if not answers(window):
            break
        time.sleep(0.05)
    assert not answers(window)
