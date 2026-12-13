import math
import random
from importlib.metadata import PackageNotFoundError, version
from typing import (
    Dict,
    Iterable,
    List,
    NamedTuple,
    Optional,
    Sequence,
    Tuple,
    TypeVar,
    Union,
)

import _kaldialign

try:
    __version__ = version("kaldialign")
except PackageNotFoundError:
    __version__ = "0+unknown"

Symbol = TypeVar("Symbol")


def edit_distance(
    ref: Iterable[Symbol],
    hyp: Iterable[Symbol],
    sclite_mode: bool = False,
    merge_compounds: bool = False,
) -> Dict[str, Union[int, float]]:
    """
    Compute the edit distance between sequences ``ref`` and ``hyp``.
    Both sequences can be strings or lists of strings or ints.

    Optional ``sclite_mode`` sets INS/DEL/SUB costs to 3/3/4 for
    compatibility with sclite tool.

    When ``merge_compounds`` is True, adjacent words in either sequence
    may be concatenated (without separator) to match a single word in the
    other sequence at zero cost.  For example, ``["white", "paper"]`` and
    ``["whitepaper"]`` are treated as a match with 0 errors.

    Returns a dict with keys:
    * ``ins`` -- the number of insertions (in ``hyp`` vs ``ref``)
    * ``del`` -- the number of deletions (in ``hyp`` vs ``ref``)
    * ``sub`` -- the number of substitutions
    * ``total`` -- total number of errors
    * ``ref_len`` -- the number of symbols in ``ref``
    * ``err_rate`` -- the error rate  (total number of errors divided by ``ref_len``)
    """
    ref = list(ref)
    hyp = list(hyp)

    if merge_compounds:
        ref_str = [str(s) for s in ref]
        hyp_str = [str(s) for s in hyp]
        ans = _kaldialign.edit_distance_compound(ref_str, hyp_str, sclite_mode)
    else:
        int2sym = dict(enumerate(sorted(set(ref) | set(hyp))))
        sym2int = {v: k for k, v in int2sym.items()}
        refi = [sym2int[sym] for sym in ref]
        hypi = [sym2int[sym] for sym in hyp]
        ans = _kaldialign.edit_distance(refi, hypi, sclite_mode)

    ans["ref_len"] = len(ref)
    ans["err_rate"] = _compute_error_rate(ans["total"], len(ref))
    return ans


def batch_error_rate(
    refs: Iterable[Iterable[Symbol]],
    hyps: Iterable[Iterable[Symbol]],
    sclite_mode: bool = False,
    merge_compounds: bool = False,
) -> Dict[str, Union[int, float]]:
    """
    Compute aggregate error rate between batches of reference and hypothesis
    sequences.

    Each pair is scored with :func:`edit_distance`, and the returned counts are
    accumulated across the whole batch.  The aggregate ``err_rate`` is computed
    as ``sum(ins + del + sub) / sum(ref_len)`` rather than as an average of
    per-sequence error rates.

    Optional ``sclite_mode`` and ``merge_compounds`` have the same meaning as in
    :func:`edit_distance`.

    Returns a dict with keys:
    * ``ins`` -- the total number of insertions (in ``hyps`` vs ``refs``)
    * ``del`` -- the total number of deletions (in ``hyps`` vs ``refs``)
    * ``sub`` -- the total number of substitutions
    * ``total`` -- total number of errors
    * ``ref_len`` -- the total number of reference symbols
    * ``err_rate`` -- the aggregate error rate
    """
    assert not isinstance(refs, str) and not isinstance(
        hyps, str
    ), "The input must be an iterable of reference and hypothesis sequences."

    refs = list(refs)
    hyps = list(hyps)

    assert len(refs) == len(
        hyps
    ), f"Inconsistent number of reference ({len(refs)}) and hypothesis ({len(hyps)}) sequences."

    ans = {
        "ins": 0,
        "del": 0,
        "sub": 0,
        "total": 0,
        "ref_len": 0,
    }
    for ref, hyp in zip(refs, hyps):
        cur = edit_distance(
            ref, hyp, sclite_mode=sclite_mode, merge_compounds=merge_compounds
        )
        ans["ins"] += cur["ins"]
        ans["del"] += cur["del"]
        ans["sub"] += cur["sub"]
        ans["total"] += cur["total"]
        ans["ref_len"] += cur["ref_len"]

    ans["err_rate"] = _compute_error_rate(ans["total"], ans["ref_len"])
    return ans


def align(
    ref: Iterable[Symbol],
    hyp: Iterable[Symbol],
    eps_symbol: Symbol,
    sclite_mode: bool = False,
    merge_compounds: bool = False,
) -> List[Tuple[Symbol, Symbol]]:
    """
    Compute the alignment between sequences ``ref`` and ``hyp``.
    Both sequences can be strings or lists of strings or ints.

    ``eps_symbol`` is used as a blank symbol to indicate insertion or deletion.

    Optional ``sclite_mode`` sets INS/DEL/SUB costs to 3/3/4 for
    compatibility with sclite tool.

    When ``merge_compounds`` is True, adjacent words in either sequence may
    be concatenated to match a single word in the other sequence at zero cost.
    Compound-matched groups appear as space-joined strings in the output, e.g.
    ``("white paper", "whitepaper")``.

    Returns a list of pairs of alignment symbols. The presence of ``eps_symbol``
    in the first pair index indicates insertion, and in the second pair index, deletion.
    Mismatched symbols indicate substitution.
    """
    ref = list(ref)
    hyp = list(hyp)

    if merge_compounds:
        ref_str = [str(s) for s in ref]
        hyp_str = [str(s) for s in hyp]
        return _kaldialign.align_compound(
            ref_str, hyp_str, str(eps_symbol), sclite_mode
        )
    else:
        int2sym = dict(enumerate(sorted(set(ref) | set(hyp) | {eps_symbol})))
        sym2int = {v: k for k, v in int2sym.items()}
        ai = [sym2int[sym] for sym in ref]
        bi = [sym2int[sym] for sym in hyp]
        eps_int = sym2int[eps_symbol]
        alignment = _kaldialign.align(ai, bi, eps_int, sclite_mode)
        return [(int2sym[a], int2sym[b]) for a, b in alignment]


class AlignmentSpan(NamedTuple):
    """Half-open slices into the original reference and hypothesis."""

    ref_start: int
    ref_end: int
    hyp_start: int
    hyp_end: int


def align_spans(
    ref: Iterable[Symbol],
    hyp: Iterable[Symbol],
    sclite_mode: bool = False,
    merge_compounds: bool = False,
) -> List[AlignmentSpan]:
    """
    Return the input positions of each step of :func:`align`, in the same order.

    The endpoints are zero-based and exclusive on the right. An insertion
    has an empty reference slice, a deletion has an empty hypothesis slice,
    and a compound match can consume several input tokens on one side.
    No padding symbol is needed. Positions refer to items in the supplied
    iterables, before any conversion of those items to strings.

    >>> align_spans(["ice", "cream"], ["icecream"], merge_compounds=True)
    [AlignmentSpan(ref_start=0, ref_end=2, hyp_start=0, hyp_end=1)]
    """
    ref, hyp = list(ref), list(hyp)
    if merge_compounds:
        endpoints = _kaldialign.align_endpoints_compound(
            list(map(str, ref)), list(map(str, hyp)), sclite_mode
        )
    else:
        codes = {v: i for i, v in enumerate(sorted(set(ref) | set(hyp)))}
        endpoints = _kaldialign.align_endpoints(
            [codes[v] for v in ref], [codes[v] for v in hyp], sclite_mode
        )

    i = j = 0
    spans = []
    for a, b in endpoints:
        spans.append(AlignmentSpan(i, a, j, b))
        i, j = a, b
    return spans


def bootstrap_wer_ci(
    refs: Sequence[Sequence[Symbol]],
    hyps: Sequence[Sequence[Symbol]],
    hyps2: Optional[Sequence[Sequence[Symbol]]] = None,
    replications: int = 10000,
    seed: int = 0,
    merge_compounds: bool = False,
) -> Dict:
    """
    Compute a boostrapping of WER to extract the 95% confidence interval (CI)
    using the bootstrap method of Bisani and Ney [1].
    The implementation is based on Kaldi's ``compute-wer-bootci`` script [2].

    Args:
        refs: A list of reference sequences (str, list[str], list[list[[int]])
        hyps: A list of hypothesis sequences from system1 (str, list[str], list[list[int]])
        hyps2: A list of hypothesis sequences from system2 (str, list[str], list[list[int]]).
            When provided, we'll compute CI for both systems as well as the probability
            of system2 improving over system1.
        replications: The number of replications to use for bootstrapping.
        seed: The random seed to reproduce the results.
        merge_compounds: When True, adjacent words may be concatenated to match
            a single compound word at zero cost (see :func:`edit_distance`).

    Returns:
        A dict with results. When scoring a single system (``hyp2_seqs=None``), the keys are:
            - "wer" (mean WER estimate),
            - "ci95" (95% confidence interval size),
            - "ci95min" (95% confidence interval lower bound)
            - "ci95max" (95% confidence interval upper bound)
        When scoring two systems, the keys are "system1", "system2", and "p_s2_improv_over_s1".
        The first two keys contain dicts as described for the single-system case, and the last key's
        value is a float in the range [0, 1].

    [1] Bisani, M., & Ney, H. (2004, May). Bootstrap estimates for confidence intervals in ASR performance evaluation.
        In 2004 IEEE International Conference on Acoustics, Speech, and Signal Processing (Vol. 1, pp. I-409). IEEE.

    [2] https://github.com/kaldi-asr/kaldi/blob/master/src/bin/compute-wer-bootci.cc
    """
    from _kaldialign import (
        _get_boostrap_wer_interval,
        _get_edits,
        _get_edits_compound,
        _get_p_improv,
    )

    assert len(hyps) == len(
        refs
    ), f"Inconsistent number of reference ({len(refs)}) and hypothesis ({len(hyps)}) sequences."
    assert replications > 0, "The number of replications must be greater than 0."
    assert seed >= 0, "The seed must be 0 or greater."
    assert not isinstance(refs, str) and not isinstance(
        hyps, str
    ), "The input must be a list of strings or list of lists of ints."

    if merge_compounds:
        refs_s = [[str(s) for s in seq] for seq in refs]
        hyps_s = [[str(s) for s in seq] for seq in hyps]
        edit_sym_per_hyp = _get_edits_compound(refs_s, hyps_s)
    else:
        refs_i, hyps_i, hyps2_i = _convert_to_int(refs, hyps, hyps2)
        edit_sym_per_hyp = _get_edits(refs_i, hyps_i)

    mean, interval = _get_boostrap_wer_interval(
        edit_sym_per_hyp, replications=replications, seed=seed
    )
    ans1 = _build_results(mean, interval)
    if hyps2 is None:
        return ans1

    assert len(hyps2) == len(
        refs
    ), f"Inconsistent number of reference ({len(refs)}) and hypothesis ({len(hyps2)}) sequences for the second system (hyp2_seqs)."

    if merge_compounds:
        hyps2_s = [[str(s) for s in seq] for seq in hyps2]
        edit_sym_per_hyp2 = _get_edits_compound(refs_s, hyps2_s)
    else:
        edit_sym_per_hyp2 = _get_edits(refs_i, hyps2_i)

    mean2, interval2 = _get_boostrap_wer_interval(
        edit_sym_per_hyp2, replications=replications, seed=seed
    )
    p_improv = _get_p_improv(
        edit_sym_per_hyp, edit_sym_per_hyp2, replications=replications, seed=seed
    )
    return {
        "system1": ans1,
        "system2": _build_results(mean2, interval2),
        "p_s2_improv_over_s1": p_improv,
    }


def _build_results(mean: float, interval: float) -> Dict[str, float]:
    return {
        "wer": mean,
        "ci95": interval,
        "ci95min": mean - interval,
        "ci95max": mean + interval,
    }


def _compute_error_rate(total: int, ref_len: int) -> float:
    try:
        return total / ref_len
    except ZeroDivisionError:
        if total == 0:
            return 0.0
        else:
            return float("inf")


def _convert_to_int(
    ref: Sequence[Sequence[Symbol]],
    hyp: Sequence[Sequence[Symbol]],
    hyp2: Sequence[Sequence[Symbol]] = None,
) -> Tuple[List[List[Symbol]], ...]:
    sources = [ref, hyp]
    if hyp2 is not None:
        sources.append(hyp2)

    symbols = sorted(
        set(symbol for source in sources for seq in source for symbol in seq)
    )
    int2sym = dict(enumerate(symbols))
    sym2int = {v: k for k, v in int2sym.items()}

    ints = [[[sym2int[item] for item in seq] for seq in source] for source in sources]
    if hyp2 is None:
        ints.append(None)
    return tuple(ints)
