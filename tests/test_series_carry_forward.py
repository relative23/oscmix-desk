"""Measurements reach the shipped series only through their recorded source proofs.

Two links: patch 0020 from the series of 0.10.1, patch 0021 from the series with 0020.
"""

import json

import pytest
from series_carry import (
    DECLARATIONS,
    LINKS,
    added_calls,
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
#: The series of 0.10.1, with which every carried record was taken, and the one with 0020.
EARLIEST = "48a73594cd4980e537e8d7f5a1d8bceeb612ae497122ede4b97a8d18e2094381"
WITH_0020 = "ceaa59abf694ad498264e5ac941fde45153729d06ce15973d6faf2bc886d6e7e"
CARRIED = ["tests/data/coefficient-half-ucx2.json", "tests/data/output-loopback-probes-ucx2.json",
           "tests/data/phase-probes-ucx2.json", "tests/data/playback-mute-wire-ucx2.json",
           "tests/data/refresh-echo-ucx2.json"]
PHASE = ("tests", "data", "phase-probes-ucx2.json")
#: What the lines patch 0021 adds may call: nothing that writes to the device.
SPEAKS = {"oscsend", "oscsendenum", "oscflush", "isnan", "LEN", "resizedurecfiles", "senddurec"}


def added_patch(link):
    return repo_file("patches", records()[link]["added_patches"][0]).read_text()


def test_the_shipped_series_is_reached_from_the_carried_ones():
    steps = chain()
    assert [sha(old) for _record, old in steps] == [EARLIEST, WITH_0020]
    assert [len(json.loads(old)["patches"]) for _record, old in steps] == [17, 18]
    assert [entry["file"][:4] for entry in json.loads(SHIPPED)["patches"][17:]] == ["0020", "0021"]
    assert {json.loads(old)["upstream"] for _record, old in steps} \
        == {json.loads(SHIPPED)["upstream"]}


def test_every_carried_record_was_taken_with_the_first_series_and_is_named_by_both_links():
    assert [sorted(record["evidence"]) for record in records()] == [CARRIED, CARRIED]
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
    assert [link.functions for link in LINKS] == [
        {"oscmix.c": {"resizedurecfiles", "newdurecfileslen", "newdurecindex"},
         "util.c": {"fatal"}},
        {"oscmix.c": {DECLARATIONS, "newdurecstatus", "newdurecfileslen", "newdurecnext",
                      "senddurec", "setrefresh"}}]
    assert LINKS[0].declarations == ()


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
    assert sha(held(LINKS[1], records()[1], SHIPPED)) == WITH_0020
    with pytest.raises(ValueError, match=message):
        held(LINKS[1]._replace(**narrower), records()[1], SHIPPED)


def test_a_record_of_the_shipped_series_needs_no_proof():
    assert manifest_for(("tests", "data", "absent.json"), sha(SHIPPED)) == SHIPPED


def manifest_with(change):
    manifest = json.loads(SHIPPED)
    change(manifest)
    return json.dumps(manifest, indent=2, sort_keys=True).encode() + b"\n"


@pytest.mark.parametrize("change", [
    lambda m: m["patches"].append({"file": "0022-more.patch", "sha256": "0" * 64}),
    lambda m: m["patches"].pop(),
    lambda m: m["patches"].pop(-2),
    lambda m: m["patches"][3].update(sha256="0" * 64),
    lambda m: m["patches"][-1].update(sha256="0" * 64),
    lambda m: m.update(upstream="0" * 40),
], ids=["another-patch", "without-0021", "without-0020", "earlier-patch", "carried-patch", "pin"])
def test_any_other_series_change_breaks_the_chain(change):
    with pytest.raises(ValueError,
                       match=r"carried patches|earlier patch|pin changed|its manifest entry"):
        chain(manifest_with(change))


@pytest.mark.parametrize("link", [0, 1])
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


@pytest.mark.parametrize("link", [0, 1])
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


def test_a_record_of_the_series_between_needs_the_last_link_alone():
    carried = records()
    del carried[0]["evidence"]["/".join(PHASE)]
    assert sha(manifest_for(PHASE, WITH_0020, carried)) == WITH_0020
    del carried[1]["evidence"]["/".join(PHASE)]
    with pytest.raises(ValueError, match="does not cover"):
        manifest_for(PHASE, WITH_0020, carried)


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
