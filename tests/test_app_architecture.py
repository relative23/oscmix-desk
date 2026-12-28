"""The shape of the desktop app's package.

The service runs on the standard library alone and must stay that way,
so the app is a package of its own that the service never imports.
Inside it the toolkit is confined to one module: Slint's Python API is a
beta, and what changes with it should change in one file. The service is
confined to three modules, the line to the interface, the reading of the
desk it applies and the operations on the desks, and to the modules of it
that are listed here for each. The
window's own files keep their colours in one place and compile without a
remark.
"""

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest
from app_window import AVAILABLE, REASON, headless_environment
from support import PROJECT_ROOT

APP = PROJECT_ROOT / "src" / "oscmix_desk_app"
CORE = PROJECT_ROOT / "src" / "oscmix_desk"
UI = APP / "ui"
#: The one module that may import the toolkit.
TOOLKIT_MODULE = "adapter"
#: The modules that may import the service, and what each may use of it.
#: The line to the interface: the checked connection of a window, the
#: desk's configuration and where it lies, the reading of what the backend
#: delivers, and the look at why no backend is there, with the name of the
#: unit that would run one. The desk: which desk is in effect, the plan an
#: apply writes by, the rules of who keeps a difference, and which key of the
#: desk's file declares a register. The operations: a switch, a switch back
#: to routing.conf, a reload, a save of one value into the desk's file and
#: of the interface as a profile, a desk's file opened, checked and saved as
#: text, what the interface holds and the desk does not say, and their
#: outcome; the example's desks are the same functions on texts of its own.
#: The line notes what the backend took as the service's journal notes a
#: write.
SERVICE_PARTS = {
    "link": {"backend", "config", "constants", "diagnostics", "errors", "guiclient", "journal",
             "osc", "paths", "process", "protocol"},
    "colours": {"colours"},
    "deskstate": {"autogain", "config", "deskadd", "deskedit", "devices", "errors", "marker",
                  "model", "osc", "paths", "profiles", "reconcile", "registers"},
    "deskfacts": {"base", "conftext", "constants", "devices", "model", "registers", "remoteconf"},
    "deskextras": {"deskadd", "devices", "model", "reconcile", "registers"},
    "deskexample": {"config", "deskadd", "deskedit", "deskfiles", "deskfolder", "errors", "marker",
                    "paths", "profiles"},
    "deskops": {"deskadd", "deskedit", "deskfiles", "deskfolder", "discovery", "errors",
                "journal", "log", "outcome", "paths", "process", "profiles", "reads"},
    "written": {"config", "discovery", "errors", "journal", "paths"},
}
#: Which of the app's modules a module may import. A module absent from a
#: list is forbidden, so a new dependency is an edit here.
ALLOWED = {
    "__init__": set(),
    "values": set(),
    "curves": set(),
    "startup": set(),
    "screens": set(),
    "waylandscreen": {"screens"},
    "x11screen": {"screens"},
    "windowsize": {"screens"},
    "opening": {"screens", "waylandscreen", "x11screen"},
    "about": {"startup"},
    "knobs": {"values"},
    "processing": {"curves", "knobs", "values"},
    "effects": {"knobs"},
    "controlroom": {"knobs", "values"},
    "roomeq": {"curves", "knobs", "processing"},
    "handles": {"curves", "processing", "roomeq"},
    "mixer": {"controlroom", "effects", "knobs", "processing", "roomeq", "values"},
    "monitoring": {"controlroom", "mixer", "values"},
    "wire": {"effects", "mixer", "monitoring", "processing", "roomeq", "values"},
    "reports": {"controlroom", "effects", "mixer", "processing", "roomeq", "values", "wire"},
    "link": set(),
    "standins": set(),
    "device": set(),
    "recorder": set(),
    "transport": {"recorder"},
    "recorderfiles": {"recorder"},
    "keptdesk": {"board", "colours", "mixer", "playbackmix", "wire"},
    "preferences": {"board", "boardparts", "controlroom", "keptdesk", "knobs", "mixer"},
    "pairs": {"mixer", "reports", "wire"},
    "readback": {"wire"},
    "written": {"wire"},
    "session": {"board", "device", "link", "mixer", "pairs", "preferences", "readback",
                "recorder", "reports", "standins", "values", "wire", "written"},
    "history": {"mixer"},
    "matrix": {"mixer", "values"},
    "boardparts": {"controlroom", "effects", "knobs", "matrix", "mixer", "monitoring",
                   "pairs", "processing"},
    "recorderkeys": {"boardparts", "recorderfiles", "transport"},
    "deskstate": {"values"},
    "deskview": {"deskstate"},
    "deskops": {"deskstate", "deskview", "wire"},
    "deskline": {"deskstate", "device", "mixer", "reports", "wire"},
    "deskpages": {"deskstate", "deskview"},
    "optionkeys": {"deskline", "deskops", "device", "recorderkeys", "transport", "wire"},
    "deskkeys": {"boardparts", "deskline", "deskops", "deskpages", "deskstate", "deskview",
                 "device", "mixer", "monitoring", "reports", "wire"},
    "deskcapture": {"deskkeys", "deskops", "wire"},
    "deskextras": {"deskcapture", "deskkeys", "deskops", "deskview"},
    "deskexample": {"deskops", "deskstate", "deskview", "wire"},
    "deskeditor": {"deskextras", "deskkeys", "deskops", "deskstate"},
    "deskfolderkeys": {"deskeditor", "deskkeys", "deskops", "deskstate"},
    "deskfacts": set(),
    "settingsform": {"deskfacts", "device"},
    "desksettings": {"deskeditor", "deskfacts", "deskfolderkeys", "deskops", "deskstate",
                     "settingsform"},
    "colours": {"boardparts", "deskkeys", "mixer"},
    "playbackmix": {"boardparts", "history", "mixer", "values"},
    "updates": set(),
    "updaterun": set(),
    "installing": {"updaterun", "updates"},
    "updatekeys": {"boardparts", "deskkeys", "installing", "updates"},
    "typed": {"boardparts", "controlroom", "effects", "knobs", "matrix", "mixer", "values"},
    "board": {"boardparts", "colours", "desksettings", "handles", "history", "mixer",
              "optionkeys", "pairs", "playbackmix", "processing", "roomeq", "typed", "updatekeys",
              "values"},
    "meters": {"board", "mixer", "values"},
    "channelviews": {"board", "curves", "handles", "knobs", "mixer", "processing", "values"},
    "quickviews": {"board", "effects", "knobs", "mixer", "monitoring", "values"},
    "matrixviews": {"board", "matrix", "mixer", "values"},
    "windowviews": {"board", "boardparts", "controlroom", "device", "effects", "knobs",
                    "mixer", "recorderfiles", "transport", "values"},
    "roomviews": {"board", "channelviews", "curves", "knobs", "mixer", "roomeq"},
    "commands": {"board", "boardparts", "colours", "deskeditor", "deskview"},
    "panels": {"board", "channelviews", "colours", "mixer", "quickviews", "recorder", "transport"},
    "demo": {"board", "controlroom", "curves", "deskexample", "deskops", "effects", "mixer",
             "processing", "roomeq", "values", "wire"},
    "adapter": {"about", "board", "channelviews", "commands", "device", "effects",
                "matrixviews", "meters", "mixer", "panels", "processing", "quickviews",
                "roomviews", "screens", "session", "startup", "windowsize",
                "windowviews"},
    "__main__": {"adapter", "board", "demo", "deskops", "installing", "link", "opening",
                 "preferences", "reports", "screens", "session", "standins", "startup",
                 "updates", "windowsize", "written"},
}


def modules(package: Path) -> list[Path]:
    return sorted(package.glob("*.py"))


def imports(path: Path) -> tuple[set[str], set[str]]:
    """The modules a file imports: those of its own package, and all others."""
    own: set[str] = set()
    other: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                names = [node.module] if node.module else [alias.name for alias in node.names]
                own.update(name.split(".")[0] for name in names)
            elif node.module:
                other.add(node.module.split(".")[0])
        elif isinstance(node, ast.Import):
            other.update(alias.name.split(".")[0] for alias in node.names)
    return own, other


def test_every_module_of_the_app_is_placed_in_the_layering():
    assert {path.stem for path in modules(APP)} == set(ALLOWED)


@pytest.mark.parametrize("path", modules(APP), ids=lambda path: path.stem)
def test_a_module_imports_only_its_declared_layer(path):
    own, _ = imports(path)
    assert own == ALLOWED[path.stem], (
        "%s imports %s of the app; the layering allows %s" % (
            path.name, sorted(own), sorted(ALLOWED[path.stem])))


def service_parts(path: Path) -> set[str]:
    """The modules of the service a file imports; the package alone counts
    as a part with no name."""
    parts: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        names: list[str] = []
        if isinstance(node, ast.ImportFrom) and not node.level and node.module:
            names = [node.module]
            if node.module == "oscmix_desk":
                names = ["oscmix_desk.%s" % alias.name for alias in node.names]
        elif isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        for name in names:
            if name.split(".")[0] == "oscmix_desk":
                parts.add(".".join(name.split(".")[1:]))
    return parts


@pytest.mark.parametrize("path", modules(APP), ids=lambda path: path.stem)
def test_only_the_adapter_knows_the_toolkit(path):
    _, other = imports(path)
    foreign = {name for name in other if name not in sys.stdlib_module_names}
    assert foreign - {"oscmix_desk"} == ({"slint"} if path.stem == TOOLKIT_MODULE else set())


@pytest.mark.parametrize("path", modules(APP), ids=lambda path: path.stem)
def test_only_the_line_to_the_interface_and_the_desk_s_modules_use_the_service(path):
    # A part of the service the app comes to need is an edit here.
    assert service_parts(path) == SERVICE_PARTS.get(path.stem, set())


def test_a_use_of_the_service_is_seen_however_it_is_written(tmp_path):
    written = tmp_path / "module.py"
    written.write_text("import oscmix_desk\nimport oscmix_desk.status as s\n"
                       "from oscmix_desk import verify, desk\nfrom oscmix_desk.osc import x\n"
                       "def late():\n    from oscmix_desk.reload import y\n"
                       "from . import link\nimport os.path\n")
    assert service_parts(written) == {"", "status", "verify", "desk", "osc", "reload"}


@pytest.mark.parametrize("path", modules(CORE), ids=lambda path: path.stem)
def test_the_service_never_imports_the_app(path):
    _, other = imports(path)
    assert not {"oscmix_desk_app", "slint"} & other


def asked_of_the_session(path: Path) -> set[str]:
    """What a module asks of the session it was given: every name read on
    ``session`` and on ``self._session``."""
    asked = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Attribute):
            holder = node.value
            if (isinstance(holder, ast.Name) and holder.id == "session") or (
                    isinstance(holder, ast.Attribute) and holder.attr == "_session"):
                asked.add(node.attr)
    return asked


def test_the_window_asks_of_a_session_what_the_package_checks_stand_in_offers():
    # The package qualification shows the installed window with a stand-in for
    # the session (tests/package_app_late.py), and nothing in this suite runs
    # it: a new question of the window to its session would fail only there.
    stand_in = next(node for node in ast.parse(
        (PROJECT_ROOT / "tests" / "package_app_late.py").read_text()).body
        if isinstance(node, ast.ClassDef) and node.name == "Late")
    offered = {part.name for part in stand_in.body
               if isinstance(part, ast.FunctionDef) and not part.name.startswith("_")}
    asked = {"flush", "read_again", "start_service", "tick"}
    assert asked_of_the_session(APP / "adapter.py") == asked
    assert offered == asked


@pytest.mark.parametrize("path", modules(APP), ids=lambda path: path.stem)
def test_every_module_of_the_app_says_what_it_is(path):
    assert ast.get_docstring(ast.parse(path.read_text())), "%s has no docstring" % path.name


def slint_files() -> list[Path]:
    return sorted(UI.glob("*.slint"))


def test_the_window_is_made_of_the_expected_files():
    assert [path.name for path in slint_files()] == [
        "aboutwindow.slint", "actions.slint", "app.slint", "cellbar.slint", "chooser.slint",
        "deskacts.slint", "deskfiles.slint",
        "desklines.slint", "deskpages.slint", "desksettings.slint", "deskwindow.slint",
        "devicefacts.slint",
        "dynamics.slint",
        "editor.slint",
        "effects.slint", "effectswindow.slint", "eq.slint", "eqplot.slint", "fader.slint",
        "fileswindow.slint",
        "key.slint", "knob.slint", "matrix.slint", "menubar.slint", "meter.slint",
        "namefield.slint",
        "panel.slint", "plates.slint", "playbackwindow.slint", "plot.slint", "recorder.slint",
        "room.slint", "roomwindow.slint", "row.slint", "scale.slint", "settings.slint",
        "settingswindows.slint", "sidebar.slint", "sidekeys.slint", "statusbar.slint",
        "strip.slint", "tokens.slint", "toolbar.slint", "transfer.slint", "typein.slint",
            "updatewindow.slint",
        "wheel.slint", "window.slint", "windows.slint"]
    assert (UI / "slint-project.json").is_file()


@pytest.mark.parametrize("path", [p for p in slint_files() if p.name != "tokens.slint"],
                         ids=lambda path: path.stem)
def test_a_component_writes_no_colour_of_its_own(path):
    # A colour written into a component is a colour no theme can change.
    literals = re.findall(r"#[0-9a-fA-F]{3,8}\b", path.read_text())
    assert literals == [], "%s holds the colours %s; they belong in tokens.slint" % (
        path.name, literals)


#: The measures in pixels of the screen: the sizes a window may have, the rule that
#: draws everything by them, and the way a hand goes to turn a knob.
IN_PIXELS = {"app.slint": {"1700", "1000", "840", "672", "2147483648"},
             "scale.slint": {"960", "52"}, "knob.slint": {"200"}}


@pytest.mark.parametrize("path", slint_files(), ids=lambda path: path.stem)
def test_a_part_of_the_window_is_measured_in_rem(path):
    # A part in px would keep its size while everything beside it grows with the window.
    code = re.sub(r"//.*", "", path.read_text())
    written = set(re.findall(r"([\d.]+)px\b", code)) - {"0", "1"}
    assert written == IN_PIXELS.get(path.name, set())


@pytest.mark.parametrize("path", slint_files(), ids=lambda path: path.stem)
def test_every_window_file_says_what_it_is(path):
    assert path.read_text().startswith("// "), "%s does not open with a comment" % path.name


@pytest.mark.skipif(not AVAILABLE, reason=REASON)
def test_the_window_files_compile_without_a_remark():
    # Slint reports what it would rather see written differently (a
    # deprecated name, a binding that repeats the default). None is left.
    script = ("import logging, sys; logging.basicConfig(level=logging.DEBUG, stream=sys.stdout, "
              "format='%(message)s'); import slint; slint.load_file(sys.argv[1])")
    done = subprocess.run([sys.executable, "-c", script, str(UI)], env=headless_environment(),
                          capture_output=True, text=True, timeout=60, check=False)
    said = [line for line in (done.stdout + done.stderr).splitlines()
            if line and "MCP server listening" not in line]
    assert done.returncode == 0, said
    assert said == []
