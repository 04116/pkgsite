"""Happy-path tests for the Python port of internal/build_context.go."""
from __future__ import annotations

import internal


def test_BuildContext_String_formats_as_goos_slash_goarch():
    assert internal.BuildContextLinux.String() == "linux/amd64"
    assert internal.BuildContextJS.String() == "js/wasm"


def test_BuildContext_Match_with_empty_pattern_matches_anything():
    pattern = internal.BuildContext(GOOS="", GOARCH="amd64")
    assert pattern.Match(internal.BuildContextLinux) is True


def test_BuildContext_Match_with_concrete_pattern_requires_exact_match():
    assert internal.BuildContextLinux.Match(internal.BuildContextLinux) is True
    assert internal.BuildContextLinux.Match(internal.BuildContextDarwin) is False


def test_BuildContext_Match_with_target_all_matches_anything():
    assert internal.BuildContextLinux.Match(internal.BuildContextAll) is True


def test_CompareBuildContexts_returns_zero_for_equal_contexts():
    assert internal.CompareBuildContexts(internal.BuildContextLinux,
                                          internal.BuildContextLinux) == 0


def test_CompareBuildContexts_returns_negative_for_higher_priority():
    assert internal.CompareBuildContexts(internal.BuildContextLinux,
                                          internal.BuildContextWindows) < 0


def test_CompareBuildContexts_treats_BuildContextAll_as_highest_priority():
    assert internal.CompareBuildContexts(internal.BuildContextAll,
                                          internal.BuildContextLinux) < 0


def test_SortedBuildContexts_orders_by_priority_descending_via_pos():
    out = internal.SortedBuildContexts([
        internal.BuildContextJS,
        internal.BuildContextLinux,
        internal.BuildContextDarwin,
    ])
    assert out == [internal.BuildContextLinux,
                   internal.BuildContextDarwin,
                   internal.BuildContextJS]


def test_DocumentationForBuildContext_picks_highest_priority_match():
    docs = [
        internal.Documentation(GOOS="js", GOARCH="wasm"),
        internal.Documentation(GOOS="linux", GOARCH="amd64"),
    ]
    pattern = internal.BuildContext(GOOS="", GOARCH="")
    chosen = internal.DocumentationForBuildContext(docs, pattern)
    assert chosen is not None
    assert chosen.GOOS == "linux" and chosen.GOARCH == "amd64"


def test_MatchingBuildContext_returns_best_matching_context():
    bcs = [internal.BuildContextJS, internal.BuildContextLinux]
    best, ok = internal.MatchingBuildContext(bcs,
                                              internal.BuildContext(GOOS="", GOARCH=""))
    assert ok is True
    assert best == internal.BuildContextLinux


def test_MatchingBuildContext_returns_false_when_no_match():
    bcs = [internal.BuildContextLinux]
    best, ok = internal.MatchingBuildContext(bcs,
                                              internal.BuildContext(GOOS="darwin", GOARCH="amd64"))
    assert ok is False
    assert best == internal.BuildContext()
