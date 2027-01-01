"""The diagnose playbook, the top-down drill. The rules are the ones in playbooks.py."""
import datetime as dt

from . import stats as S
from .events import break_day, breaks_in
from .findings import Findings, add_ranked, against_dates, changed, ctr_parts, known_p, moves, pct_change, percent, reach_figures
from .reports import derive_outliers, events_between, place_note, placed


def _daily(rows, period):
    """Days, clicks, impressions, position sums and impressions with a position of one period, in day order."""
    period_rows = sorted((row for row in rows if row["period"] == period), key=lambda row: row["day"])
    return ([row["day"] for row in period_rows], [row["clicks"] or 0 for row in period_rows],
            [row["impressions"] or 0 for row in period_rows], [row["position_sum"] or 0.0 for row in period_rows], [placed(row) for row in period_rows])


def _outlier_days(daily_rows, cfg):
    """Days far from their own period's median clicks (the outlier_days rule, robust z above 4), in both periods."""
    flagged = []
    for period in ("prev", "now"):
        rows = [row for row in daily_rows if row["period"] == period]
        marked, _notes = derive_outliers(rows, cfg, None, None, None, None)
        flagged += [row for row in marked if row["outlier"]]
    return flagged


def _known_breaks(findings, cfg, start, end, comparison_start, comparison_end, compare):
    """Lists the known breaks that affect this diagnosis as limits: this year's two windows and, with the previous
    period, last year's two windows that level 5 compares. A break whose date cannot be read is named, not used."""
    readable, unreadable = [], []
    for known_break in cfg.get("known_breaks", []):
        try:
            break_day(known_break["date"])
            if known_break.get("end"):
                break_day(known_break["end"])
            readable.append(known_break)
        except ValueError:
            unreadable.append(known_break)
    year_earlier = lambda day: (dt.date.fromisoformat(day) - dt.timedelta(days=364)).isoformat()
    comparisons = [[(start, end), (comparison_start, comparison_end)]]
    if compare == "previous":
        comparisons.append([(year_earlier(start), year_earlier(end)), (year_earlier(comparison_start), year_earlier(comparison_end))])
    listed = []
    for windows in comparisons:
        listed += [known_break for known_break in breaks_in({"known_breaks": readable}, windows) if known_break not in listed]
    for known_break in listed:
        findings.limit(f"known break {known_break['date']}{'..' + known_break['end'] if known_break.get('end') else ''}: {known_break['what']}")
    for known_break in unreadable:
        findings.limit(f"known break with an unreadable date ({known_break['date']}), not checked: {known_break.get('what', '')}")


def diagnose(ctx):
    """The top-down drill. Each level asks one question and tests it. It goes deeper only where the evidence shows a
    real change."""
    start, end, compare = ctx["start"], ctx["end"], ctx["compare"]
    alpha = ctx["cfg"].get("stats", {}).get("alpha", 0.05)
    findings = Findings(f"Diagnosis: {start}..{end} against {against_dates(start, end, compare, ctx['cfg'])} "
                        f"(search type {ctx['search_type']}; significance level {alpha})")
    daily = ctx["run"]("daily_both", start, end, compare)
    findings.sources.append(daily["folder"])
    days_now, clicks_now, impressions_now, position_sums_now, placed_now = _daily(daily["rows"], "now")
    days_prev, clicks_prev, impressions_prev, position_sums_prev, placed_prev = _daily(daily["rows"], "prev")
    if len(clicks_now) < 7 or len(clicks_prev) < 7:
        findings.add("Level 0: fewer than 7 days with data in a period: no test possible.", "daily_both", "no_test")
        return findings
    if not sum(impressions_now) or not sum(impressions_prev):
        findings.add("Level 0: a period has no impressions: no test possible.", "daily_both", "no_test")
        return findings
    tests = S.headline_tests((days_now, clicks_now, impressions_now, position_sums_now, placed_now), (days_prev, clicks_prev, impressions_prev, position_sums_prev, placed_prev))
    clicks_test, lowest = tests["clicks"], S.smallest_p(days_now, days_prev)
    clicks_interval = S.bootstrap_diff(clicks_now, clicks_prev, days_now, days_prev)
    findings.add(f"Level 0 - did clicks change? {clicks_interval['base']:.1f} -> {clicks_interval['now']:.1f} clicks/day "
                 f"({S.percent_change(clicks_interval)}): {S.describe(clicks_test['p'], alpha, lowest)}; weekdays compared with the same weekdays.", "daily_both",
                 "clicks_test", clicks_per_day_prev=clicks_interval["base"], clicks_per_day_now=clicks_interval["now"], p=known_p(clicks_test["p"]), alpha=alpha,
                 smallest_p=lowest, beyond_normal_variation=clicks_test["p"] < alpha,
                 clicks_change_pct=clicks_interval["pct"], clicks_change_pct_interval=list(clicks_interval["pct_ci"]) if clicks_interval["pct"] is not None else None)
    ctr_test, position_test, impressions_test = tests["ctr"], tests["position"], tests["impressions"]
    ctr_range = "too few days for an interval" if ctr_test["ci"][0] is None else f"interval of the change {ctr_test['ci'][0]:+.4f} to {ctr_test['ci'][1]:+.4f}" + S.no_width(ctr_test["ci"])
    if round(ctr_test["mix"], 4):
        ctr_range += f", after taking out {ctr_test['mix']:+.4f} because the periods hold different weekdays"
    impressions_adjusted, impressions_base, _weights = S._adjusted(impressions_now, impressions_prev, S._strata(days_now), S._strata(days_prev))
    position_text, position = "", {}
    for note in place_note(daily["rows"]):
        findings.limit(note[len("CHECK: "):])
    if sum(placed_prev) and sum(placed_now) and not S.enough_placed((impressions_now, placed_now), (impressions_prev, placed_prev)):
        position_text = "; the average position isn't compared, because fewer than half of the impressions in a period have one"
    elif sum(placed_prev) and sum(placed_now):                                            # Discover has no positions
        before, now = (sum(sums) / sum(shown) + 1 for sums, shown in ((position_sums_prev, placed_prev), (position_sums_now, placed_now)))
        position_text = f"; average position {before:.2f} -> {now:.2f} ({S.p_text(position_test['p'])}, tested with weekdays matched; lower is higher on the page)"
        position = {"position": {"prev": before, "now": now, "p": known_p(position_test["p"])}}
    findings.add(f"Level 0 - the other headline measures: impressions {impressions_base:.0f} -> {impressions_adjusted:.0f}/day ({S.describe(impressions_test['p'], alpha, lowest)}); "
                 f"CTR {sum(clicks_prev) / sum(impressions_prev):.4f} -> {sum(clicks_now) / sum(impressions_now):.4f} ({ctr_range}, {S.p_text(ctr_test['p'])})"
                 + position_text + ".", "daily_both",
                 "other_tests", impressions={"prev": impressions_base, "now": impressions_adjusted, "p": known_p(impressions_test["p"])},
                 ctr={"prev": sum(clicks_prev) / sum(impressions_prev), "now": sum(clicks_now) / sum(impressions_now), "interval": list(ctr_test["ci"]), "p": known_p(ctr_test["p"])},
                 **position)
    outlier_days = _outlier_days(daily["rows"], ctx["cfg"])
    hidden = False          # a change that only shows without the outlier days
    if outlier_days:
        skipped = {row["day"] for row in outlier_days}
        kept_now = [(day, clicks) for day, clicks in zip(days_now, clicks_now) if day not in skipped]
        kept_prev = [(day, clicks) for day, clicks in zip(days_prev, clicks_prev) if day not in skipped]
        odd = [{column: row[column] for column in ("day", "clicks", "robust_z")} for row in outlier_days]
        listing = "; ".join(f"{row['day']} ({row['clicks']} clicks, robust z {row['robust_z']})" for row in outlier_days)
        if len(kept_now) >= 7 and len(kept_prev) >= 7:
            without_test = S.permutation_test([c for _d, c in kept_now], [c for _d, c in kept_prev], [d for d, _c in kept_now], [d for d, _c in kept_prev], n=10000)
            without = S.bootstrap_diff([c for _d, c in kept_now], [c for _d, c in kept_prev], [d for d, _c in kept_now], [d for d, _c in kept_prev])
            hidden = clicks_test["p"] >= alpha > without_test["p"]
            findings.add(f"Level 0 - outlier days: {listing}. Without them: {without['base']:.1f} -> {without['now']:.1f} clicks/day "
                         f"({S.percent_change(without)}): {S.describe(without_test['p'], alpha, S.smallest_p([d for d, _c in kept_now], [d for d, _c in kept_prev]))}. "
                         "The levels below include them; level 3 also lists the pages without them.", "outlier days",
                         "outlier_days", days=odd, clicks_per_day_prev=without["base"], clicks_per_day_now=without["now"], p=known_p(without_test["p"]),
                         beyond_normal_variation=without_test["p"] < alpha, clicks_change_pct=without["pct"],
                         clicks_change_pct_interval=list(without["pct_ci"]) if without["pct"] is not None else None)
        else:
            findings.add(f"Level 0 - outlier days: {listing}. Too few days remain without them for a test.", "outlier days", "outlier_days", days=odd)
    comparison_start, comparison_end = daily["windows"][0]["comparison"]
    if clicks_test["p"] >= alpha:
        _known_breaks(findings, ctx["cfg"], start, end, comparison_start, comparison_end, compare)
        findings.add("Stopped at level 0: " + ("there are too few days to tell whether clicks changed. " if lowest >= alpha else
                     "the change in clicks can't be told apart from normal day-to-day variation, but without the outlier days it can. " if hidden else
                     "the change in clicks can't be told apart from normal day-to-day variation, so there's no clear change to explain yet. ") +
                     (f"To look at that change, find out what caused those days and run again with `--exclude {','.join(sorted({row['day'] for row in outlier_days}))}`." if hidden
                      else "Run again with a longer range, or `--compare yoy`."), "decision", "stopped", too_few_days=lowest >= alpha, hidden_by_outlier_days=hidden)
        findings.limit("not significant is not the same as no change: a real but small change can need a longer range to show")
        return findings
    contribution = ctx["run"]("contribution", start, end, compare)
    findings.sources.append(contribution["folder"])
    from_impressions = sum(row["from_impressions"] for row in contribution["rows"])
    from_click_rate = sum(row["from_click_rate"] for row in contribution["rows"])
    total_change = from_impressions + from_click_rate
    route = "impressions" if abs(from_impressions) >= abs(from_click_rate) else "click rate"
    findings.add(f"Level 1 - through what? Of {total_change:+.2f} clicks/day, {from_impressions:+.2f} from impressions and {from_click_rate:+.2f} from click rate: "
                 f"mostly {route}. Next: {'demand and visibility' if route == 'impressions' else 'ranking or presentation'}.", "contribution",
                 "routes", clicks_change_per_day=total_change, from_impressions=from_impressions, from_click_rate=from_click_rate, mostly=route)
    if route == "impressions":
        query_classes = ctx["run"]("query_classes", start, end, compare)
        findings.sources.append(query_classes["folder"])
        add_ranked(findings, query_classes, "query_class", "query class (level 2a)", "query_classes")
        reach = ctx["run"]("reach", start, end, compare)
        findings.sources.append(reach["folder"])
        pages_now = sum(int(row["pages_now"]) for row in reach["rows"])
        pages_prev = sum(int(row["pages_prev"]) for row in reach["rows"])
        findings.add(f"Level 2a - demand or visibility? Pages with impressions {pages_prev} -> {pages_now} ({percent(pct_change(pages_now, pages_prev))}). Brand moving with non-brand points "
                     "to demand or tracking; non-brand alone and fewer pages point to visibility.", "reach", "reach", **reach_figures(reach, pages_prev, pages_now))
    else:
        ctr_drivers = ctx["run"]("ctr_drivers", start, end, compare)
        findings.sources.append(ctr_drivers["folder"])
        if ctr_drivers["notes"]:
            findings.add("Level 2b - ranking or presentation? " + ctr_drivers["notes"][0] + ".", "ctr_drivers", "position_buckets",
                         **ctr_parts(ctr_drivers["rows"]), rows=[{column: row[column] for column in ("bucket", "ctr_prev", "ctr_now", "from_position_mix")} for row in ctr_drivers["rows"]])
        devices = ctx["run"]("devices", start, end, compare)
        findings.sources.append(devices["folder"])
        findings.add("Level 2b - by device (a shift towards a device with a lower click rate lowers site CTR with no change on any device): " + "; ".join(
            f"{row['device'] or 'no device given'} impressions {row['impressions_per_day_prev']} -> {row['impressions_per_day_now']}/day, CTR {row['ctr_prev']:.4f} -> {row['ctr_now']:.4f}"
            for row in devices["rows"]) + ".", "devices", "by_device", rows=[{column: row[column] for column in (
                "device", "impressions_per_day_prev", "impressions_per_day_now", "ctr_prev", "ctr_now")} for row in devices["rows"]])
        if ctx.get("engine", ctx["cfg"].get("engine")) == "bigquery":
            appearance = ctx["run"]("appearance", start, end, compare)
            findings.sources.append(appearance["folder"])
            top_appearances = [row for row in appearance["rows"] if row["appearance"] != "(all)"][:6]
            findings.add("Level 2b - by search appearance, largest click change first (rows overlap): " + ("; ".join(
                f"{row['appearance']} {row['clicks_change_per_day']:+g} clicks/day, share of impressions {row.get('impression_share_prev')} -> {row.get('impression_share_now')}"
                for row in top_appearances) or "no search appearance in either period") + ".", "appearance", "by_appearance", rows=moves(top_appearances, "appearance"))
        else:
            findings.limit("search appearance (rich results) not tested: the local copy does not keep it; run on the BigQuery export to include it")
    # Each segment's current days are tested against its own days in the comparison window, with one query per
    # window. A day with data but no row for a segment counts as 0 clicks for that segment.
    segments_now = ctx["run"]("daily_segments", start, end)
    segments_before = ctx["run"]("daily_segments", comparison_start, comparison_end)
    findings.sources += [segments_now["folder"], segments_before["folder"]]
    segments = sorted({row["segment"] for row in segments_now["rows"] + segments_before["rows"]})

    def clicks_by_day(rows, segment):
        days = sorted({row["day"] for row in rows})
        segment_clicks = {row["day"]: row["clicks"] or 0 for row in rows if row["segment"] == segment}
        return days, [segment_clicks.get(day, 0) for day in days]

    tests = []
    for segment in segments:
        days_in_now, values_now = clicks_by_day(segments_now["rows"], segment)
        days_in_before, values_before = clicks_by_day(segments_before["rows"], segment)
        if len(days_in_now) >= 3 and len(days_in_before) >= 3:
            tests.append((segment, S.stratified_rank_test(values_now, values_before, days_in_now, days_in_before, n=4000)["p"]))
    adjusted_p = dict(zip([segment for segment, _p in tests], S.holm([p for _segment, p in tests])))
    ranked = sorted(contribution["rows"], key=lambda row: abs(row["clicks_change_per_day"]), reverse=True)
    findings.add("Level 3 - where? Segments, largest change first, with p adjusted for testing several (Holm): " + "; ".join(
        f"{row['segment']} {row['clicks_change_per_day']:+g}/day ({'' if row['share_of_total_change_pct'] is None else str(row['share_of_total_change_pct']) + '% of the change, '}adj. "
        f"{S.p_text(adjusted_p.get(row['segment'], float('nan')))})" for row in ranked) + ".", "contribution + daily_segments",
        "segments", rows=[{**moved, "adjusted_p": known_p(adjusted_p.get(moved["segment"]))} for moved in moves(ranked, "segment", "share_of_total_change_pct")])
    top_segment = next((row for row in ranked if adjusted_p.get(row["segment"], 1) < alpha), None)
    if top_segment:
        drill = ctx["run"]("segment_drill", start, end, compare, segment=top_segment["segment"])
        findings.sources.append(drill["folder"])
        pages = [row for row in drill["rows"] if row["level"] == "page"][:5]
        queries = [row for row in drill["rows"] if row["level"] == "query"][:5]
        findings.add(f"Level 3 - inside {top_segment['segment']}: pages " + "; ".join(f"{row['key']} {row['clicks_change_per_day']:+g}" for row in pages)
                     + "; queries " + "; ".join(f"{row['key']} {row['clicks_change_per_day']:+g}" for row in queries) + ". " + (drill["notes"][0] if drill["notes"] else ""), "segment_drill",
                     "inside_segment", segment=top_segment["segment"], pages=moves(pages, "key"), queries=moves(queries, "key"))
        if outlier_days:
            days_left_out = sorted({row["day"] for row in outlier_days})
            drill_without = ctx["run"]("segment_drill", start, end, compare, exclude=days_left_out, segment=top_segment["segment"])
            findings.sources.append(drill_without["folder"])
            pages = [row for row in drill_without["rows"] if row["level"] == "page"][:5]
            queries = [row for row in drill_without["rows"] if row["level"] == "query"][:5]
            findings.add(f"Level 3 - inside {top_segment['segment']} without the outlier days ({', '.join(days_left_out)}): pages "
                         + "; ".join(f"{row['key']} {row['clicks_change_per_day']:+g}" for row in pages)
                         + "; queries " + "; ".join(f"{row['key']} {row['clicks_change_per_day']:+g}" for row in queries) + ".", "segment_drill without outlier days",
                         "inside_segment_without_outlier_days", segment=top_segment["segment"], days=days_left_out, pages=moves(pages, "key"), queries=moves(queries, "key"))
    else:
        findings.add("Level 3 - no single segment's change is beyond normal variation after adjustment, so the test can't say where the change is. It may be spread over several.", "decision", "no_single_segment")
    # With yoy the two periods are a year apart, so a step is looked for inside the current period only.
    series_days, series_clicks = (days_now, clicks_now) if compare == "yoy" else (days_prev + days_now, clicks_prev + clicks_now)
    step = S.change_point(series_clicks, series_days)
    if compare == "yoy" and not step:
        findings.add("Level 4 - when? With --compare yoy a step is looked for inside the current period only, which is too short "
                     "(14 days needed). Run with the previous period to date it.", "decision", "no_step")
    if step:
        step_day = dt.date.fromisoformat(step["day"])
        near = events_between(ctx["cfg"], step_day - dt.timedelta(days=3), step_day + dt.timedelta(days=3))
        findings.add(f"Level 4 - when? The strongest step is on {step['day']} ({step['before']:.1f} -> {step['after']:.1f} clicks/day, medians, {S.p_text(step['p'])}). "
                     + (f"Events within 3 days: {'; '.join(near)}." if near else "No recorded event within 3 days: add releases, tests and migrations with `event add`."),
                     "change_point", "step", day=step["day"], clicks_per_day_prev=step["before"], clicks_per_day_now=step["after"], p=known_p(step["p"]), events=list(near))
        if step["p"] < alpha and any(event.startswith("google") for event in near):
            findings.add("Level 4 - an update coincides: run the update_impact playbook for the movers inside the window and their control.", "decision", "update_coincides")
    if compare == "previous":
        try:
            last_year = ctx["run"]("overview", (dt.date.fromisoformat(start) - dt.timedelta(days=364)).isoformat(), (dt.date.fromisoformat(end) - dt.timedelta(days=364)).isoformat(), "previous")
            findings.sources.append(last_year["folder"])
            last_year_site = next((row for row in last_year["rows"] if row.get("source_table") == "searchdata_site_impression"), None)
            if last_year_site:
                findings.add(f"Level 5 - seasonal? The same two periods last year {changed(last_year_site['clicks_change_pct'])} (this year: {S.percent_change(clicks_interval).split(', ')[0]}). "
                             "Three complete years are needed to call it seasonal (run yoy_health).", "overview (last year)", "last_year", clicks_change_pct=last_year_site["clicks_change_pct"],
                             this_year_pct=clicks_interval["pct"])
        except SystemExit as error:
            findings.add(f"Level 5 - no comparison with last year: {error}", "overview (last year)", "not_measured", what="last_year", why=str(error))
    findings.limit(f"tests compare days, weekday-matched; p-values are at the {alpha} level and stated; segment p-values are Holm-adjusted")
    findings.limit("a change point or an overlapping event is timing, not cause")
    _known_breaks(findings, ctx["cfg"], start, end, comparison_start, comparison_end, compare)
    return findings
