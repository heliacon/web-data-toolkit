"""When the numbers seem to disagree, such as impressions up and clicks down. It says which of six patterns the change fits and
holds the possible explanations against it, with the evidence for and against each one.

An average can move because of which searches you show up for, without anything happening to the ones you already had. So every
change is split into parts by search (the query_cohorts report) and the parts add up to it. A part that goes the same way as the
change is evidence for its explanation. One that goes the other way, or is too small to matter, is evidence against it."""
import datetime as dt

from . import stats as S
from .cohorts import DESKTOP, NO_QUERIES, PHONE, SAME_PLACE
from .diagnose import _outlier_days
from .events import affects, breaks_in
from .findings import Findings, against_dates, as_number, known_p
from .measures import KEPT, splits, uneven
from .reports import periods, placed
from .summary import signed, sizes

LITTLE = 10                                      # a part under this % of the change doesn't explain it
FEW = 3                                          # this many odd days are always worth a look, however short the periods
SEEN = .05                                       # Search Console shows positions to one decimal, so less than this can't be seen
UNIT = {"clicks": "clicks a day", "impressions": "impressions a day", "ctr": "points of CTR", "position": "places"}
# What has to have happened, the words for it and the numbers its explanations are held against.
PATTERNS = {
    "impressions_up_clicks_down": ({"impressions": "up", "clicks": "down"}, "Impressions rose and clicks fell", ("clicks", "impressions", "ctr")),
    "position_better_clicks_down": ({"position": "down", "clicks": "down"}, "The average position improved and clicks fell", ("clicks", "position")),
    "position_worse_clicks_up": ({"position": "up", "clicks": "up"}, "The average position got worse and clicks rose", ("clicks", "position")),
    "ctr_up_clicks_down": ({"ctr": "up", "clicks": "down"}, "CTR improved and clicks fell", ("clicks", "ctr", "impressions")),
    "position_level_clicks_down": ({"position": "level", "clicks": "down"}, "The average position held and clicks fell", ("clicks", "impressions")),
}
DEVICE = {PHONE: "phone", DESKTOP: "desktop", "TABLET": "tablet"}


def direction(change, p, alpha, least=0.0, most=None):
    """Which way a number went. change is weekday-adjusted, like its p-value. Without a clear change it's level, unless it moved by
    more than most: then it may well have moved and nobody can tell from these days, which is unclear."""
    if abs(change) <= least:
        return "level"
    if p >= alpha:
        return "level" if most is None or abs(change) < most else "unclear"
    return "up" if change > 0 else "down"


def fitting(moves):
    """The patterns that the directions fit. moves is {number: up, down or level}. For the position, down is better."""
    return [name for name, (needs, _words, _numbers) in PATTERNS.items() if all(moves.get(number) == way for number, way in needs.items())]


def counted(number, what):
    return f"{number:,} {what if number != 1 else {'searches': 'search', 'pages': 'page'}[what]}"


def about(name, rows, what):
    """What the explanation is and the figures that describe it."""
    site = {row["state"]: row for row in rows if row["level"] == "site"}
    count = lambda state: int(site[state]["items"]) if state in site else 0
    if name == "different":
        return f"Different {what}: {count('new'):,} new and {count('lost'):,} lost", {"new": count("new"), "lost": count("lost")}
    if name == "shown":
        kept = sum(count(state) for state in KEPT)
        return f"The {counted(kept, what)} you had in both periods {'was' if kept == 1 else 'were'} shown more or less often", {"kept": kept}
    if name == "moved":
        higher, lower, less, unknown = (count(state) for state in ("both, higher", "both, lower", "both, same place", "both"))
        return (f"Places changed: {counted(higher, what)} moved up and {lower:,} down by {SAME_PLACE} or more, and {less:,} by less than that or not at all"
                + (f". {unknown:,} can't be compared, because no device and country had {'it' if unknown == 1 else 'them'} in both periods" if unknown else "")), {"higher": higher, "lower": lower, "less": less, "unknown": unknown}
    if name == "same_place":
        kept = sum(count(state) for state in ("both, same place", "both"))
        return f"The click rate changed{' at the same place' if what == 'searches' else ''}: {counted(kept, what)}", {"kept": kept}
    return {"not_named": "Searches that Google doesn't name", "mix": f"The {what} you had in both periods were shown on other devices or in other countries"}[name], {}


def next_check(name, what):
    return {"different": "see which ones with `run movers`" + (" and whether they're searches you want" if what == "searches" else ""),
            "shown": "look at Google Trends, because this data can't tell fewer people searching from Google showing you less often" if what == "searches" else "see whether the subject is still news",
            "moved": "see which ones with `run movers` and what changed on their pages",
            "same_place": "search for a few of them and look at what's above you, then at your title and snippet" if what == "searches" else "look at the titles and pictures",
            "not_named": "see which page groups moved with `run contribution`, because there are no queries to look at",
            "mix": "see where the impressions went with `run devices` and `run countries`"}[name]


def amount(value, number):
    return signed(value) if number in ("clicks", "impressions") else f"{value:+.2f}" if round(value, 2) else "0.00"


def weigh(parts, changes, numbers):
    """The evidence for and against one explanation, as [(number, part, whole change)] twice."""
    fits, against = [], []
    for number in numbers:
        if number in parts and changes.get(number):
            part, change = parts[number], changes[number]
            (fits if part * change > 0 and abs(part) >= LITTLE / 100 * abs(change) else against).append((number, part, change))
    return fits, against


def said(evidence, fits):
    lines = [f"{amount(part, number)} {UNIT[number]} (the whole change is {amount(change, number)})" for number, part, change in evidence]
    return (" For: " if fits else " Against: ") + "; ".join(lines) + "." if lines else ""


def by_day(rows, device=None):
    """{period: (days, clicks, impressions, position sums, impressions with a position)} of the whole site or of one device. A device with no row on a day has zeros."""
    out = {}
    for period in ("now", "prev"):
        days = sorted({row["day"] for row in rows if row["period"] == period})
        total = {day: [0, 0, 0.0, 0] for day in days}
        for row in rows:
            if row["period"] == period and device in (None, row["device"]):
                for index, value in enumerate((row["clicks"], row["impressions"], row["position_sum"], placed(row))):
                    total[row["day"]][index] += value or 0
        out[period] = (days, *([total[day][index] for day in days] for index in range(4)))
    return out


def device_split(rows, alpha):
    """The device that fell, the other one and their figures, when phone or desktop fell, the other one didn't and their shares of the
    clicks changed by more than normal. Two devices that both fall can look different because one has fewer clicks to test."""
    series = {device: by_day(rows, device) for device in (PHONE, DESKTOP)}
    if not all(sum(one["prev"][1]) for one in series.values()) or not any(sum(one["now"][1]) for one in series.values()):
        return None
    tests = {device: S.permutation_test(one["now"][1], one["prev"][1], one["now"][0], one["prev"][0]) for device, one in series.items()}
    p = dict(zip(tests, S.holm([test["p"] for test in tests.values()])))
    way = {device: direction(test["diff"], p[device], alpha) for device, test in tests.items()}
    fell = [device for device in way if way[device] == "down"]
    if len(fell) != 1:
        return None
    fell, other = fell[0], DESKTOP if fell[0] == PHONE else PHONE
    both = {period: [one + two for one, two in zip(series[PHONE][period][1], series[DESKTOP][period][1])] for period in ("now", "prev")}
    share = S.ratio_test(series[fell]["now"][1], both["now"], series[fell]["prev"][1], both["prev"], series[fell]["now"][0], series[fell]["prev"][0])
    if share["p"] >= alpha or share["diff"] >= 0:
        return None
    average = {device: tuple(sum(one[period][1]) / len(one[period][1]) for period in ("prev", "now")) for device, one in series.items()}
    return {"fell": fell, "other": other, "p": p, "average": average, "rose": way[other] == "up", "uneven": uneven(average[fell][1] - average[fell][0], tests[fell]["diff"])}


def explain_devices(ctx, findings, cohorts, split, what):
    """The sixth pattern: one device fell and the other didn't. The two are compared on the same searches and pages, and the
    explanations are held against the change on the device that fell. Without cohorts only the change itself is told."""
    fell, other, p, average = split["fell"], split["other"], split["p"], split["average"]
    figures = {f"{DEVICE[device]}_{period}": value for device in (fell, other) for period, value in zip(("prev", "now"), average[device])}
    told = {device: f"{' -> '.join(sizes(*average[device]))} clicks a day ({S.p_text(p[device])})" for device in (fell, other)}
    findings.add(f"Clicks fell on {DEVICE[fell]}: {told[fell]}. " + (f"They rose on {DEVICE[other]}: {told[other]}." if split["rose"] else f"The change on {DEVICE[other]} can't be told apart from normal day-to-day variation: {told[other]}.")
                 + " The split between them changed by more than normal day-to-day variation.",
                 "daily_devices", "device_pattern", fell=DEVICE[fell], other=DEVICE[other], rose=split["rose"], **figures)
    if cohorts is None:
        return
    if what == "searches":
        try:
            result = ctx["run"]("same_on_devices", ctx["start"], ctx["end"], ctx["compare"])
            findings.sources.append(result["folder"])
            rows = {row["value"]: row for row in result["rows"]}
            told = [f"{DEVICE[device]} clicks {row['clicks_per_day_prev']} -> {row['clicks_per_day_now']} a day, impressions {row['impressions_per_day_prev']} -> {row['impressions_per_day_now']} a day, "
                    f"CTR {row['ctr_prev']} -> {row['ctr_now']}, position {row['position_prev']} -> {row['position_now']}" for device, row in ((device, rows[device]) for device in (fell, other))]
            pairs = int(rows[fell]["items"])
            findings.add(f"On the {pairs:,} pair{'' if pairs == 1 else 's'} of a search and a page that both devices had in both periods: " + "; ".join(told) + ".", "same_on_devices", "same_on_devices",
                         pairs=pairs, rows=[{name: rows[device][name] for name in rows[device] if name not in ("level", "items")} for device in (fell, other)])
        except SystemExit as error:
            findings.add(f"The devices couldn't be compared on the same searches: {error}", "same_on_devices", "not_measured", what="same_on_devices", why=str(error))
    rows = [dict(row, level="site") for row in cohorts if row["level"] == "device" and row["value"] == fell]
    change = average[fell][1] - average[fell][0]
    words = {"different": f"new and lost {what}", "shown": f"the same {what} shown more or less often", "mix": f"the same {what} shown in other countries", "moved": f"{what} that changed places",
             "same_place": "click rate at the same place" if what == "searches" else "click rate", "not_named": "searches that Google doesn't name"}
    parts = []
    for name, found in heard(splits(rows), rows, what):          # rows are this device's own
        fits, _against = weigh(found, {"clicks": change}, ("clicks",))
        parts.append({"part": name, "clicks_change_per_day": found["clicks"], "side": "for" if fits else "against"})
    parts.sort(key=lambda part: part["clicks_change_per_day"])
    lines = [f" {side.capitalize()}: " + "; ".join(f"{words[part['part']]} {amount(part['clicks_change_per_day'], 'clicks')}" for part in parts if part["side"] == side) + "."
             for side in ("for", "against") if any(part["side"] == side for part in parts)]
    findings.add(f"What could be behind the change on {DEVICE[fell]}, in clicks a day (the whole change is {amount(change, 'clicks')})." + "".join(lines), "query_cohorts", "device_parts",
                 device=DEVICE[fell], change=change, parts=parts)


def heard(parts, rows, what):
    """The explanations that could apply to this data. One that turns out to have no part in the change is still listed, because
    that rules it out."""
    states = {row["state"] for row in rows if row["level"] == "site"}
    return [(name, part) for name, part in parts.items() if not (name == "not_named" and "not named" not in states) and not (name == "moved" and what == "pages")]


def not_comparable(ctx, findings, windows):
    """Tells the known breaks that touch these dates and returns the numbers that can't be compared across them. A break
    says which with "affects". One that says it affects none of these numbers is left out and one that doesn't say is only told."""
    lost = set()
    for known_break in ctx["cfg"].get("known_breaks", []):
        try:
            hit = breaks_in({"known_breaks": [known_break]}, windows)
        except ValueError:
            findings.limit(f"known break with an unreadable date ({known_break['date']}), not checked: {known_break.get('what', '')}")
            continue
        numbers = affects(known_break)
        if hit and numbers != []:
            lost |= set(numbers or [])
            findings.add(f"Known break {known_break['date']}{'..' + known_break['end'] if known_break.get('end') else ''}: {known_break['what'].rstrip('.')}. "
                         + ("What it affects isn't used as evidence here." if numbers else "Rule this out first, because then the numbers disagree in the data and not on your site."),
                         "config known_breaks", "data_break", date=known_break["date"], what=known_break["what"], affects=numbers)
    return lost


def odd_days(ctx, findings, rows):
    """Days far from the rest. When there are more than a few it's the site's rhythm, such as quiet weekends, and there's nothing to leave out."""
    odd = sorted({row["day"] for row in _outlier_days(rows, ctx["cfg"])})
    if odd and len(odd) <= max(FEW, LITTLE / 100 * len(rows)):
        without = sorted({*odd, *ctx.get("exclude", ())})
        findings.add(f"Odd days in these dates: {', '.join(odd)}. They're in all the figures here. See what's left without them by adding `--exclude {','.join(without)}`.", "outlier days", "odd_days", days=odd)


def same_weekdays(ctx, days):
    """What to run instead when the two periods don't have the same weekdays with data."""
    current, before = periods(ctx["start"], ctx["end"], ctx["compare"], ctx["cfg"])
    apart, length = (current[0] - before[0]).days, (current[1] - current[0]).days + 1
    if apart % 7:
        first = current[1] - dt.timedelta(days=length // 7 * 7 - 1)
        return f"Use whole weeks, such as `--start {first} --end {current[1]}`"
    calendar = {"now": current[0], "prev": before[0]}
    held = {period: {(dt.date.fromisoformat(day) - first).days for day in days[period]} for period, first in calendar.items()}
    match = {str(first + dt.timedelta(days=number)) for period, first in calendar.items() for number in held[period] - held["prev" if period == "now" else "now"]}
    if len(match) <= length / 7:
        return f"Leave out the days that the other period doesn't have with `--exclude {','.join(sorted({*match, *ctx.get('exclude', ())}))}`"
    return "Use dates that have data on every day"


def explain_metrics(ctx):
    start, end, compare, search_type = ctx["start"], ctx["end"], ctx["compare"], ctx["search_type"]
    alpha, what = ctx["cfg"].get("stats", {}).get("alpha", 0.05), "pages" if search_type in NO_QUERIES else "searches"
    findings = Findings(f"Numbers that disagree: {start}..{end} against {against_dates(start, end, compare, ctx['cfg'])} (search type {search_type}; significance level {alpha})")
    daily = ctx["run"]("daily_devices", start, end, compare)
    findings.sources.append(daily["folder"])
    for note in daily["notes"]:
        findings.limit(note)
    site = by_day(daily["rows"])
    now, before = site["now"], site["prev"]
    if min(len(now[0]), len(before[0])) < 7 or not sum(now[2]) or not sum(before[2]):
        findings.add("There are fewer than 7 days with data in a period, or no impressions, so nothing can be tested.", "daily_devices", "no_test")
        return findings
    try:
        tests, lowest = S.headline_tests(now, before), S.smallest_p(now[0], before[0])
    except ValueError as error:
        findings.add(f"Nothing can be tested: {error}.", "daily_devices", "no_test")
        return findings
    figures = {}
    for number, value in (("clicks", lambda one: sum(one[1]) / len(one[0])), ("impressions", lambda one: sum(one[2]) / len(one[0])),
                          ("ctr", lambda one: 100 * sum(one[1]) / sum(one[2])), ("position", lambda one: sum(one[3]) / sum(one[4]) + 1)):
        if number != "position" or what == "searches" and sum(now[4]) and sum(before[4]) and S.enough_placed((now[2], now[4]), (before[2], before[4])):          # Discover has none
            figures[number] = (value(before), value(now))
    if what == "searches" and "position" not in figures:
        findings.limit("the average position isn't used, because fewer than half of the impressions in a period have one")
    adjusted = {number: tests[number]["diff"] * (100 if number == "ctr" else 1) for number in figures}
    moves = {number: direction(change, tests[number]["p"], alpha, *((SEEN, SAME_PLACE) if number == "position" else ())) for number, change in adjusted.items()}
    changes = {number: pair[1] - pair[0] for number, pair in figures.items()}
    window = daily["windows"][0]
    lost = not_comparable(ctx, findings, [window["current"], window["comparison"]])
    if "clicks" in lost:
        findings.add("Clicks can't be compared across the known break, so there's nothing to hold the other numbers against. Use dates on one side of it.", "daily_devices", "clicks_not_comparable")
        return findings
    clicks, split = sizes(*figures["clicks"]), device_split(daily["rows"], alpha)
    skewed = [number for number in moves if moves[number] in ("up", "down") and uneven(changes[number], adjusted[number])]
    if skewed or split and split["uneven"]:                  # before anything is said about the averages, because they can go the other way
        like_for_like = f"rose by {amount(adjusted['clicks'], 'clicks').lstrip('+')}" if moves["clicks"] == "up" else f"fell by {amount(-adjusted['clicks'], 'clicks').lstrip('+')}" if moves["clicks"] == "down" else "show a change that can't be told apart from normal day-to-day variation"
        findings.add(f"The two periods don't have the same weekdays with data, and that alone moves the averages too much to explain the rest. Clicks went from {clicks[0]} to {clicks[1]} a day, but with the same weekdays compared they {like_for_like}. "
                     + same_weekdays(ctx, {period: site[period][0] for period in site}) + ".", "daily_devices", "weekday_mix", numbers=skewed, clicks=moves["clicks"], clicks_per_day_prev=figures["clicks"][0], clicks_per_day_now=figures["clicks"][1], clicks_like_for_like=adjusted["clicks"])
        return findings
    findings.add(f"Clicks {clicks[0]} -> {clicks[1]} a day: {S.describe(tests['clicks']['p'], alpha, lowest)}.", "daily_devices", "clicks_test", clicks_per_day_prev=figures["clicks"][0], clicks_per_day_now=figures["clicks"][1],
                 p=known_p(tests["clicks"]["p"]), alpha=alpha, smallest_p=lowest, beyond_normal_variation=moves["clicks"] != "level")
    others = {"impressions": "impressions {} -> {} a day", "ctr": "CTR {:.2f}% -> {:.2f}%", "position": "average position {:.2f} -> {:.2f} (lower is higher on the page)"}
    findings.add("The other numbers: " + "; ".join(words.format(*(sizes(*figures[number]) if number == "impressions" else figures[number])) + f": {S.describe(tests[number]['p'], alpha, lowest)}"
                                                    for number, words in others.items() if number in figures) + ".", "daily_devices", "other_numbers",
                 **{f"{number}_{period}": figures[number][index] for number in others if number in figures for index, period in enumerate(("prev", "now"))}, moves=moves)
    odd_days(ctx, findings, [{"period": period, "day": day, "clicks": count, "impressions": shown} for period in ("prev", "now") for day, count, shown in zip(*site[period][:3])])
    patterns = fitting({number: way for number, way in moves.items() if number not in lost})
    if not patterns and not split:
        findings.add("There are too few days to tell which way the numbers went." if lowest >= alpha else
                     "The change in clicks can't be told apart from normal day-to-day variation, so there's no clear change for the other numbers to disagree with." if moves["clicks"] == "level" else
                     f"Clicks {'rose' if moves['clicks'] == 'up' else 'fell'}, but the numbers to hold against that can't be compared across the known break." if lost else
                     f"Clicks fell and the average position went from {figures['position'][0]:.2f} to {figures['position'][1]:.2f}, which these days can't tell from chance. So it may have held or not." if moves["clicks"] == "down" and moves.get("position") == "unclear" else
                     f"The numbers don't disagree in any of the {len(PATTERNS) + 1} ways this looks for. Use `ask traffic_change` to see what's behind the change in clicks.",
                     "daily_devices", "no_conflict", too_few_days=lowest >= alpha, clicks=moves["clicks"], not_comparable=sorted(lost), position_unclear=moves.get("position") == "unclear")
        findings.limit("no clear change is not the same as no change: a small change can need a longer range to show")
        return findings
    if lost:                                                 # the parts need all four numbers, so only what happened is told
        for name in patterns:
            findings.add(PATTERNS[name][1] + ".", "daily_devices", "pattern", pattern=name)
        if split:
            explain_devices(ctx, findings, None, split, what)
        names = [{"ctr": "CTR"}.get(number, number) for number in UNIT if number in lost]
        findings.limit(f"what's behind it isn't told, because {', '.join(names[:-1]) + ' and ' * (len(names) > 1) + names[-1]} can't be compared across the known break")
        return findings
    cohorts = ctx["run"]("query_cohorts", start, end, compare)
    findings.sources.append(cohorts["folder"])
    if patterns:
        for name in patterns:
            findings.add(PATTERNS[name][1] + ".", "daily_devices", "pattern", pattern=name)
        numbers = [number for number in UNIT if moves.get(number) in ("up", "down") and any(number in PATTERNS[name][2] for name in patterns)]
        toward = lambda item: item[1]["clicks"] * (1 if changes["clicks"] > 0 else -1)
        for name, parts in sorted(heard(splits(cohorts["rows"]), cohorts["rows"], what), key=toward, reverse=True):
            fits, against = weigh(parts, changes, numbers)
            text, described = about(name, cohorts["rows"], what)
            findings.add(f"{text}.{said(fits, True)}{said(against, False)} Next: {next_check(name, what)}." if fits else f"Doesn't explain it: {text[0].lower()}{text[1:]}.{said(against, False)}", "query_cohorts", "explanation", explanation=name, about=what,
                         next_check=next_check(name, what) if fits else None, **described,
                         evidence=[{"number": number, "part": part, "change": change, "side": side} for side, found in (("for", fits), ("against", against)) for number, part, change in found])
    if split:
        explain_devices(ctx, findings, cohorts["rows"], split, what)
    findings.limit("the numbers are tested as a whole. Their parts are arithmetic and aren't tested one by one, so a small part can be chance")
    findings.limit(f"for is a part that goes the same way as the change and is at least {LITTLE}% of it. That fits the explanation and doesn't prove it")
    for note in cohorts["notes"][:2]:
        findings.limit(note)
    findings.limit("this data has no figures for how many people searched, what the results page looked like or what competitors did")
    return findings
