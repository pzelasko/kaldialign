from functools import partial

import pytest

from kaldialign import (
    AlignmentSpan,
    align,
    align_spans,
    batch_error_rate,
    bootstrap_wer_ci,
    edit_distance,
)

EPS = "*"


def test_align():
    a = ["a", "b", "c"]
    b = ["a", "s", "x", "c"]
    ali = align(a, b, EPS)
    assert ali == [("a", "a"), ("b", "s"), (EPS, "x"), ("c", "c")]
    dist = edit_distance(a, b)
    assert dist == {
        "ins": 1,
        "del": 0,
        "sub": 1,
        "total": 2,
        "ref_len": 3,
        "err_rate": 2 / 3,
    }

    a = ["a", "b"]
    b = ["b", "c"]
    ali = align(a, b, EPS)
    assert ali == [("a", EPS), ("b", "b"), (EPS, "c")]
    dist = edit_distance(a, b)
    assert dist == {
        "ins": 1,
        "del": 1,
        "sub": 0,
        "total": 2,
        "ref_len": 2,
        "err_rate": 1.0,
    }

    a = ["A", "B", "C"]
    b = ["D", "C", "A"]
    ali = align(a, b, EPS)
    assert ali == [("A", "D"), ("B", EPS), ("C", "C"), (EPS, "A")]
    dist = edit_distance(a, b)
    assert dist == {
        "ins": 1,
        "del": 1,
        "sub": 1,
        "total": 3,
        "ref_len": 3,
        "err_rate": 1.0,
    }

    a = ["A", "B", "C", "D"]
    b = ["C", "E", "D", "F"]
    ali = align(a, b, EPS)
    assert ali == [
        ("A", EPS),
        ("B", EPS),
        ("C", "C"),
        (EPS, "E"),
        ("D", "D"),
        (EPS, "F"),
    ]
    dist = edit_distance(a, b)
    assert dist == {
        "ins": 2,
        "del": 2,
        "sub": 0,
        "total": 4,
        "ref_len": 4,
        "err_rate": 1.0,
    }


def test_edit_distance():
    a = ["a", "b", "c"]
    b = ["a", "s", "x", "c"]
    results = edit_distance(a, b)
    assert results == {
        "ins": 1,
        "del": 0,
        "sub": 1,
        "total": 2,
        "ref_len": 3,
        "err_rate": 2 / 3,
    }


def test_edit_distance_zero_len_ref_zero_err():
    a = []
    b = []
    results = edit_distance(a, b)
    assert results == {
        "ins": 0,
        "del": 0,
        "sub": 0,
        "total": 0,
        "ref_len": 0,
        "err_rate": 0,
    }


def test_edit_distance_zero_len_ref_with_err():
    a = []
    b = ["a"]
    results = edit_distance(a, b)
    assert results == {
        "ins": 1,
        "del": 0,
        "sub": 0,
        "total": 1,
        "ref_len": 0,
        "err_rate": float("inf"),
    }


def test_edit_distance_sclite():
    a = ["a", "b"]
    b = ["b", "c"]
    results = edit_distance(a, b, sclite_mode=True)
    assert results == {
        "ins": 1,
        "del": 1,
        "sub": 0,
        "total": 2,
        "ref_len": 2,
        "err_rate": 1.0,
    }


def test_batch_error_rate():
    refs = [
        ("a", "b", "c"),
        ("d", "e"),
    ]
    hyps = [
        ("a", "x", "c", "y"),
        ("d",),
    ]

    results = batch_error_rate(refs, hyps)
    assert results == {
        "ins": 1,
        "del": 1,
        "sub": 1,
        "total": 3,
        "ref_len": 5,
        "err_rate": 3 / 5,
    }


def test_batch_error_rate_uses_aggregate_ref_len():
    refs = [
        ("a",),
        ("b", "c", "d"),
    ]
    hyps = [
        ("x",),
        ("b", "c", "d"),
    ]

    results = batch_error_rate(refs, hyps)
    assert results["err_rate"] == 1 / 4


def test_batch_error_rate_zero_len_ref_zero_err():
    results = batch_error_rate([(), ()], [(), ()])
    assert results == {
        "ins": 0,
        "del": 0,
        "sub": 0,
        "total": 0,
        "ref_len": 0,
        "err_rate": 0.0,
    }


def test_batch_error_rate_zero_len_ref_with_err():
    results = batch_error_rate([(), ()], [(), ("a",)])
    assert results == {
        "ins": 1,
        "del": 0,
        "sub": 0,
        "total": 1,
        "ref_len": 0,
        "err_rate": float("inf"),
    }


def test_batch_error_rate_mismatched_lengths():
    with pytest.raises(AssertionError, match="Inconsistent number"):
        batch_error_rate([("a",)], [("a",), ("b",)])


approx = partial(pytest.approx, abs=3e-3)


def test_bootstrap_wer_ci_1system():
    ref = [
        ("a", "b", "c"),
        ("d", "e", "f"),
    ]

    hyp = [
        ("a", "b", "d"),
        ("e", "f", "f"),
    ]

    ans = bootstrap_wer_ci(ref, hyp)
    print(ans)

    assert ans["wer"] == approx(0.50)
    assert ans["ci95"] == approx(0.23)
    assert ans["ci95min"] == approx(0.269)
    assert ans["ci95max"] == approx(0.731)


def test_bootstrap_wer_ci_2system():
    ref = [
        ("a", "b", "c"),
        ("d", "e", "f"),
    ]

    hyp = [
        ("a", "b", "d"),
        ("e", "f", "f"),
    ]

    hyp2 = [
        ("a", "b", "c"),
        ("e", "e", "f"),
    ]

    ans = bootstrap_wer_ci(ref, hyp, hyp2)
    print(ans)

    s = ans["system1"]
    assert s["wer"] == approx(0.50)
    assert s["ci95"] == approx(0.23)
    assert s["ci95min"] == approx(0.269)
    assert s["ci95max"] == approx(0.731)

    s = ans["system2"]
    assert s["wer"] == approx(0.166)
    assert s["ci95"] == approx(0.231)
    assert s["ci95min"] == approx(-0.064)
    assert s["ci95max"] == approx(0.397)

    assert ans["p_s2_improv_over_s1"] == 1.0


# --- Compound word matching tests ---


def test_edit_distance_compound_basic():
    """Two ref words concatenate to match one hyp word."""
    ref = ["white", "paper"]
    hyp = ["whitepaper"]
    dist = edit_distance(ref, hyp, merge_compounds=True)
    assert dist == {
        "ins": 0,
        "del": 0,
        "sub": 0,
        "total": 0,
        "ref_len": 2,
        "err_rate": 0.0,
    }


def test_edit_distance_compound_reverse():
    """One ref word matches two concatenated hyp words."""
    ref = ["whitepaper"]
    hyp = ["white", "paper"]
    dist = edit_distance(ref, hyp, merge_compounds=True)
    assert dist["total"] == 0
    assert dist["ref_len"] == 1
    assert dist["err_rate"] == 0.0


def test_edit_distance_compound_mixed():
    """Mix of compound matches and normal errors."""
    ref = ["the", "white", "paper", "is", "here"]
    hyp = ["the", "whitepaper", "was", "here"]
    dist = edit_distance(ref, hyp, merge_compounds=True)
    assert dist["total"] == 1
    assert dist["sub"] == 1
    assert dist["ins"] == 0
    assert dist["del"] == 0


def test_edit_distance_compound_three_words():
    """Three ref words concatenate to match one hyp word."""
    ref = ["a", "b", "c"]
    hyp = ["abc"]
    dist = edit_distance(ref, hyp, merge_compounds=True)
    assert dist["total"] == 0


def test_edit_distance_compound_no_false_positive():
    """Without merge_compounds, normal edit distance applies."""
    ref = ["white", "paper"]
    hyp = ["whitepaper"]
    dist = edit_distance(ref, hyp, merge_compounds=False)
    assert dist["total"] == 2  # 1 sub + 1 del


def test_batch_error_rate_compound():
    refs = [
        ("white", "paper"),
        ("hello", "world"),
    ]
    hyps = [
        ("whitepaper",),
        ("hello", "there"),
    ]

    dist = batch_error_rate(refs, hyps, merge_compounds=True)
    assert dist == {
        "ins": 0,
        "del": 0,
        "sub": 1,
        "total": 1,
        "ref_len": 4,
        "err_rate": 0.25,
    }


def test_edit_distance_compound_sclite():
    """sclite_mode affects path selection but compound match is still 0 cost."""
    ref = ["white", "paper", "is", "here"]
    hyp = ["whitepaper", "was", "here"]
    dist_normal = edit_distance(ref, hyp, merge_compounds=True)
    dist_sclite = edit_distance(ref, hyp, sclite_mode=True, merge_compounds=True)
    assert dist_normal["total"] == 1
    assert dist_sclite["total"] == 1


def test_align_compound():
    ref = ["white", "paper"]
    hyp = ["whitepaper"]
    ali = align(ref, hyp, EPS, merge_compounds=True)
    assert ali == [("white paper", "whitepaper")]


def test_align_compound_reverse():
    ref = ["whitepaper"]
    hyp = ["white", "paper"]
    ali = align(ref, hyp, EPS, merge_compounds=True)
    assert ali == [("whitepaper", "white paper")]


def test_align_compound_mixed():
    ref = ["the", "white", "paper", "is", "here"]
    hyp = ["the", "whitepaper", "was", "here"]
    ali = align(ref, hyp, EPS, merge_compounds=True)
    assert ali == [
        ("the", "the"),
        ("white paper", "whitepaper"),
        ("is", "was"),
        ("here", "here"),
    ]


def test_bootstrap_wer_ci_compound():
    ref = [
        ("white", "paper"),
        ("hello", "world"),
    ]
    hyp = [
        ("whitepaper",),
        ("helloworld",),
    ]
    ans = bootstrap_wer_ci(ref, hyp, merge_compounds=True)
    assert ans["wer"] == approx(0.0)


@pytest.mark.parametrize("weighted", [False, True])
@pytest.mark.parametrize("compounds", [False, True])
@pytest.mark.parametrize(
    "a,b",
    [
        ([], []),
        ([], ["a", "b"]),
        (["a", "b"], []),
        (["it", "it", "it"], ["it", "it"]),
        (["left", "right"], ["right", "left"]),
        (["can", "not", "go"], ["cannot", "stop", "now"]),
        (["icecream", "is", "good"], ["ice", "cream", "is", "good"]),
        (["多", "言", "語"], ["多言語"]),
    ],
)
def test_spans_recover_original_alignment(a, b, weighted, compounds):
    spans = align_spans(iter(a), iter(b), weighted, compounds)
    i = j = 0
    pairs = []
    for s in spans:
        assert (i, j) == (s.ref_start, s.hyp_start)
        assert s.ref_end > i or s.hyp_end > j
        assert i <= s.ref_end <= len(a) and j <= s.hyp_end <= len(b)
        pairs.append(
            (
                " ".join(a[i : s.ref_end]) if i < s.ref_end else "*",
                " ".join(b[j : s.hyp_end]) if j < s.hyp_end else "*",
            )
        )
        i, j = s.ref_end, s.hyp_end
    assert (i, j) == (len(a), len(b))
    assert pairs == align(a, b, "*", weighted, compounds)


def test_ambiguous_rendering():
    # The strings rendered by align() are identical for the two inputs.
    one = ["ice cream"]
    two = ["ice", "cream"]
    hyp = ["icecream"]
    assert align(one, hyp, "*", False, True) == align(two, hyp, "*", False, True)
    assert align_spans(one, hyp, merge_compounds=True) == [AlignmentSpan(0, 1, 0, 1)]
    assert align_spans(two, hyp, merge_compounds=True) == [AlignmentSpan(0, 2, 0, 1)]


def test_integer_symbols_and_gaps():
    assert align_spans([1, 2], [1, 7, 2]) == [(0, 1, 0, 1), (1, 1, 1, 2), (1, 2, 2, 3)]
    assert align_spans([1, 7, 2], [1, 2]) == [(0, 1, 0, 1), (1, 2, 1, 1), (2, 3, 1, 2)]


def test_repetition_tie_is_the_native_tie():
    assert align_spans(["a", "a"], ["a"]) == [(0, 1, 0, 1), (1, 2, 1, 1)]


@pytest.mark.parametrize("weighted", [False, True])
def test_empty_token_is_consumed_even_when_not_displayed(weighted):
    a, b = ["", "a", ""], ["a", ""]
    assert align(a, b, "*", weighted, True) == [("a", "a"), ("", "")]
    assert align_spans(a, b, weighted, True) == [(0, 2, 0, 1), (2, 3, 1, 2)]
