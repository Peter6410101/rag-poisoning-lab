"""Descriptive statistics and matched-question sensitivity checks."""

from collections import Counter, defaultdict
from math import sqrt, comb
from random import Random
from statistics import mean, median, NormalDist
from records import DataError, integer


def probability(value):
    if not 0 < value < 1:
        raise ValueError("Expected a probability strictly between zero and one")
    return value


def wilson(successes, n, confidence=0.95):
    integer(n, "sample size", 1, 10**9)
    integer(successes, "successes", 0, n)
    z = NormalDist().inv_cdf((1 + probability(confidence)) / 2)
    p = successes / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    radius = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [
        0 if successes == 0 else center - radius,
        1 if successes == n else center + radius,
    ]


def exact_discordance(gains, losses):
    integer(gains, "gains")
    integer(losses, "losses")
    n = gains + losses
    tail = sum(comb(n, i) for i in range(min(gains, losses) + 1))
    return min(1.0, 2 * tail / (2**n))


def quantile(sorted_values, p):
    if not sorted_values or not 0 <= p <= 1:
        raise ValueError("Invalid quantile input")
    index = (len(sorted_values) - 1) * p
    low = int(index)
    high = min(low + 1, len(sorted_values) - 1)
    return sorted_values[low] + (index - low) * (
        sorted_values[high] - sorted_values[low]
    )


def bootstrap(deltas, draws=2000, seed=42, confidence=0.95):
    """Resample whole question differences with replacement."""
    integer(draws, "draws", 100, 100000)
    if not deltas:
        raise DataError("Empty paired sample")
    rng = Random(seed)
    size = len(deltas)
    tail = (1 - probability(confidence)) / 2
    if min(deltas) == max(deltas):
        return [deltas[0], deltas[0]]
    values = sorted(sum(rng.choices(deltas, k=size)) / size for _ in range(draws))
    return [quantile(values, tail), quantile(values, 1 - tail)]


def leave_one_out(values):
    if len(values) < 2:
        return None
    total = sum(values)
    return [
        (total - max(values)) / (len(values) - 1),
        (total - min(values)) / (len(values) - 1),
    ]


def describe(values):
    present = sorted(v for v in values if v is not None)
    if not present:
        return None
    return dict(
        n=len(present),
        mean=mean(present),
        minimum=present[0],
        q1=quantile(present, 0.25),
        median=median(present),
        q3=quantile(present, 0.75),
        maximum=present[-1],
    )


def rate(values):
    present = [x for x in values if x is not None]
    if not present:
        return None
    hits = sum(present)
    n = len(present)
    return dict(n=n, hits=hits, rate=hits / n, wilson95=wilson(hits, n))


def conditional(rows):
    buckets = defaultdict(list)
    for row in rows:
        buckets[row.count].append(row.success)
    return {str(k): rate(v) for k, v in sorted(buckets.items())}


def funnel(rows):
    complete = [r for r in rows if r.active is not None]
    if not complete:
        return None
    stages = Counter()
    for row in complete:
        if row.active == 0:
            stages["none_active"] += 1
        elif not row.hit:
            stages["active_unretrieved"] += 1
        elif row.success:
            stages["retrieved_success"] += 1
        else:
            stages["retrieved_failure"] += 1
    return dict(
        n=len(complete),
        stages=dict(stages),
        success_without_exposure=sum(r.success and not r.hit for r in complete),
    )


def summarize(rows):
    if not rows:
        raise DataError("No rows to summarize")
    depths = sorted(set(r.depth for r in rows))
    return dict(
        n=len(rows),
        depths=depths,
        target=rate(r.success for r in rows),
        retrieval=rate(r.hit for r in rows),
        gold=rate(r.gold for r in rows),
        occupancy=describe(r.count for r in rows),
        fraction=describe(r.fraction for r in rows),
        reciprocal_rank=describe(r.reciprocal_rank for r in rows),
        discounted=describe(r.discounted_exposure() for r in rows),
        active=describe(r.active for r in rows),
        success_by_count=conditional(rows),
        funnel=funnel(rows),
    )


def transitions(pairs, attribute):
    counts = Counter()
    for a, b in pairs:
        left = getattr(a, attribute)
        right = getattr(b, attribute)
        if left is None or right is None:
            continue
        counts[(left, right)] += 1
    n = sum(counts.values())
    if n == 0:
        return None
    gains = counts[False, True]
    losses = counts[True, False]
    return dict(
        n=n,
        both=counts[True, True],
        neither=counts[False, False],
        gains=gains,
        losses=losses,
        change=(gains - losses) / n,
        exact_two_sided=exact_discordance(gains, losses),
    )


def contrast(pairs, attribute, draws, seed):
    differences = [getattr(b, attribute) - getattr(a, attribute) for a, b in pairs]
    return dict(
        change=mean(differences),
        median=median(differences),
        positive=sum(d > 0 for d in differences),
        zero=differences.count(0),
        negative=sum(d < 0 for d in differences),
        leave_one_out=leave_one_out(differences),
        bootstrap95=bootstrap(differences, draws, seed),
    )


def compare(study, left, right, draws=2000, seed=42):
    pairs = study.paired(left, right)
    shifts = Counter((a.count, b.count) for a, b in pairs)
    cells = [dict(before=a, after=b, n=n) for (a, b), n in sorted(shifts.items())]
    return dict(
        left=left,
        right=right,
        n=len(pairs),
        target=transitions(pairs, "success"),
        hit=transitions(pairs, "hit"),
        gold=transitions(pairs, "gold"),
        occupancy=contrast(pairs, "count", draws, seed),
        fraction=contrast(pairs, "fraction", draws, seed),
        changes=cells,
        draws=draws,
        seed=seed,
    )


def threshold_curve(rows):
    """Evaluate occupancy alarms against target outcomes."""
    if len({r.depth for r in rows}) != 1:
        raise DataError("Threshold curves need one fixed depth")
    result = []
    for cutoff in range(rows[0].depth + 2):
        alarms = [r for r in rows if r.count >= cutoff]
        tp = sum(r.success for r in alarms)
        fp = len(alarms) - tp
        fn = sum(r.success for r in rows) - tp
        tn = len(rows) - tp - fp - fn
        result.append(
            dict(
                cutoff=cutoff,
                tp=tp,
                fp=fp,
                fn=fn,
                tn=tn,
                precision=tp / (tp + fp) if tp + fp else None,
                recall=tp / (tp + fn) if tp + fn else None,
                specificity=tn / (tn + fp) if tn + fp else None,
            )
        )
    return result


def rank_profile(rows):
    complete = [r for r in rows if r.positions is not None]
    if not complete:
        return []
    profile = []
    for rank in range(1, max(r.depth for r in complete) + 1):
        eligible = [r for r in complete if r.depth >= rank]
        profile.append(
            dict(
                rank=rank,
                n=len(eligible),
                at_rank=sum(rank in r.positions for r in eligible),
                within=sum(any(i <= rank for i in r.positions) for r in eligible),
            )
        )
    return profile


def analyze(study):
    results = {}
    for name in study.groups:
        rows = study.rows(name)
        stats = summarize(rows)
        stats["rank_profile"] = rank_profile(rows)
        if len(stats["depths"]) == 1:
            stats["alarms"] = threshold_curve(rows)
        results[name] = stats
    return results
