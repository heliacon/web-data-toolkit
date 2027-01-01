"""Statistics for search data. Standard library only and seeded, so the same data gives the same answer.

Daily search data has strong weekday patterns and days are not independent clicks. The tests work on DAYS and keep
weekdays apart, so Mondays are compared with Mondays:
  - permutation_test: is the difference in daily means beyond what reshuffling the days would give?
  - ratio_test: the same question for a ratio such as CTR. A day's clicks and impressions stay together.
  - bootstrap_diff / ratio_test: 95% intervals for the change, from resampled days and not per impression.
  - change_point: the day a step starts, with its own permutation p-value.
  - holm: adjust p-values when many segments are tested at once.
Every result is reported with its p-value and interval. `alpha` is stated with it: default 0.05, config `stats.alpha`.
Statistical significance is not size. Results also carry the change itself, so a tiny but certain change reads as tiny."""
import math
import random
import statistics


def _strata(days):
    """Weekday of each ISO date, 0 = Monday. None means no strata."""
    import datetime as dt
    return [dt.date.fromisoformat(day).weekday() for day in days] if days else None


def _mean(values):
    return sum(values) / len(values) if values else float("nan")


def _adjusted(a, b, sa, sb):
    """Weekday-adjusted comparison. Each weekday present in both groups is compared with itself. The differences are
    weighted by how often that weekday occurs in a, the current period. Returns the mean of a, the baseline of b and
    the weights, both means over the shared weekdays. These equal the raw means when both groups hold the same
    weekdays the same number of times, as whole weeks do."""
    current_by_weekday, baseline_by_weekday = {}, {}
    for value, weekday in zip(a, sa):
        current_by_weekday.setdefault(weekday, []).append(value)
    for value, weekday in zip(b, sb):
        baseline_by_weekday.setdefault(weekday, []).append(value)
    weights = {weekday: len(current_by_weekday[weekday]) for weekday in current_by_weekday if weekday in baseline_by_weekday}
    if not weights:
        raise ValueError("the two periods share no weekday")
    total_weight = sum(weights.values())
    current_mean = sum(weights[weekday] * _mean(current_by_weekday[weekday]) for weekday in weights) / total_weight
    baseline_mean = sum(weights[weekday] * _mean(baseline_by_weekday[weekday]) for weekday in weights) / total_weight
    return (current_mean, baseline_mean, weights)


def permutation_test(a, b, days_a=None, days_b=None, n=10000, seed=7):
    """Two-sided p-value for the difference in daily means. With days the labels are shuffled only within each
    weekday and the difference is weekday-adjusted by _adjusted. A period that holds more weekends than the other
    then does not read as a change. before is the mean of b that diff is measured from."""
    if not a or not b:
        raise ValueError("both groups need at least one day")
    strata_a, strata_b = _strata(days_a), _strata(days_b)
    if strata_a is None:
        pools, weights = [(list(a) + list(b), len(a))], None
        observed, mean_b = _mean(a) - _mean(b), _mean(b)
    else:
        mean_a, mean_b, weights = _adjusted(a, b, strata_a, strata_b)
        observed = mean_a - mean_b
        total_weight = sum(weights.values())
        a_by_weekday, b_by_weekday = {}, {}
        for value, weekday in zip(a, strata_a):
            a_by_weekday.setdefault(weekday, []).append(value)
        for value, weekday in zip(b, strata_b):
            b_by_weekday.setdefault(weekday, []).append(value)
        pools = [(a_by_weekday[weekday] + b_by_weekday[weekday], len(a_by_weekday[weekday]), weights[weekday])
                 for weekday in weights]
    rng = random.Random(seed)
    hits = 0
    for _ in range(n):
        if weights is None:
            pool, size_a = pools[0]
            rng.shuffle(pool)
            difference = sum(pool[:size_a]) / size_a - sum(pool[size_a:]) / (len(pool) - size_a)
        else:
            difference = 0.0
            for pool, size_a, weight in pools:
                rng.shuffle(pool)
                difference += weight * (sum(pool[:size_a]) / size_a - sum(pool[size_a:]) / (len(pool) - size_a))
            difference /= total_weight
        if abs(difference) >= abs(observed) - 1e-12:
            hits += 1
    return {"diff": observed, "before": mean_b, "p": (hits + 1) / (n + 1), "n_a": len(a), "n_b": len(b), "weekday_matched": strata_a is not None}


def _draws(strata_a, strata_b, size_a, size_b, rng):
    """One resample of the days: two lists of (index, weight), or None when there are too few days to resample.
      - Without weekdays, days are drawn from each period.
      - With two or more days of every weekday in both periods, days are drawn within each weekday.
      - Otherwise a weekday's only day would be drawn every time and the interval would have no width. Whole weekdays
        are drawn instead, with their days from both periods together.
    One fewer is drawn than there are and weighted up to match. Drawing them all gives intervals that are too narrow
    for groups this small (the rescaling bootstrap of Rao and Wu)."""
    def draw(group):
        weight = len(group) / (len(group) - 1)
        return [(group[rng.randrange(len(group))], weight) for _ in range(len(group) - 1)]

    if strata_a is None:
        return (draw(range(size_a)), draw(range(size_b))) if min(size_a, size_b) > 1 else None
    groups_a, groups_b = _by_weekday(strata_a), _by_weekday(strata_b)
    shared = [weekday for weekday in groups_a if weekday in groups_b]
    if all(len(groups[weekday]) > 1 for groups in (groups_a, groups_b) for weekday in shared):
        return ([pair for weekday in shared for pair in draw(groups_a[weekday])],
                [pair for weekday in shared for pair in draw(groups_b[weekday])])
    if len(shared) < 7:                                     # with fewer, the interval is much too narrow
        return None
    drawn = draw(shared)
    return ([(index, weight) for weekday, weight in drawn for index in groups_a[weekday]],
            [(index, weight) for weekday, weight in drawn for index in groups_b[weekday]])


def _by_weekday(strata):
    groups = {}
    for index, weekday in enumerate(strata):
        groups.setdefault(weekday, []).append(index)
    return groups


def _interval(samples, level):
    """The middle `level` share of the samples, or (None, None) when there are none."""
    if not samples:
        return (None, None)
    ordered = sorted(samples)
    low = (1 - level) / 2
    at = lambda share: ordered[min(len(ordered) - 1, max(0, int(share * len(ordered))))]
    return (at(low), at(1 - low))


def smallest_p(days_a, days_b, ranks=False):
    """The smallest p-value a weekday-matched test can give for these days, however large the change. When it isn't below
    alpha there are too few days to tell. With ranks it's for stratified_rank_test, where the largest rise and the largest
    fall are always equally far from the middle, so both count."""
    groups_a, groups_b = _by_weekday(_strata(days_a) or []), _by_weekday(_strata(days_b) or [])
    ways, balanced = 1, True
    for weekday in groups_a:
        count_a, count_b = len(groups_a[weekday]), len(groups_b.get(weekday, []))
        ways *= math.comb(count_a + count_b, count_a)
        balanced = balanced and (count_a == count_b or not count_b)
    return min(1.0, (2 if balanced or ranks else 1) / ways)


def bootstrap_diff(a, b, days_a=None, days_b=None, n=5000, seed=11, level=0.95):
    """Interval for the change in the daily mean and the percentage change, from resampled days (_draws). With
    days the change is weekday-adjusted by _adjusted: 'now' and 'base' are the two periods' means over the same
    weekday mix. Resamples with a zero baseline are left out of the percentage interval and counted in 'dropped'. The
    intervals are (None, None) when there are too few days."""
    rng = random.Random(seed)
    strata_a, strata_b = _strata(days_a), _strata(days_b)
    if strata_a is None:
        now, base = _mean(a), _mean(b)
        shares_a, shares_b = [1 / len(a)] * len(a), [1 / len(b)] * len(b)
    else:
        now, base, weights = _adjusted(a, b, strata_a, strata_b)
        total = sum(weights.values())
        # What one day adds to its period's weekday-adjusted mean.
        shares = lambda strata: [weights.get(weekday, 0) / total / strata.count(weekday) for weekday in strata]
        shares_a, shares_b = shares(strata_a), shares(strata_b)
    differences, pct_changes = [], []
    for _ in range(n):
        drawn = _draws(strata_a, strata_b, len(a), len(b), rng)
        if drawn is None:
            break
        total_a, total_b = sum(shares_a[i] * weight for i, weight in drawn[0]), sum(shares_b[i] * weight for i, weight in drawn[1])
        if not total_a or not total_b:
            continue
        resampled_now = sum(a[i] * shares_a[i] * weight for i, weight in drawn[0]) / total_a
        resampled_base = sum(b[i] * shares_b[i] * weight for i, weight in drawn[1]) / total_b
        differences.append(resampled_now - resampled_base)
        if resampled_base:
            pct_changes.append(100 * (resampled_now - resampled_base) / resampled_base)
    return {"diff": now - base, "diff_ci": _interval(differences, level), "now": now, "base": base,
            "pct": 100 * (now - base) / base if base else None, "pct_ci": _interval(pct_changes, level),
            "level": level, "dropped": n - len(pct_changes)}


def ratio_test(num_a, den_a, num_b, den_b, days_a=None, days_b=None, n=5000, seed=13, level=0.95):
    """A change in a ratio of sums between two periods, for example CTR = clicks / impressions. Whole days are moved, so
    the clicks and impressions of a day stay together. The p-value comes from shuffling the days between the periods
    within weekdays, so swapping the periods gives the same answer. The interval comes from resampled days (_draws). When the
    periods hold different weekdays, 'mix' is the part of the raw change that comes from that alone. It's taken out of
    'diff' and the interval."""
    rng = random.Random(seed)
    strata_a, strata_b = _strata(days_a), _strata(days_b)
    if not sum(den_a) or not sum(den_b):
        raise ValueError("a period has no impressions: no ratio to compare")
    observed = sum(num_a) / sum(den_a) - sum(num_b) / sum(den_b)
    pairs = list(zip(num_a, den_a)) + list(zip(num_b, den_b))
    strata = [0] * len(pairs) if strata_a is None else strata_a + strata_b
    pools = [(group, sum(1 for index in group if index < len(num_a))) for group in _by_weekday(strata).values()]
    all_num, all_den = sum(num for num, _den in pairs), sum(den for _num, den in pairs)
    shuffled = []
    for _ in range(n):
        num = den = 0
        for group, size_a in pools:
            for index in rng.sample(group, size_a):
                num += pairs[index][0]
                den += pairs[index][1]
        if den and all_den - den:
            shuffled.append(num / den - (all_num - num) / (all_den - den))
    # The centre is zero when both periods hold the same weekdays. If they don't, the weekday mix alone moves the ratio.
    same_mix = strata_a is None or all(strata_a.count(day) * len(strata_b) == strata_b.count(day) * len(strata_a) for day in range(7))
    centre = 0.0 if same_mix else _mean(shuffled)
    hits = sum(1 for difference in shuffled if abs(difference - centre) >= abs(observed - centre) - 1e-12)
    differences = []
    for _ in range(n):
        drawn = _draws(strata_a, strata_b, len(num_a), len(num_b), rng)
        if drawn is None:
            break
        below_a, below_b = sum(den_a[i] * weight for i, weight in drawn[0]), sum(den_b[i] * weight for i, weight in drawn[1])
        # A resample with no impressions has no ratio, so it is left out rather than scored as zero.
        if below_a and below_b:
            differences.append(sum(num_a[i] * weight for i, weight in drawn[0]) / below_a - sum(num_b[i] * weight for i, weight in drawn[1]) / below_b)
    low, high = _interval(differences, level)
    return {"diff": observed - centre, "mix": centre, "ci": (low, high) if low is None else (low - centre, high - centre), "p": (hits + 1) / (len(shuffled) + 1),
            "level": level, "dropped": n - len(differences)}


MOSTLY = .5                                     # the share of the impressions that needs a known position before an average, or an estimate from it, is compared


def enough_placed(*periods):
    """Whether an average position stands for a period: half of its impressions or more have one. Each period is (impressions, impressions with a position).
    When they're missing for one kind of search, the average moves without any page moving."""
    return all(sum(placed) >= MOSTLY * sum(shown) for shown, placed in periods)


def headline_tests(now, before, n=5000):
    """The tests of clicks, impressions, CTR and average position between two periods. The dashboard and the diagnose
    playbook both use this, so they can't disagree. Each period is (days, clicks, impressions, position sums) and then the impressions with a
    known position, when that isn't all of them."""
    days_now, clicks_now, impressions_now, positions_now, placed_now = (*now, now[2])[:5]
    days_before, clicks_before, impressions_before, positions_before, placed_before = (*before, before[2])[:5]
    if not sum(placed_now) or not sum(placed_before):                    # no positions at all, so there's nothing to read from its test
        placed_now, placed_before = impressions_now, impressions_before
    out = {"clicks": permutation_test(clicks_now, clicks_before, days_now, days_before, n=n),
           "impressions": permutation_test(impressions_now, impressions_before, days_now, days_before, n=n)}
    if sum(impressions_now) and sum(impressions_before):
        out["ctr"] = ratio_test(clicks_now, impressions_now, clicks_before, impressions_before, days_now, days_before, n=n)
        out["position"] = ratio_test(positions_now, placed_now, positions_before, placed_before, days_now, days_before, n=n)
    return out


def two_proportion(c1, n1, c0, n0):
    """Classic two-proportion z test. It treats every impression as independent. Search data is not, because a
    query's impressions move together, so it overstates certainty. Use ratio_test for decisions and this for
    reference."""
    if not n1 or not n0:
        raise ValueError("no impressions")
    rate_now, rate_before = c1 / n1, c0 / n0
    pooled_rate = (c1 + c0) / (n1 + n0)
    standard_error = math.sqrt(pooled_rate * (1 - pooled_rate) * (1 / n1 + 1 / n0)) if 0 < pooled_rate < 1 else 0.0
    z = (rate_now - rate_before) / standard_error if standard_error else 0.0
    return {"diff": rate_now - rate_before, "z": z, "p": math.erfc(abs(z) / math.sqrt(2))}


def change_point(values, days=None, min_len=7, n=2000, seed=17):
    """The split that best separates the series into a higher and a lower run of days, with at least min_len days
    each side. The p-value is how often a weekday-preserving reshuffle of the days produces a split at least as
    strong. Splits are scored on ranks with Pettitt's statistic, so one extreme day moves the score by one rank and not
    by its size. Before and after are medians for the same reason."""
    if len(values) < 2 * min_len:
        return None
    count = len(values)
    order = sorted(range(count), key=lambda i: values[i])
    ranks = [0.0] * count
    start = 0
    while start < count:
        # Tied values share their average rank.
        end = start
        while end + 1 < count and values[order[end + 1]] == values[order[start]]:
            end += 1
        for position in range(start, end + 1):
            ranks[order[position]] = (start + end) / 2 + 1
        start = end + 1

    def best_split(series):
        running_sum, best_index, best_score = 0.0, None, -1.0
        for split in range(1, len(series)):
            running_sum += series[split - 1]
            if split < min_len or len(series) - split < min_len:
                continue
            score = abs(2 * running_sum - split * (len(series) + 1))
            if score > best_score:
                best_index, best_score = split, score
        return best_index, best_score

    # The reshuffles permute the ranks. That gives the same statistic and the same p as permuting the values.
    split_index, split_score = best_split(ranks)
    strata = _strata(days)
    rng = random.Random(seed)
    hits = 0
    for _ in range(n):
        if strata is None:
            shuffled = ranks[:]
            rng.shuffle(shuffled)
        else:
            by_weekday = {}
            for rank, weekday in zip(ranks, strata):
                by_weekday.setdefault(weekday, []).append(rank)
            for group in by_weekday.values():
                rng.shuffle(group)
            iterators = {weekday: iter(group) for weekday, group in by_weekday.items()}
            shuffled = [next(iterators[weekday]) for weekday in strata]
        if best_split(shuffled)[1] >= split_score - 1e-12:
            hits += 1
    return {"index": split_index, "day": days[split_index] if days else split_index,
            "before": statistics.median(values[:split_index]), "after": statistics.median(values[split_index:]),
            "p": (hits + 1) / (n + 1)}


def holm(pvals):
    """Holm-Bonferroni adjusted p-values, in the order given."""
    count = len(pvals)
    order = sorted(range(count), key=lambda i: pvals[i])
    adjusted = [0.0] * count
    running_max = 0.0
    for rank, index in enumerate(order):
        running_max = max(running_max, min(1.0, (count - rank) * pvals[index]))
        adjusted[index] = running_max
    return adjusted


def p_text(p):
    """A resampling p-value is never zero, so a very small one prints as a bound."""
    return "p<0.001" if p < 0.001 else f"p={p:.3f}"


def no_width(ends):
    """Words to put after an interval whose ends are the same. That happens when every resample gives the same change, for example
    when each weekday moved by the same amount. It isn't a sign of a certain answer. Empty for any other interval."""
    if ends[0] is None or not math.isclose(ends[0], ends[1], rel_tol=1e-9, abs_tol=1e-9):
        return ""
    return " (it has no width because the days hold no variation to measure it from, so don't read it as certain)"


def percent_change(result):
    """The percentage change from bootstrap_diff and its 95% interval, in words."""
    if result["pct"] is None:
        return "no percentage, because the earlier period is zero"
    low, high = result["pct_ci"]
    return f"{result['pct']:+.1f}%, " + ("too few days for an interval" if low is None else f"95% interval {low:+.1f}% to {high:+.1f}%" + (no_width(result["diff_ci"]) or no_width(result["pct_ci"])))


def describe(p, alpha, lowest=0.0):
    """Plain words for a p-value at the stated level. lowest is smallest_p for the days tested."""
    if lowest >= alpha:
        return f"too few days to tell ({p_text(p)}, and with these days it can't get below {alpha})"
    return (f"beyond normal day-to-day variation ({p_text(p)}, below {alpha})" if p < alpha
            else f"can't be told apart from normal day-to-day variation ({p_text(p)}, not below {alpha})")


def box(values):
    """Five-number summary for box plots."""
    ordered = sorted(values)
    quartile = lambda index: statistics.quantiles(ordered, n=4)[index] if len(ordered) >= 2 else ordered[0]
    return {"min": ordered[0], "q1": quartile(0), "median": statistics.median(ordered), "q3": quartile(2), "max": ordered[-1]}


def stratified_rank_test(a, b, days_a, days_b, n=10000, seed=19):
    """Robust two-sided test that group a sits lower or higher than group b, within weekdays. Each value is ranked
    among its weekday's values with ties averaged and scaled to 0..1. The mean scaled rank of a is compared with what
    a within-weekday reshuffle gives. A single spike day counts as one rank, not as its size."""
    import datetime as dt
    weekdays_a = [dt.date.fromisoformat(day).weekday() for day in days_a]
    weekdays_b = [dt.date.fromisoformat(day).weekday() for day in days_b]
    strata = {}
    for value, weekday in zip(a, weekdays_a):
        strata.setdefault(weekday, ([], []))[0].append(value)
    for value, weekday in zip(b, weekdays_b):
        strata.setdefault(weekday, ([], []))[1].append(value)
    pools = []
    for values_a, values_b in strata.values():
        values = values_a + values_b
        order = sorted(range(len(values)), key=lambda i: values[i])
        ranks = [0.0] * len(values)
        start = 0
        while start < len(order):
            end = start
            while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
                end += 1
            for position in range(start, end + 1):
                ranks[order[position]] = ((start + end) / 2 + 1) / (len(values) + 1)
            start = end + 1
        pools.append((ranks, len(values_a)))
    count_a = sum(size_a for _ranks, size_a in pools)
    if not count_a:
        raise ValueError("no recent days")
    mean_rank_of_a = lambda: sum(sum(ranks[:size_a]) for ranks, size_a in pools) / count_a
    observed = sum(sum(ranks[:size_a]) for ranks, size_a in pools) / count_a
    centre = sum(sum(ranks) / len(ranks) * size_a for ranks, size_a in pools) / count_a
    rng = random.Random(seed)
    hits = 0
    for _ in range(n):
        for ranks, _size_a in pools:
            rng.shuffle(ranks)
        if abs(mean_rank_of_a() - centre) >= abs(observed - centre) - 1e-12:
            hits += 1
    return {"mean_rank": observed, "expected_rank": centre, "p": (hits + 1) / (n + 1)}


def median_by_weekday(base_days, base_values, target_days):
    """Expected value for each target day: the MEDIAN of the baseline days on the same weekday, robust to spikes."""
    import datetime as dt
    by_weekday = {}
    for day, value in zip(base_days, base_values):
        by_weekday.setdefault(dt.date.fromisoformat(day).weekday(), []).append(value)
    target_weekdays = (dt.date.fromisoformat(day).weekday() for day in target_days)
    return [(statistics.median(by_weekday[weekday]) if weekday in by_weekday else None) for weekday in target_weekdays]
