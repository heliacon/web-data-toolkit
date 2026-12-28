"""The few sentences above a playbook's findings. They're made from the findings' figures, so nothing in them is new:
what changed, whether it's real, where, through what and what else is in the dates."""
import datetime as dt

TIMING = "That's timing and doesn't show a cause."
WORK = {"low_ctr": "It gets fewer clicks than its position should bring", "near_page_one": "It's just off page one", "fading": "It has been losing clicks for months",
        "competing": "It takes turns with another of your pages"}


def size(value):
    """1236.14 as 1,236 and 25.7 as 25.7: whole numbers once a decimal says nothing."""
    return "0" if not value else f"{value:,.0f}" if abs(value) >= 1000 else f"{value:,.1f}"


def signed(value):
    text = f"{value:+,.0f}" if abs(value) >= 1000 else f"{value:+,.1f}"
    return "0.0" if text in ("+0.0", "-0.0") else text


def long_day(iso):
    day = dt.date.fromisoformat(str(iso)[:10])
    return f"{day.day} {day:%B %Y}"


def clicks(before, now, pct=None):
    if size(before) == size(now):
        return f"Clicks stayed at {size(now)} a day."
    return f"Clicks {'fell' if now < before else 'rose'} from {size(before)} to {size(now)} a day" + (f" ({pct:+}%)." if pct is not None else ".")


def largest(rows):
    """The group that moved most and the runner-up when it moved the other way. The rows come largest first."""
    rows = [(row["segment"], row["clicks_change_per_day"]) for row in rows if row["clicks_change_per_day"]]
    if not rows:
        return None
    (name, change), other = rows[0], rows[1] if len(rows) > 1 else None
    text = f"The biggest change is in {name} ({signed(change)} a day)"
    return text + (f", while {other[0]} went the other way ({signed(other[1])} a day)." if other and (other[1] > 0) != (change > 0) else ".")


def routes(figures):
    parts = sorted((("click rate", figures["from_click_rate"]), ("impressions", figures["from_impressions"])), key=lambda part: -abs(part[1]))
    (first, most), (second, rest) = parts
    return f"{first.capitalize()} {'accounts' if first == 'click rate' else 'account'} for {signed(most)} clicks a day and {second} for {signed(rest)}."


def odd_days(days):
    return f"the odd day ({long_day(days[0])})" if len(days) == 1 else f"the {len(days)} odd days"


def reach(figures, against):
    change = f" ({figures['change_pct']:+}%)" if figures["change_pct"] else ""
    return f"Pages with impressions against {against}: {figures['pages_prev']:,} before and {figures['pages_now']:,} now{change}."


def months(rows):
    known = [row["clicks_change_pct"] for row in rows if row["clicks_change_pct"] is not None]
    down = sum(change < 0 for change in known)
    return f"Clicks were down on last year in {down} of {len(known)} months." if len(known) > 1 else None          # one month is the headline again


def summary(data):
    """data is Findings.as_data() or the "findings" of a findings.json. A finding this doesn't know adds nothing."""
    out, missing, listed = [], 0, 0
    names = {entry["name"] for entry in data}
    alpha = next((entry["figures"].get("alpha") for entry in data if entry["name"] == "clicks_test"), None) or .05
    for entry in data:
        name, figures = entry["name"], entry["figures"]
        line = None
        if name == "headline":
            line = clicks(figures["clicks_per_day_prev"], figures["clicks_per_day_now"], figures["clicks_change_pct"])
        elif name == "clicks_test":
            out.append(clicks(figures["clicks_per_day_prev"], figures["clicks_per_day_now"]))
            line = "That's more than normal day-to-day variation." if figures["beyond_normal_variation"] else None
        elif name == "stopped":
            line = ("There are too few days to tell whether that's a real change." if figures["too_few_days"]
                    else "That's within normal day-to-day variation, so there's nothing to explain yet.")
        elif name == "by_segment" or name == "segments" and "no_single_segment" not in names:
            line = largest(figures["rows"])
        elif name == "no_single_segment":
            line = "No single page group stands out: the change is spread."
        elif name == "routes":
            line = routes(figures)
        elif name == "without_outlier_days":
            line = f"Without {odd_days(figures['days'])} the change is {figures['clicks_change_pct']}%."
        elif name == "outlier_days" and "clicks_per_day_now" in figures:
            line = f"Without {odd_days([row['day'] for row in figures['days']])} it's {size(figures['clicks_per_day_prev'])} to {size(figures['clicks_per_day_now'])} a day."
        elif name == "google_updates":
            count = len(figures["updates"])
            line = f"{count} Google update{'' if count == 1 else 's'} overlap{'s' if count == 1 else ''} these dates. {TIMING}"
        elif name == "no_test":
            line = "There isn't enough data in these dates to test the change."
        elif name == "step" and figures["p"] is not None and figures["p"] < alpha:
            line = f"The clearest step is on {long_day(figures['day'])}" + (f", within 3 days of: {'; '.join(figures['events'])}. {TIMING}" if figures["events"] else ".")
        elif name == "update_window":
            line = f"{figures['update'].split(' [')[0]}: {signed(figures['clicks_change_per_day'])} clicks a day against the days before it."
        elif name == "by_month":
            line = months(figures["months"])
        elif name in ("reach_previous", "reach_yoy"):
            line = reach(figures, "the period before" if name == "reach_previous" else "the same weekdays last year")
        elif name == "too_few_years":
            line = "There aren't three complete years of data, so it can't say whether this is seasonal."
        elif name == "page_to_work_on" and listed < 5:
            listed += 1
            extra = f"about {figures['extra_clicks_a_month']:,} more clicks a month" if figures["extra_clicks_a_month"] else "no estimate"
            line = f"{figures['page']}: {extra}. " + " ".join(f"{WORK[one['what']]}." for one in figures["found"])
        elif name == "nothing_to_work_on":
            line = "No page stands out in these dates."
        elif name == "not_measured":
            missing += 1
        if line:
            out.append(line)
    if any("cannot be separated" in entry["figures"]["update"] for entry in data if entry["name"] == "update_window"):
        out.append("Some of these updates overlap, so what each one did can't be told apart.")
    if missing:
        out.append(f"{missing} comparison{'' if missing == 1 else 's'} couldn't be made. The findings say why.")
    return out
