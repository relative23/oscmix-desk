"""The fourth link: the shipped series is the one with patch 0022 without its files under gtk/.

The upstream GTK mixer is no longer built, so the series no longer patches it. What the patches
changed under gtk/ is kept in patches/retired/, and with it each patch of the series before
can be put together again and held to its hash: nothing but files under gtk/ left the series.
"""

import json

import pytest
import series_carry
from series_carry import (
    LINKS,
    held,
    manifest_for,
    named,
    records,
    rejoined,
    sections,
    sha,
    shipped_manifest,
)
from support import repo_file

SHIPPED = shipped_manifest()
LINK = LINKS[3]
WITH_0022 = "55b54cdf99ece9879014a08ab32a1ad0c2eb51ec20dd62af3b92485a2dda91c2"
WITHOUT_GTK = "101fba8d9a4dafa3c7b915710b110574d360f126ada87f177cfce3dd2fafae52"
#: The four patches of the series with 0022 that changed a file under gtk/, by their hashes.
BEFORE = {
    "0003-coordinated-backend-and-gtk.patch":
        "2375fae9b29a231754a84c2adbc8ea57c1e188e742b0938740494ca60e50f9c3",
    "0005-identify-the-exact-backend-and-gtk-build.patch":
        "3933324f9a89ae98b038dc727a114d70f49a4f1738366140481224009513a562",
    "0007-notify-gtk-connection-changes-only.patch":
        "4c304a9e1c6bd6d18f40d7798495c0f829100ef10ecdd8c65db0ae20098b5819",
    "0015-bind-gtk-high-damp-to-the-backend-node.patch":
        "dbd0101cf9438a7aa17eb3bf9c9e184a96c7d63de29e1633b9e4f3acc353b19a",
}
BACKEND, BUILD = "0003-coordinated-backend.patch", "0005-identify-the-exact-backend-build.patch"
BACKEND_GTK = "0003-coordinated-backend-and-gtk.gtk-sections.patch"
BUILD_GTK = "0005-identify-the-exact-backend-and-gtk-build.gtk-sections.patch"
NOTIFY, DAMP = list(BEFORE)[2:]
DUREC = ("tests", "data", "durec-commands-ucx2.json")

GIT = ("diff --git a/one.c b/one.c\nindex 1..2 100644\n--- a/one.c\n+++ b/one.c\n"
       "@@ -1,2 +1,2 @@\n a\n-b\n+c\n")
BARE = "--- a/two.c\n+++ b/two.c\n@@ -3 +3 @@\n-x\n+y\n"
NEW = ("diff --git a/gtk/new.c b/gtk/new.c\nnew file mode 100644\n--- /dev/null\n"
       "+++ b/gtk/new.c\n@@ -0,0 +1 @@\n+z\n")


def record():
    return records()[3]


def text_of(*parts):
    return repo_file("patches", *parts).read_text()


def files(*parts):
    return [path for path, _part in sections(text_of(*parts))[1]]


def fitted(texts):
    """The shipped manifest, the entries of the given patches made to fit their texts."""
    manifest = json.loads(SHIPPED)
    for entry in manifest["patches"]:
        if entry["file"] in texts:
            entry["sha256"] = sha(texts[entry["file"]].encode())
    return json.dumps(manifest, indent=2, sort_keys=True).encode() + b"\n"


@pytest.fixture
def served(monkeypatch, tmp_path):
    """{the parts of a file's name: the text it is served with}; the rest is the tree's."""
    changed = {}

    def served_file(*parts):
        if parts not in changed:
            return repo_file(*parts)
        place = tmp_path / "-".join(parts)
        place.write_text(changed[parts])
        return place

    monkeypatch.setattr(series_carry, "repo_file", served_file)
    return changed


def test_the_shipped_series_is_the_one_with_0022_without_four_names():
    assert sha(SHIPPED) == WITHOUT_GTK
    assert sha(held(LINK, record(), SHIPPED)) == WITH_0022
    before = json.loads(record()["from_manifest"])["patches"]
    after = json.loads(SHIPPED)["patches"]
    assert (len(before), len(after)) == (20, 18)
    assert {entry["file"]: entry["sha256"] for entry in before if entry not in after} == BEFORE
    assert [entry["file"] for entry in after if entry not in before] == [BACKEND, BUILD]
    assert [after.index(entry) for entry in after if entry not in before] == [0, 2]
    assert [entry["file"][:4] for entry in after] == [
        "0003", "0004", "0005", "0006", "0008", "0009", "0010", "0011", "0012", "0013", "0014",
        "0016", "0017", "0018", "0019", "0020", "0021", "0022"]


def test_no_patch_of_the_shipped_series_speaks_of_gtk():
    for entry in json.loads(SHIPPED)["patches"]:
        assert "gtk" not in text_of(entry["file"]).lower(), entry["file"]


def test_what_was_taken_out_lies_under_gtk_and_what_stays_does_not():
    assert sorted(path.name for path in repo_file("patches", "retired").iterdir()) == [
        BACKEND_GTK, BUILD_GTK, NOTIFY, DAMP]
    assert files("retired", BACKEND_GTK) == [
        "gtk/Makefile", "gtk/main.c", "gtk/mixer.c", "gtk/mixer.h", "gtk/oscmix.ui"]
    assert files("retired", BUILD_GTK) == ["gtk/main.c"]
    assert files("retired", NOTIFY) == ["gtk/mixer.c"]
    assert files("retired", DAMP) == ["gtk/main.c"]
    assert files(BACKEND) == [
        "Makefile", "alsaseqio.c", "control.c", "control.h", "main.c", "oscmix.c", "oscmix.h"]
    assert files(BUILD) == ["alsaseqio.c", "desk-build.h", "main.c"]
    assert LINK.without == "gtk/"


def test_put_together_again_the_patches_are_the_ones_of_the_series_before():
    assert record()["retired"] == {
        "0003-coordinated-backend-and-gtk.patch": {"now": BACKEND, "taken": BACKEND_GTK},
        "0005-identify-the-exact-backend-and-gtk-build.patch": {"now": BUILD, "taken": BUILD_GTK},
        NOTIFY: {"taken": NOTIFY},
        DAMP: {"taken": DAMP}}
    again = [rejoined(text_of(BACKEND), text_of("retired", BACKEND_GTK)),
             rejoined(text_of(BUILD), text_of("retired", BUILD_GTK)),
             text_of("retired", NOTIFY), text_of("retired", DAMP)]
    assert [sha(text.encode()) for text in again] == list(BEFORE.values())
    assert [len(text.splitlines()) for text in again] == [1687, 90, 15, 12]


def test_the_measurements_of_the_series_before_reach_the_shipped_one():
    assert sha(manifest_for(DUREC, WITH_0022)) == WITH_0022
    left_out = records()
    del left_out[3]["evidence"]["/".join(DUREC)]
    with pytest.raises(ValueError, match="does not cover"):
        manifest_for(DUREC, WITH_0022, left_out)


def moved(path, source, target):
    """Two halves of a patch after one file's part went from the first to the second."""
    head, parts = sections(source)
    part = dict(parts)[path]
    return head + "".join(text for name, text in parts if name != path), target + part


def test_a_file_outside_gtk_cannot_be_taken_out(served):
    kept, taken = moved("oscmix.h", text_of(BACKEND), text_of("retired", BACKEND_GTK))
    # Put together again it is still the patch of the series before: only the folder tells.
    assert sha(rejoined(kept, taken).encode()) == BEFORE["0003-coordinated-backend-and-gtk.patch"]
    served.update({("patches", BACKEND): kept, ("patches", "retired", BACKEND_GTK): taken})
    with pytest.raises(ValueError, match="more was taken out of a patch than its link allows"):
        held(LINK, record(), fitted({BACKEND: kept}))


def test_a_file_under_gtk_cannot_stay_in_a_patch(served):
    taken, kept = moved("gtk/mixer.h", text_of("retired", BACKEND_GTK), text_of(BACKEND))
    assert sha(rejoined(kept, taken).encode()) == BEFORE["0003-coordinated-backend-and-gtk.patch"]
    served.update({("patches", BACKEND): kept, ("patches", "retired", BACKEND_GTK): taken})
    with pytest.raises(ValueError, match="a patch still changes what its link takes out"):
        held(LINK, record(), fitted({BACKEND: kept}))


@pytest.mark.parametrize(("name", "old", "new"), [
    (BACKEND, "+\tcontrol.o\\\n", "+\tcontrol.o \\\n"),
    (BUILD, '+\t\tputs("ODK1");\n', '+\t\tputs("ODK2");\n'),
], ids=["0003", "0005"])
def test_a_line_that_stays_cannot_change(served, name, old, new):
    assert text_of(name).count(old) == 1
    changed = text_of(name).replace(old, new)
    served[("patches", name)] = changed
    with pytest.raises(ValueError, match="an earlier patch of the series changed"):
        held(LINK, record(), fitted({name: changed}))
    with pytest.raises(ValueError, match="patch differs from its manifest entry"):
        held(LINK, record(), SHIPPED)


@pytest.mark.parametrize(("name", "text", "message"), [
    (NOTIFY, None, "a retired patch is not the one of its series"),
    (DAMP, BARE, "more was taken out of a patch than its link allows"),
    (DAMP, "nothing\n", "more was taken out of a patch than its link allows"),
    (BUILD_GTK, NEW, "an earlier patch of the series changed"),
    (BUILD_GTK, "note\n" + NEW, "begins with more than a file"),
], ids=["changed", "another-folder", "no-file", "another-part", "a-head"])
def test_what_patches_retired_keeps_has_to_be_what_the_series_lost(served, name, text, message):
    served[("patches", "retired", name)] = text or text_of("retired", name) + " \n"
    with pytest.raises(ValueError, match=message):
        held(LINK, record(), SHIPPED)


@pytest.mark.parametrize(("damage", "message"), [
    (lambda r: r["retired"].update({"0099-more.patch": {"taken": DAMP}}),
     "retires a patch its series does not hold"),
    (lambda r: r["retired"].pop(DAMP), "an earlier patch of the series changed"),
    (lambda r: r["retired"][NOTIFY].update(now="0008-drain-writable-client-queues-before-"
                                               "overflow.patch"),
     "a patch still changes|an earlier patch of the series changed"),
    (lambda r: r["retired"]["0005-identify-the-exact-backend-and-gtk-build.patch"].update(
        now=BACKEND), "an earlier patch of the series changed"),
    (lambda r: r.update(from_manifest=r["from_manifest"] + " "), "another series"),
    (lambda r: r.update(kind="something-else"), "not a carry-forward record"),
], ids=["a-patch-too-many", "a-patch-forgotten", "a-retired-patch-kept", "another-name",
        "manifest", "kind"])
def test_a_record_that_says_something_else_is_refused(damage, message):
    changed = record()
    damage(changed)
    with pytest.raises(ValueError, match=message):
        held(LINK, changed, SHIPPED)


def manifest_with(change):
    manifest = json.loads(SHIPPED)
    change(manifest["patches"])
    return json.dumps(manifest, indent=2, sort_keys=True).encode() + b"\n"


@pytest.mark.parametrize(("change", "message"), [
    (lambda p: p.append(dict(p[-1])), "adds more than the carried patches"),
    (lambda p: p.insert(4, p.pop(5)), "an earlier patch of the series changed"),
    (lambda p: p.pop(1), "an earlier patch of the series changed"),
    (lambda p: p.pop(), "an earlier patch of the series changed"),
    (lambda p: p[0].update(sha256="0" * 64), "patch differs from its manifest entry"),
], ids=["one-more", "another-order", "one-less", "without-the-last", "another-hash"])
def test_the_link_holds_for_no_other_manifest(change, message):
    with pytest.raises(ValueError, match=message):
        held(LINK, record(), manifest_with(change))


@pytest.mark.parametrize("folder", ["gtk/mixer", "tests/"])
def test_the_link_takes_out_one_folder_and_no_other(folder):
    with pytest.raises(ValueError, match="more was taken out of a patch than its link allows"):
        held(LINK._replace(without=folder), record(), SHIPPED)


def test_a_patch_is_read_as_the_parts_of_its_files():
    assert sections("From: someone\n\n" + GIT + BARE + NEW) == (
        "From: someone\n\n", [("one.c", GIT), ("two.c", BARE), ("gtk/new.c", NEW)])
    assert sections("no patch\n") == ("no patch\n", [])
    assert sections(GIT.rstrip("\n")) == ("", [("one.c", GIT.rstrip("\n"))])


@pytest.mark.parametrize("hunk", [
    "@@ -1,2 +1,2 @@\n context\n--- a/x\n+++ b/x\n",
    "@@ -7 +7 @@\n--- a/x\n+++ b/x\n",
    "@@ -1,3 +1,2 @@\n--- a/x\n\n--- a/y\n+++ b/y\n",
    "@@ -1 +1,2 @@\n-a\n+x\x0c--- a/q\n+++ b/q\n",
    "@@ -1,2 +1,4 @@\n+p\n+q\n context\n--- a/x\n+++ b/x\n",
], ids=["counted", "one-of-each", "an-empty-line", "a-form-feed-in-a-line", "added-lines-first"])
def test_a_line_of_a_hunk_is_never_the_beginning_of_a_file(hunk):
    # A removed line "-- a/x" before an added line "++ b/x" reads like a file's two names.
    first = "--- a/one.c\n+++ b/one.c\n" + hunk
    assert sections(first + BARE) == ("", [("one.c", first), ("two.c", BARE)])


def test_a_file_has_one_name_whichever_side_names_it():
    assert named("a/gtk/main.c", "b/gtk/main.c") == "gtk/main.c"
    assert named("/dev/null\n", "b/new.c\n") == "new.c"
    assert named("a/old.c\t2026-01-01 00:00:00", "/dev/null") == "old.c"
    for old, new in (("a/one.c", "b/two.c"), ("/dev/null", "/dev/null")):
        with pytest.raises(ValueError, match="a patch moves a file"):
            named(old, new)
    with pytest.raises(ValueError, match="names a file in two ways"):
        sections("diff --git a/one.c b/one.c\n--- a/other.c\n+++ b/other.c\n")


def test_two_halves_join_in_the_order_of_their_paths():
    kept = "From: someone\n\n" + GIT + BARE
    assert rejoined(kept, NEW) == "From: someone\n\n" + NEW + GIT + BARE
    assert rejoined(NEW, BARE + GIT) == NEW + GIT + BARE
    with pytest.raises(ValueError, match="begins with more than a file"):
        rejoined(kept, "a note\n" + NEW)
