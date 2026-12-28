"""Names vulture would report at 60 % confidence that are used on purpose.

The dead-code gate ran at `--min-confidence 80` until 0.6.2, and 80 is
the level at which vulture reports only what it is nearly certain of --
unreachable code after a return, an unused import. Everything below it
was invisible, and an audit then found
three functions there with no caller at all (`routes_of`,
`unreachable`, `channel_limit`) and three backend traits the docstring
promised the control flow would read and nothing read.

The gate runs at 60 now, and this file is the list of what it may see
there without failing: names that exist as a contract for the tests, or
as data a reader is meant to consult, rather than as code the runtime
calls. Each line says which. A name added here without a reason next to
it is the old blind spot coming back.

vulture reads this file as code: a name that appears in it counts as
used. `_.x` marks an attribute, a bare name a function or constant.
"""

# backend.Traits: two of three fields are documented facts, checked by
# tests/test_backend.py against recordings, and deliberately not read
# by the runtime -- the register table encodes what they state.
_.dumps_playback_matrix          # noqa: F821  -- the REESTABLISHED class
_.reports_unchanged_registers    # noqa: F821  -- why the barrier is opportunistic

# constants.startup_budget: the arithmetic tests/test_unit_file.py holds
# the unit's TimeoutStartSec against. Runtime code has no use for the
# sum; the gate does.
startup_budget                   # noqa: F821

# outcome.STATES and Outcome.applied: the public contract of a switch.
# STATES is what tests/test_profiles.py asserts is exhaustive; applied is
# the field a script branches on (README, *Profiles*).
STATES                           # noqa: F821
_.applied                        # noqa: F821

# registers.VERIFY_CLASSES and Device.supported: data the tests read.
# VERIFY_CLASSES is the closed set tests/test_registers.py checks every
# row against; supported is the "may work" bar stated in the data
# rather than in a README, and the same test holds it to its evidence.
VERIFY_CLASSES                   # noqa: F821
_.supported                      # noqa: F821

# ElementTree calls the repository index parser's DTD rejection hook. UTF-8
# and UTF-16 entity declarations are both exercised by test_repository_site.
_.doctype                        # noqa: F821

# protocol.Status and protocol.Role: the complete enums of control.h, which
# tests/test_protocol.py compares member by member. GUI is the mixer window's
# role; the backend defines the three statuses but sends none of them.
EXPIRED                          # noqa: F821
SHUTDOWN                         # noqa: F821
OVERFLOW                         # noqa: F821
GUI                              # noqa: F821

# protocol's backend clocks and client count: what control.c enforces,
# compared with it by tests/test_protocol.py. LEASE_IDLE bounds the
# client's heartbeat there; the others are stated for readers of the
# protocol, since nothing on this side can change them.
CLIENTS                          # noqa: F821
HELLO_TIMEOUT                    # noqa: F821
LEASE_IDLE                       # noqa: F821
LEASE_TOTAL                      # noqa: F821
REFRESH_WINDOW                   # noqa: F821

# usb_midi_words: every register word of a capture, both directions, with its
# parity; the probes read only the host's messages (bulks), and
# tests/test_usb_midi_words.py holds the decoder to both directions through it.
register_words                   # noqa: F821

# The desktop app's window (oscmix_desk_app.adapter): properties declared
# in the .slint files, which the toolkit reads when the window opens.
_.start_width                    # noqa: F821  -- the size the window opens with
_.start_height                   # noqa: F821  -- likewise
_.least_width                    # noqa: F821  -- the smallest size it can have
_.least_height                   # noqa: F821  -- likewise
_.most_width                     # noqa: F821  -- the largest until it stands
_.most_height                    # noqa: F821  -- likewise
_.presets                        # noqa: F821  -- the names in a panel's preset list
_.reverb_types                   # noqa: F821  -- the choices of the reverb's type list
_.echo_types                     # noqa: F821  -- the choices of the echo's type list
_.echo_highcuts                  # noqa: F821  -- the choices of the echo's high cut
_.room_marks                     # noqa: F821  -- the lines of the room correction's plot
_.key_pressed_anywhere           # noqa: F821  -- the window's request for a key no control took
_.menu_asked                     # noqa: F821  -- the window's request for a strip's menu
_.strip_menu_x                   # noqa: F821  -- where in the window that menu opens
_.strip_menu_y                   # noqa: F821  -- likewise
_.desk_lines                     # noqa: F821  -- the lines of the desk's window that show
_.deskfile_lines                 # noqa: F821  -- the list of the desk's files

# The desktop app's channel values (oscmix_desk_app.processing): fields a
# knob reads and writes by the name its row of PARAMETERS gives, which is
# a string, so no use of the field itself is written anywhere.
_.attack                         # noqa: F821
_.maxgain                        # noqa: F821
_.headroom                       # noqa: F821
_.risetime                       # noqa: F821
_.fx                             # noqa: F821
_.roomdelay                      # noqa: F821
_.volumecal                      # noqa: F821

# The same for the two effects (oscmix_desk_app.effects): their knobs are
# rows of its PARAMETERS, and the echo's high cut is set by a list that
# names the field as a string.
_.predelay                       # noqa: F821
_.highcut                        # noqa: F821
_.highdamp                       # noqa: F821
_.smooth                         # noqa: F821
_.roomscale                      # noqa: F821
_.feedback                       # noqa: F821

# urllib calls it by its name when GitHub sends the question for the
# latest release on (oscmix_desk_app.updates.ask).
_.redirect_request               # noqa: F821
