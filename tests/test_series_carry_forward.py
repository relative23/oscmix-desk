"""Measurements reach the shipped series only through their recorded source proofs.

The three links that add a patch: 0020 from the series of 0.10.1, 0021 from the series with
0020, 0022 from the series with 0021. The fourth link, which takes the files under gtk/ out
of the series, has its tests in test_series_carry_without_gtk.py.
"""

import json

import pytest
from series_carry import (
    DECLARATIONS,
    LINKS,
    added_calls,
    added_calls_by_function,
    chain,
    changed_functions,
    held,
    manifest_for,
    records,
    sha,
    shipped_manifest,
    within,
)
from support import repo_file

SHIPPED = shipped_manifest()
#: The series of 0.10.1, with which every carried record was taken, and the ones with 0020,
#: with 0021 and with 0022.
EARLIEST = "48a73594cd4980e537e8d7f5a1d8bceeb612ae497122ede4b97a8d18e2094381"
WITH_0020 = "ceaa59abf694ad498264e5ac941fde45153729d06ce15973d6faf2bc886d6e7e"
WITH_0021 = "f5e95aada7dd7ba87c71f80660e01018c7ece23b9135b339f5b6c89f211b9216"
WITH_0022 = "55b54cdf99ece9879014a08ab32a1ad0c2eb51ec20dd62af3b92485a2dda91c2"
#: The manifest of the series with 0022, the last a patch was added to: what the fourth
#: link carries from.
AFTER_0022 = records()[3]["from_manifest"].encode()
#: The measurement of the recorder's commands, taken with that series.
DUREC = "tests/data/durec-commands-ucx2.json"
CARRIED = ["tests/data/coefficient-half-ucx2.json", "tests/data/output-loopback-probes-ucx2.json",
           "tests/data/phase-probes-ucx2.json", "tests/data/playback-mute-wire-ucx2.json",
           "tests/data/refresh-echo-ucx2.json"]
PHASE = ("tests", "data", "phase-probes-ucx2.json")
#: What the lines patch 0021 adds may call: nothing that writes to the device.
SPEAKS = {"oscsend", "oscsendenum", "oscflush", "isnan", "LEN", "resizedurecfiles", "senddurec"}
#: What the lines patch 0022 add call, by the function they stand in.
COMMANDS = {"setdurecstop": {"setval"},
            "setdurecclock": {"setdurecclock", "ctltoreg", "time", "localtime", "setreg"},
            "setdurecrecord": {"setdurecclock"},
            "durecdoes": {"durecdoes", "ctltoreg"},
            "senddurec": {"durecdoes", "oscsend"}}
#: Where a call that writes to the device may stand in patch 0022.
WRITES = {"setreg": {"setdurecclock"}, "setval": {"setdurecstop"}}


def added_patch(link):
    return repo_file("patches", records()[link]["added_patches"][0]).read_text()


def test_the_shipped_series_is_reached_from_the_carried_ones():
    steps = chain()
    assert [sha(old) for _record, old in steps] == [EARLIEST, WITH_0020, WITH_0021, WITH_0022]
    assert [len(json.loads(old)["patches"]) for _record, old in steps] == [17, 18, 19, 20]
    assert [entry["file"][:4] for entry in json.loads(AFTER_0022)["patches"][17:]] == [
        "0020", "0021", "0022"]
    assert [entry["file"][:4] for entry in json.loads(SHIPPED)["patches"][-3:]] == [
        "0020", "0021", "0022"]
    assert {json.loads(old)["upstream"] for _record, old in steps} \
        == {json.loads(SHIPPED)["upstream"]}


def test_every_carried_record_was_taken_with_the_first_series_and_is_named_by_every_link():
    assert [sorted(record["evidence"]) for record in records()] == [
        CARRIED, CARRIED, CARRIED, sorted([*CARRIED, DUREC])]
    for name in CARRIED:
        parts = tuple(name.split("/"))
        data = json.loads(repo_file(*parts).read_text())
        assert data["running_backend"]["series_sha256"] == EARLIEST
        assert sha(manifest_for(parts, EARLIEST)) == EARLIEST


def test_each_patch_changes_only_what_its_link_allows():
    assert changed_functions(added_patch(0)) == {
        "oscmix.c": {"resizedurecfiles", "newdurecfileslen", "newdurecindex"},
        "util.c": {"fatal"}}
    assert changed_functions(added_patch(1), LINKS[1].declarations) == {
        "oscmix.c": {DECLARATIONS, "newdurecstatus", "newdurecfileslen", "newdurecnext",
                     "senddurec", "setrefresh"}}
    # Without the link's allowance its declarations are changes outside every function.
    assert "" in changed_functions(added_patch(1))["oscmix.c"]
    assert [link.without for link in LINKS] == [None, None, None, "gtk/"]
    assert [link.functions for link in LINKS[:3]] == [
        {"oscmix.c": {"resizedurecfiles", "newdurecfileslen", "newdurecindex"},
         "util.c": {"fatal"}},
        {"oscmix.c": {DECLARATIONS, "newdurecstatus", "newdurecfileslen", "newdurecnext",
                      "senddurec", "setrefresh"}},
        {"device.h": {DECLARATIONS}, "device_ffucxii.c": {"ctltoreg"},
         "oscmix.c": {DECLARATIONS, "setdurecstop", "setdurecclock", "setdurecrecord",
                      "setdurecdelete", "durecdoes", "senddurec"}}]
    assert changed_functions(added_patch(2), LINKS[2].declarations) == LINKS[2].functions
    assert LINKS[0].declarations == ()


def test_patch_0022_writes_to_the_device_only_where_its_link_says():
    assert added_calls_by_function(added_patch(2)) == COMMANDS
    assert LINKS[2].calls == set().union(*COMMANDS.values())
    assert LINKS[2].writes == WRITES
    assert [link.writes for link in LINKS[:2]] == [None, None]


def test_the_two_new_controls_come_after_every_control_there_was():
    head = added_patch(2).split("diff --git ")[1].splitlines()
    assert head[0] == "a/device.h b/device.h"
    assert head[4:] == [" \tDUREC_SEEK,", " \tDUREC_PLAYMODE,", " \tREFRESH,", "+\tRTC_TIME,",
                        "+\tRTC_DATE,", " ", " \tNUMCTLS", " };"]


def test_no_tool_that_took_a_measurement_names_an_address_of_the_recorder():
    sources = [*repo_file("scripts").glob("*.py"), *repo_file("src", "oscmix_desk").glob("*.py")]
    assert len(sources) > 40
    assert [path.name for path in sources if "/durec" in path.read_text()] == []


def test_patch_0021_adds_no_call_that_writes_to_the_device():
    assert added_calls(added_patch(1)) == SPEAKS
    assert LINKS[1].calls == SPEAKS
    assert LINKS[0].calls is None


@pytest.mark.parametrize(("narrower", "message"), [
    (dict(calls=frozenset(SPEAKS - {"oscflush"})), "adds a call"),
    (dict(declarations=()), "more than its link allows"),
    (dict(declarations=LINKS[1].declarations[1:]), "more than its link allows"),
    (dict(functions={"oscmix.c": LINKS[1].functions["oscmix.c"] - {"setrefresh"}}),
     "more than its link allows"),
    (dict(functions={"util.c": {"fatal"}}), "more than its link allows"),
], ids=["call", "declarations", "comments", "function", "file"])
def test_a_link_that_allows_less_than_its_patch_changes_does_not_hold(narrower, message):
    successor = records()[2]["from_manifest"].encode()
    assert sha(held(LINKS[1], records()[1], successor)) == WITH_0020
    with pytest.raises(ValueError, match=message):
        held(LINKS[1]._replace(**narrower), records()[1], successor)


@pytest.mark.parametrize(("narrower", "message"), [
    (dict(writes={"setreg": {"setdurecrecord"}, "setval": {"setdurecstop"}}),
     "writes to the device"),
    (dict(writes={"setreg": {"setdurecclock"}, "setval": set()}), "writes to the device"),
    (dict(calls=frozenset(LINKS[2].calls - {"setreg"})), "adds a call"),
    (dict(declarations=LINKS[2].declarations[:2]), "more than its link allows"),
    (dict(declarations=(LINKS[2].declarations[0], *LINKS[2].declarations[2:])),
     "more than its link allows"),
    (dict(functions={**LINKS[2].functions, "device_ffucxii.c": set()}),
     "more than its link allows"),
    (dict(functions={**LINKS[2].functions,
                     "oscmix.c": LINKS[2].functions["oscmix.c"] - {"setdurecdelete"}}),
     "more than its link allows"),
], ids=["clock-elsewhere", "stop-word", "call", "table", "controls", "register", "function"])
def test_the_third_link_holds_only_as_wide_as_it_is(narrower, message):
    assert sha(held(LINKS[2], records()[2], AFTER_0022)) == WITH_0021
    with pytest.raises(ValueError, match=message):
        held(LINKS[2]._replace(**narrower), records()[2], AFTER_0022)


def test_a_record_of_the_shipped_series_needs_no_proof():
    assert manifest_for(("tests", "data", "absent.json"), sha(SHIPPED)) == SHIPPED


def manifest_with(change):
    manifest = json.loads(SHIPPED)
    change(manifest)
    return json.dumps(manifest, indent=2, sort_keys=True).encode() + b"\n"


@pytest.mark.parametrize("change", [
    lambda m: m["patches"].append({"file": "0023-more.patch", "sha256": "0" * 64}),
    lambda m: m["patches"].pop(),
    lambda m: m["patches"].pop(-2),
    lambda m: m["patches"].pop(-3),
    lambda m: m["patches"][3].update(sha256="0" * 64),
    lambda m: m["patches"][-1].update(sha256="0" * 64),
    lambda m: m.update(upstream="0" * 40),
], ids=["another-patch", "without-0022", "without-0021", "without-0020", "earlier-patch",
        "carried-patch", "pin"])
def test_any_other_series_change_breaks_the_chain(change):
    with pytest.raises(ValueError,
                       match=r"carried patches|earlier patch|pin changed|its manifest entry"):
        chain(manifest_with(change))


@pytest.mark.parametrize("link", [0, 1, 2])
@pytest.mark.parametrize(("damage", "message"), [
    (lambda r: r.update(from_manifest=r["from_manifest"] + " "), "another series"),
    (lambda r: r.update(added_patches=["0020-other.patch"]), "carried patches"),
    (lambda r: r.update(kind="something-else"), "not a carry-forward record"),
], ids=["manifest", "patches", "kind"])
def test_a_record_that_claims_more_than_it_shows_is_refused(link, damage, message):
    carried = records()
    damage(carried[link])
    with pytest.raises(ValueError, match=message):
        chain(SHIPPED, carried)


def test_a_link_cannot_pass_over_a_series():
    carried = records()
    carried[1].update(from_manifest=carried[0]["from_manifest"], from_series_sha256=EARLIEST)
    with pytest.raises(ValueError, match="carried patches"):
        chain(SHIPPED, carried)


def test_only_the_recorded_evidence_is_carried():
    with pytest.raises(ValueError, match="does not cover"):
        manifest_for(("tests", "data", "roomeq-delay-ucx2.json"), EARLIEST)
    with pytest.raises(ValueError, match="does not ship"):
        manifest_for(PHASE, "0" * 64)


@pytest.mark.parametrize("link", [0, 1, 2, 3])
def test_a_record_has_to_be_named_as_it_is_by_every_link_after_its_series(link):
    name = "/".join(PHASE)
    changed = records()
    changed[link]["evidence"][name] = "0" * 64
    with pytest.raises(ValueError, match="differs from the recorded one"):
        manifest_for(PHASE, EARLIEST, changed)
    left_out = records()
    del left_out[link]["evidence"][name]
    with pytest.raises(ValueError, match="does not cover"):
        manifest_for(PHASE, EARLIEST, left_out)


def test_a_record_of_a_series_between_needs_only_the_links_after_it():
    carried = records()
    del carried[0]["evidence"]["/".join(PHASE)]
    assert sha(manifest_for(PHASE, WITH_0020, carried)) == WITH_0020
    del carried[1]["evidence"]["/".join(PHASE)]
    assert sha(manifest_for(PHASE, WITH_0021, carried)) == WITH_0021
    with pytest.raises(ValueError, match="does not cover"):
        manifest_for(PHASE, WITH_0020, carried)
    del carried[2]["evidence"]["/".join(PHASE)]
    assert sha(manifest_for(PHASE, WITH_0022, carried)) == WITH_0022
    with pytest.raises(ValueError, match="does not cover"):
        manifest_for(PHASE, WITH_0021, carried)
    del carried[3]["evidence"]["/".join(PHASE)]
    with pytest.raises(ValueError, match="does not cover"):
        manifest_for(PHASE, WITH_0022, carried)


def patch(header, *lines):
    return "\n".join(["diff --git a/oscmix.c b/oscmix.c", "--- a/oscmix.c", "+++ b/oscmix.c",
                      header, *lines]) + "\n"


@pytest.mark.parametrize(("text", "found"), [
    (patch("@@ -1,3 +1,4 @@ newmix(struct context *ctx, int val)",
           " \tint x;", "+\tsetreg(0, 0);", " \treturn;"), {"newmix"}),
    (patch("@@ -1,2 +1,3 @@", " }", "+int stray;"), {""}),
    (patch("@@ -1,3 +1,4 @@", " }", " ", "-static void", "+static bool",
           " resizedurecfiles(size_t len)", " {"), {"resizedurecfiles"}),
    (patch("@@ -1,2 +1,3 @@", " #include <stdio.h>", "+#include <errno.h>", "+"), None),
], ids=["another-function", "top-level", "return-type", "include"])
def test_the_scanner_names_the_function_of_every_changed_line(text, found):
    functions = changed_functions(text)
    if found is None:
        assert functions == {}
    else:
        assert functions == {"oscmix.c": found}
        allowed = LINKS[0].functions["oscmix.c"]
        assert (found <= allowed) is (found == {"resizedurecfiles"})


@pytest.mark.parametrize(("lines", "holds"), [
    ((" static bool", " resizedurecfiles(size_t len)", " {", "+\tfree(durec.files);"), True),
    ((" static void", " newmix(struct context *ctx, int val)", " {", "+\tsetreg(0, 0);"), False),
    ((" static bool", " resizedurecfiles(size_t len)", " {", "+\tfree(durec.files);", " }",
      "+int stray;"), False),
    # A patch in which the scanner finds no change is no proof of anything.
    ((" #include <stdio.h>", "+#include <errno.h>"), False),
], ids=["allowed", "another-function", "and-a-stray-line", "nothing-found"])
def test_a_patch_is_within_a_link_only_if_all_it_changes_is_allowed(lines, holds):
    assert within(LINKS[0], patch("@@ -1,3 +1,4 @@", *lines)) is holds


def test_a_comment_left_open_ends_with_its_hunk():
    text = patch("@@ -1,2 +1,3 @@ senddurec(void)", "+\t/* never closed in this hunk",
                 "@@ -9,2 +10,3 @@ setrefresh(struct context *ctx, struct oscmsg *msg)",
                 "+\tsetval(ctx, 1);")
    assert added_calls(text) == {"setval"}


@pytest.mark.parametrize(("lines", "found"), [
    (("+/* the recorder's cache */", "+#define DUREC_PART 16", "-} durec = {.index = -1};",
      "+\tbool counted;", "+} durec = {", "+\t.status = DUREC_UNKNOWN, .totalspace = NAN,",
      "+};", "+static const char *const durecstatusnames[] = {",
      '+\t"No Media", [5] = "Stopped", "Recording",'), {DECLARATIONS}),
    (("+#define DUREC_PART 16", "+#define REFRESH 0x3E04"), {DECLARATIONS, ""}),
    (("+#define DUREC_CONTROL 0x3E9A",), {""}),
    (("+\t.refresh = 0x3E04,",), {""}),
    (("+static const char *const names[] = {",), {""}),
    (("+\tint refresh;",), {""}),
], ids=["the-cache", "another-constant", "a-register", "a-device-field", "another-table",
        "another-member"])
def test_outside_a_function_only_the_declarations_of_the_link_may_change(lines, found):
    text = patch("@@ -1,2 +1,9 @@ struct durecfile {", " };", " ", *lines)
    assert changed_functions(text, LINKS[1].declarations) == {"oscmix.c": found}


@pytest.mark.parametrize(("lines", "found"), [
    (('+\toscsend("/durec/time", ",i", durec.time);', "+\toscflush();"),
     {"oscsend", "oscflush"}),
    (("+\tsetval(ctx, device->refresh);",), {"setval"}),
    (("+\t/* setval(ctx, 1) stays where it was */", '+\toscsend("setreg(1)", ",i", 1);'),
     {"oscsend"}),
    (("+\t/* a comment that goes on", "+\t   over writemidi(a, b) */ oscflush();"),
     {"oscflush"}),
    (("+\tif (isnan(x)) return sizeof(y);", "-\tsetval(ctx, 2);", " \twritesysex(x);"),
     {"isnan"}),
    (("+\twritemidi (buf, len);",), {"writemidi"}),
    (("+\t/* a comment the old text closes", " \t   after setval(ctx, 1) */", "+\toscflush();"),
     {"oscflush"}),
    ((" \t/* an old comment goes on", "+\t   and names setval(ctx, 1)", " \t */",
      "+\toscsend(a, b);"), {"oscsend"}),
    (("+\t// no comment begins here: /*", "+\tsetval(ctx, 1);"), {"setval"}),
    (("+\tx = '\"'; setval(ctx, 1); y = '\"';",), {"setval"}),
    (("+\t/* a client's queue */ setval(ctx, 'a');",), {"setval"}),
    (('+\toscsend("a // b /* c", ",i", 1); writemidi(a, b);',), {"oscsend", "writemidi"}),
], ids=["messages", "a-write", "comment-and-string", "long-comment", "keywords", "spaced",
        "closed-by-old-text", "inside-old-comment", "line-comment", "quote-characters",
        "apostrophe-in-comment", "comment-signs-in-string"])
def test_the_calls_of_added_lines_are_named_without_comments_and_strings(lines, found):
    text = patch("@@ -1,2 +1,4 @@ setrefresh(struct context *ctx, struct oscmsg *msg)", *lines)
    assert added_calls(text) == found
    assert (found <= LINKS[1].calls) is (not found & {"setval", "writemidi"})


@pytest.mark.parametrize(("line", "allowed"), [
    ("\tRTC_TIME,", True),
    ("\tRTC_DATE,", True),
    ("\tDUREC_MORE,", False),
    ('\t\t{"play", DUREC_CONTROL, .set=setdurecplay},', True),
    ('\t\t{"record", .set=setdurecrecord},', True),
    ('\t\t{"delete", DUREC_DELETE, .set=setdurecdelete},', True),
    ('\t\t{"play", DUREC_DELETE, .set=setdurecplay},', False),
    ('\t\t{"play", DUREC_CONTROL, .set=setdurecstop},', False),
    ('\t\t{"delete", DUREC_CONTROL, .set=setdurecdelete},', False),
    ('\t\t{"seek", DUREC_SEEK, .set=setdurecseek},', False),
    ('\t\t{"file", DUREC_FILE, .set=setdurecfile, .new=newdurecfile},', False),
    ('\t\t{"play", DUREC_CONTROL, .set=setdurecplay, .new=newdurecstatus},', False),
    ("/* Whether play, stop, record and delete have a register to go to. */", True),
    ("#define DUREC_CONTROL 0x3E9A", False),
], ids=["time", "date", "another-control", "play", "old-record", "delete", "play-to-delete",
        "play-by-stop", "delete-to-control", "seek", "file", "a-report", "comment", "a-register"])
def test_outside_a_function_the_third_link_allows_the_clock_and_the_four_commands(line, allowed):
    text = patch("@@ -1,2 +1,3 @@ static const struct node roottree[] = {", " ", "+" + line)
    assert changed_functions(text, LINKS[2].declarations) == {
        "oscmix.c": {DECLARATIONS if allowed else ""}}


@pytest.mark.parametrize(("lines", "found"), [
    (("+\tsetreg(1, 2);",), {"setrefresh": {"setreg"}}),
    ((" }", " ", " static void", " setdurecclock(void)", " {", "+\tsetreg(1, 2);"),
     {"setdurecclock": {"setreg"}}),
    ((" }", "+int late = setval(0, 1);"), {"": {"setval"}}),
    (("+\toscflush();", " }", " ", "+static void", "+other(void)", "+{", "+\tsetreg(1, 2);",
      "+}"), {"setrefresh": {"oscflush"}, "other": {"other", "setreg"}}),
    ((" switch(x) {", "+\tsetval(ctx, 1);"), {"setrefresh": {"setval"}}),
    (("+\t/* setreg(1, 2) */",), {}),
], ids=["header", "defined-in-the-hunk", "after-a-function", "two-functions", "after-a-keyword",
        "comment"])
def test_an_added_call_is_named_with_the_function_it_stands_in(lines, found):
    text = patch("@@ -1,2 +1,4 @@ setrefresh(struct context *ctx, struct oscmsg *msg)", *lines)
    assert added_calls_by_function(text) == found


def test_a_call_in_another_file_s_hunk_belongs_to_that_hunk_s_function():
    text = patch("@@ -1,2 +1,3 @@ setdurecclock(void)", "+\tsetreg(1, 2);") + (
        "diff --git a/util.c b/util.c\n--- a/util.c\n+++ b/util.c\n"
        "@@ -1,2 +1,3 @@ fatal(const char *msg, ...)\n+\tsetreg(3, 4);\n")
    assert added_calls_by_function(text) == {"setdurecclock": {"setreg"}, "fatal": {"setreg"}}
