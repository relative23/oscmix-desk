"""The shape of the desktop app's package.

The service runs on the standard library alone and must stay that way,
so the app is a package of its own that the service never imports.
Inside it the toolkit is confined to one module: Slint's Python API is a
beta, and what changes with it should change in one file. The window's
own files keep their colours in one place and compile without a remark.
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
#: Which of the app's modules a module may import. A module absent from a
#: list is forbidden, so a new dependency is an edit here.
ALLOWED = {
    "__init__": set(),
    "values": set(),
    "curves": set(),
    "startup": set(),
    "knobs": {"values"},
    "processing": {"curves", "knobs", "values"},
    "effects": {"knobs"},
    "controlroom": {"knobs", "values"},
    "roomeq": {"curves", "knobs", "processing"},
    "handles": {"curves", "processing", "roomeq"},
    "mixer": {"controlroom", "effects", "knobs", "processing", "roomeq", "values"},
    "monitoring": {"controlroom", "mixer", "values"},
    "history": {"mixer"},
    "matrix": {"mixer", "values"},
    "boardparts": {"controlroom", "effects", "knobs", "matrix", "mixer", "monitoring",
                   "processing"},
    "board": {"boardparts", "handles", "history", "mixer", "processing", "roomeq", "values"},
    "meters": {"board", "mixer"},
    "channelviews": {"board", "curves", "handles", "knobs", "mixer", "processing", "values"},
    "quickviews": {"board", "controlroom", "effects", "knobs", "mixer", "monitoring",
                   "values"},
    "matrixviews": {"board", "controlroom", "matrix", "mixer", "values"},
    "windowviews": {"board", "boardparts", "controlroom", "effects", "knobs", "mixer",
                    "values"},
    "roomviews": {"board", "channelviews", "curves", "knobs", "mixer", "roomeq"},
    "commands": {"board", "boardparts"},
    "panels": {"board", "channelviews", "mixer", "quickviews"},
    "demo": {"board", "controlroom", "curves", "effects", "mixer", "processing", "roomeq",
             "values"},
    "adapter": {"board", "channelviews", "commands", "effects", "matrixviews", "meters",
                "mixer", "panels", "processing", "quickviews", "roomviews", "windowviews"},
    "__main__": {"adapter", "demo", "startup"},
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


@pytest.mark.parametrize("path", modules(APP), ids=lambda path: path.stem)
def test_only_the_adapter_knows_the_toolkit(path):
    _, other = imports(path)
    foreign = {name for name in other if name not in sys.stdlib_module_names}
    assert foreign == ({"slint"} if path.stem == TOOLKIT_MODULE else set())


@pytest.mark.parametrize("path", modules(APP), ids=lambda path: path.stem)
def test_the_app_does_not_reach_into_the_service_yet(path):
    # The window shows example data so far. When it talks to the interface,
    # the modules it may use of the service are listed here, one by one.
    _, other = imports(path)
    assert "oscmix_desk" not in other


@pytest.mark.parametrize("path", modules(CORE), ids=lambda path: path.stem)
def test_the_service_never_imports_the_app(path):
    _, other = imports(path)
    assert not {"oscmix_desk_app", "slint"} & other


@pytest.mark.parametrize("path", modules(APP), ids=lambda path: path.stem)
def test_every_module_of_the_app_says_what_it_is(path):
    assert ast.get_docstring(ast.parse(path.read_text())), "%s has no docstring" % path.name


def slint_files() -> list[Path]:
    return sorted(UI.glob("*.slint"))


def test_the_window_is_made_of_the_expected_files():
    assert [path.name for path in slint_files()] == [
        "actions.slint", "app.slint", "cellbar.slint", "chooser.slint", "dynamics.slint",
        "effects.slint", "effectswindow.slint", "eq.slint", "eqplot.slint", "fader.slint",
        "key.slint", "knob.slint", "matrix.slint", "menubar.slint", "meter.slint",
        "panel.slint", "plot.slint",
        "room.slint", "roomwindow.slint", "row.slint", "settings.slint",
        "settingswindows.slint", "sidebar.slint", "sidekeys.slint", "statusbar.slint",
        "strip.slint", "tokens.slint", "toolbar.slint", "transfer.slint", "window.slint",
        "windows.slint"]
    assert (UI / "slint-project.json").is_file()


@pytest.mark.parametrize("path", [p for p in slint_files() if p.name != "tokens.slint"],
                         ids=lambda path: path.stem)
def test_a_component_writes_no_colour_of_its_own(path):
    # A colour written into a component is a colour no theme can change.
    literals = re.findall(r"#[0-9a-fA-F]{3,8}\b", path.read_text())
    assert literals == [], "%s holds the colours %s; they belong in tokens.slint" % (
        path.name, literals)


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
