"""Makes the simulated figures in docs/page-tests.md ("How it's worked out").

    python3 tests/simulate_page_tests.py              the table in the guide (some minutes)
    python3 tests/simulate_page_tests.py --trials 50  a quick look

Each trial is one made-up test, and its seed is its number, so the same command always gives the same table.

- Page n of a group has 2000 / n ** 0.8 clicks before the change, and 20 times as many impressions in both periods.
- After it, the log of its clicks moves by a normal draw that its pair shares (standard deviation 0.10) plus one of its own (0.05).
- The changed page of each pair also gets the effect: its clicks are multiplied by 1.10, or by 1 when there is none.
- "found" is what the toolkit calls beyond chance: p under 0.05 and a 95% range without zero, on clicks.
- "holds" is how often the 95% range has the real effect in it.
- "correlation" is between the log changes of the two pages of a pair, without the effect. In theory it's 0.10² / (0.10² + 0.05²) = 0.80.
"""
import argparse
import math
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from toolkit import pages  # noqa: E402

SHARED, OWN = .10, .05
CASES = [(count, lift, paired) for count in (10, 20, 60) for lift in (1.1, 1) for paired in (True, False)]          # pairs, effect, with the pairs


def made_up(seed, count, lift):
    """(changed, unchanged), each a list of page vectors in the order of the pairs."""
    rng, sides = random.Random(seed), ([], [])
    for n in range(count):
        size, shared = 2000 / (n + 1) ** .8, rng.gauss(0, SHARED)
        for side, more in zip(sides, (lift, 1)):
            after = size * math.exp(shared + rng.gauss(0, OWN)) * more
            side.append([size, size * 20, 0, 0, 0, 0, after, size * 20, 0, 0, 0, 0])
    return sides


def trial(job):
    seed, count, lift, paired = job
    _gap, low, high, p = pages.compare(*made_up(seed, count, lift), seed=seed, paired=paired)[0]
    return p < .05 and not low <= 0 <= high, low <= math.log(lift) <= high


def correlation(count, trials):
    moves = [[math.log(page[6] / page[0]) for page in side] for seed in range(trials) for side in made_up(seed, count, 1)]
    one, other = sum(moves[::2], []), sum(moves[1::2], [])
    mean = [sum(side) / len(side) for side in (one, other)]
    spread = [sum((value - middle) ** 2 for value in side) for side, middle in zip((one, other), mean)]
    return sum((a - mean[0]) * (b - mean[1]) for a, b in zip(one, other)) / math.sqrt(spread[0] * spread[1])


def table(trials, cases=CASES):
    """[(pairs, effect, paired, found, holds)], with the last two as shares of the trials."""
    out = []
    with ProcessPoolExecutor() as pool:
        for case in cases:
            results = list(pool.map(trial, [(seed, *case) for seed in range(trials)], chunksize=10))
            out.append((*case, *(sum(column) / trials for column in zip(*results))))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="The simulated figures in docs/page-tests.md")
    parser.add_argument("--trials", type=int, default=2000)
    trials = parser.parse_args().trials
    print(f"{trials} trials a row, seeds 0 to {trials - 1}. Correlation in a pair: {correlation(20, trials):.3f}\n")
    print("| Pairs | Effect | Compared | Found | Range holds the effect |\n|---|---|---|---|---|")
    for count, lift, paired, found, holds in table(trials):
        print(f"| {count} | {'none' if lift == 1 else f'+{100 * (lift - 1):.0f}%'} | {'in pairs' if paired else 'as two groups'} | {100 * found:.1f}% | {100 * holds:.1f}% |")
