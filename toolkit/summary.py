"""The few sentences above a playbook's findings. They're made from the findings' figures, so nothing in them is new:
what changed, whether it's real, where, through what and what else is in the dates."""
import datetime as dt

TIMING = "That's timing and doesn't show a cause."
NO_UPDATE = "No Google update in the config overlaps these dates."
WORK = {"low_ctr": "It gets fewer clicks than its position should bring", "near_page_one": "It's just off page one", "fading": "It has been losing clicks for months", "down": "It's down from its best, which may only be the season",
        "competing": "It takes turns with another of your pages"}
LARGEST = {"different": "new and lost searches", "shown": "the same searches being shown more or less often", "mix": "the same searches being shown on other devices or in other countries", "moved": "searches that changed places", "same_place": "the click rate at the same place",
           "not_named": "searches that Google doesn't name"}


def size(value):
    """1236.14 as 1,236 and 25.7 as 25.7: whole numbers once a decimal says nothing."""
    return "0" if not value else f"{value:,.0f}" if abs(value) >= 1000 else f"{value:,.1f}"


def sizes(before, now):
    """Two figures with the same number of decimals, and as many as it takes to see that they differ."""
    start = 0 if max(abs(before), abs(now)) >= 1000 else 1
    for decimals in range(start, 5):
        texts = [f"{value:,.{decimals}f}" for value in (before, now)]
        if texts[0] != texts[1]:
            return ["0" if not value else text for value, text in zip((before, now), texts)]
    return [size(now)] * 2


def cause_in_words(figures):
    """The explanation in the middle of a sentence. Discover has pages and no places."""
    words = LARGEST[figures["explanation"]].replace("searches", figures["about"])
    return "the click rate" if figures["explanation"] == "same_place" and figures["about"] == "pages" else words


def signed(value):
    text = f"{value:+,.0f}" if abs(value) >= 1000 else f"{value:+,.1f}" if abs(value) >= .05 else f"{value:+,.2f}"
    return "0.0" if text in ("+0.00", "-0.00") else text


def long_day(iso):
    day = dt.date.fromisoformat(str(iso)[:10])
    return f"{day.day} {day:%B %Y}"


def clicks(before, now, pct=None):
    first, last = sizes(before, now)
    if first == last:
        return f"Clicks stayed at {size(now)} a day."
    return f"Clicks {'fell' if now < before else 'rose'} from {first} to {last} a day" + (f" ({pct:+}%)." if pct else ".")


def verdict(figures):
    """What the test of the change says, for the sentence after it."""
    if figures["beyond_normal_variation"]:
        return "That's more than normal day-to-day variation."
    if figures.get("smallest_p", 0) >= figures.get("alpha", .05):
        return "There are too few days to tell whether that's a real change."
    return "That can't be told apart from normal day-to-day variation."


def largest(rows, tested=None):
    """The group that moved most and the runner-up when it moved the other way. The rows come largest first. With tested,
    only groups whose own change is beyond normal variation at that level count."""
    moved = [row for row in rows if signed(row["clicks_change_per_day"] or 0) != "0.0"]
    real = moved if tested is None else [row for row in moved if row.get("adjusted_p") is not None and row["adjusted_p"] < tested]
    if not real:
        return None
    first, other = real[0], real[1] if len(real) > 1 else None
    what = "The biggest change" if first is moved[0] else "The biggest change that's more than normal variation"
    text = f"{what} is in {first['segment']} ({signed(first['clicks_change_per_day'])} a day)"
    opposite = other and (other["clicks_change_per_day"] > 0) != (first["clicks_change_per_day"] > 0)
    return text + (f", while {other['segment']} went the other way ({signed(other['clicks_change_per_day'])} a day)." if opposite else ".")


def updates(found, most=5):
    """The change in each update window with the days it was measured against, in date order."""
    ranked = sorted(found, key=lambda figures: -abs(figures["clicks_change_per_day"]))[:most]
    out = [f"{figures['update'].split(' [')[0]}: {signed(figures['clicks_change_per_day'])} clicks a day against {' to '.join(figures['comparison'])}."
           for figures in found if figures in ranked]
    if len(found) > most:
        out.append(f"{len(found) - most} more updates with a smaller change are in the findings.")
    labels = [figures["update"] for figures in ranked]
    if any("cannot be separated" in label for label in labels):
        out.append("It overlaps another update, so what each one did can't be told apart." if len(ranked) == 1 else "Some of these overlap another update, so what each one did can't be told apart.")
    if any("the days before overlap" in label for label in labels):
        out.append(("The" if len(ranked) == 1 else "For some of them the") + " days before were in another update too, so the comparison isn't a clean one.")
    if any((dt.date.fromisoformat(last) - dt.date.fromisoformat(first)).days < 6 for first, last in (figures["comparison"] for figures in ranked)):
        out.append("Less than a week was measured for " + ("it" if len(ranked) == 1 else "some of them") + ", so the weekdays don't match.")
    return out


def routes(figures):
    parts = sorted((("click rate", figures["from_click_rate"]), ("impressions", figures["from_impressions"])), key=lambda part: -abs(part[1]))
    (first, most), (second, rest) = parts
    return f"{first.capitalize()} {'accounts' if first == 'click rate' else 'account'} for {signed(most)} clicks a day and {second} for {signed(rest)}."


def first_of(figures, name=None):
    """The first addresses that a finding is about, to end its sentence."""
    first = [one[name] if name else one for one in figures.get("first", [])]
    return (": " + ", ".join(first) + (" and others" if figures["pages"] > len(first) else "") if first else "") + "."


def odd_days(days):
    return f"the odd day ({long_day(days[0])})" if len(days) == 1 else f"the {len(days)} odd days"


def reach(figures, against):
    change = f" ({figures['change_pct']:+}%)" if figures["change_pct"] else ""
    return f"Pages with impressions against {against}: {figures['pages_prev']:,} before and {figures['pages_now']:,} now{change}."


def months(rows):
    known = [row["clicks_change_pct"] for row in rows if row["clicks_change_pct"] is not None]
    down = sum(change < 0 for change in known)
    return f"Clicks were down on last year in {down} of {len(known)} months." if len(known) > 1 else None          # one month is the headline again


def without(days, figures):
    return f"Without {odd_days(days)} it's {' to '.join(sizes(figures['clicks_per_day_prev'], figures['clicks_per_day_now']))} a day"


def summary(data):
    """data is Findings.as_data() or the "findings" of a findings.json. A finding this doesn't know adds nothing."""
    out, missing, windows, listed, change, told = [], [], [], 0, None, set()
    names = {entry["name"] for entry in data}
    alpha = next((entry["figures"].get("alpha") for entry in data if entry["name"] == "clicks_test"), None) or .05
    for entry in data:
        name, figures = entry["name"], entry["figures"]
        line = None
        if name == "headline":
            line = clicks(figures["clicks_per_day_prev"], figures["clicks_per_day_now"], figures["clicks_change_pct"])
            change = figures["clicks_per_day_now"] - figures["clicks_per_day_prev"]
        elif name == "cross_check" and figures.get("ok") is False:
            line = ("The site and page tables can't be compared, so check the data before you rely on the page groups." if figures["gap_pct"] is None else
                    f"The page table has {size(figures['page_clicks_per_day'])} clicks a day where the site table has {size(figures['site_clicks_per_day'])}, "
                    "so check the data before you rely on the page groups.")
        elif name == "no_test":
            line = "There isn't enough data in these dates to test the change."
        elif name == "clicks_test":
            out.append(clicks(figures["clicks_per_day_prev"], figures["clicks_per_day_now"]))
            change = figures["clicks_per_day_now"] - figures["clicks_per_day_prev"]
            line = verdict(figures)
        elif name == "stopped" and not figures["too_few_days"]:
            line = ("So there's a change that only shows without the odd days. Find out what caused them first." if figures.get("hidden_by_outlier_days")
                    else "So there's no clear change to explain yet.")
        elif name == "by_segment":
            line = largest(figures["rows"])
        elif name == "segments" and "no_single_segment" not in names:
            line = largest(figures["rows"], alpha)
        elif name == "no_single_segment":
            line = "No single page group stands out, so the test can't say where the change is."
        elif name == "routes":
            if change and change * figures["clicks_change_per_day"] < 0:
                out.append("The page table says clicks went the other way, so the page groups don't explain this change.")
            line = routes(figures)
        elif name == "without_outlier_days":
            line = (without(figures["days"], figures) + "." if figures["clicks_change_pct"] is None and "clicks_per_day_prev" in figures
                    else f"Without {odd_days(figures['days'])} the change is {figures['clicks_change_pct']}%.")
        elif name == "outlier_days" and "beyond_normal_variation" in figures:
            line = without([row["day"] for row in figures["days"]], figures) + ", which " + ("is more than" if figures["beyond_normal_variation"] else "can't be told apart from") + " normal variation."
        elif name == "google_updates":
            count = len(figures["updates"])
            line = f"{count} Google update{'' if count == 1 else 's'} overlap{'s' if count == 1 else ''} these dates. {TIMING}"
        elif name == "step" and figures["p"] is not None and figures["p"] < alpha:
            line = f"The clearest step is on {long_day(figures['day'])}" + (f", within 3 days of: {'; '.join(figures['events'])}. {TIMING}" if figures["events"] else ".")
        elif name == "update_window":
            windows.append(figures)
        elif name == "by_month":
            line = months(figures["months"])
        elif name in ("reach_previous", "reach_yoy"):
            line = reach(figures, "the period before" if name == "reach_previous" else "the same weekdays last year")
        elif name == "too_few_years":
            line = "There aren't three complete years of data, so it can't say whether this is seasonal."
        elif name == "page_to_work_on" and listed < 5:
            listed += 1
            extra = f"could be about {figures['extra_clicks_a_month']:,} more clicks a month" if figures["extra_clicks_a_month"] else "no estimate"
            line = f"{figures['page']}: {extra}. " + " ".join(f"{WORK[one['what']]}." for one in figures["found"])
        elif name == "other_index_problems":
            count = figures["pages"]
            line = f"{count:,} page{' that isn' if count == 1 else 's that aren'}'t in the list {'has' if count == 1 else 'have'} an index problem."
        elif name == "audit_group":
            line = f"{figures['group'].capitalize()}: {figures['pages']:,} page{'' if figures['pages'] == 1 else 's'}" + (f" with {figures['clicks']:,} clicks." if figures["clicks"] is not None else ".")
        elif name == "month_dates":
            line = entry["text"]
        elif name == "month_total":
            line = clicks(figures["before"], figures["now"], figures["pct"])[:-1] + (" against last year." if figures["against"] == "yoy" else " against the days before.") + (f" {figures['tested']}" if figures.get("tested") else "")
        elif name == "month_coverage":
            line = f"Search Console itself shows {figures['clicks']:,} clicks a day. The figures here are for the searches Google names, which is {figures['pct']}% of them."
        elif name == "month_non_brand" and figures["against"] == "previous":
            line = "Without your brand: " + clicks(figures["before"], figures["now"], figures["pct"])[0].lower() + clicks(figures["before"], figures["now"], figures["pct"])[1:]
        elif name == "month_events":
            more = len(figures["events"]) - 3
            line = f"In these dates: {'; '.join(figures['events'][:3])}{f' and {more} more' if more > 0 else ''}. {TIMING}"
        elif name == "move_clicks":
            line = (f"The moved pages kept {figures['kept_pct']}% of their clicks a day." if figures["kept_pct"] is not None else "The moved pages had no clicks before.") + (f" The rest of the site is at {figures['rest_pct']}%." if figures["rest_pct"] is not None else "")
        elif name == "move_recovery":
            line = f"Clicks were back in week {figures['week']}." if figures["week"] else "Clicks aren't back to the level before the move yet." if figures["last_pct"] is not None else None
        elif name == "move_wrong_destination":
            line = f"{figures['pages']} old address{' redirects and Google chose' if figures['pages'] == 1 else 'es redirect and Google chose'} another page than the one in your file" + first_of(figures, "old")
        elif name == "move_no_redirect":
            line = f"{figures['pages']} old address{' has' if figures['pages'] == 1 else 'es have'} no redirect that Google saw" + first_of(figures)
        elif name in ("opportunities_withheld", "month_movers_withheld"):
            line = entry["text"]
        elif name == "nothing_to_work_on":
            line = "No page stands out in these dates."
        elif name == "pattern" and "pattern" not in told:
            told.add("pattern")
            line = " ".join(entry["text"] for entry in data if entry["name"] == "pattern")
        elif name == "explanation" and "explanation" not in told:
            told.add("explanation")                              # they come with the one behind most of the change in clicks first
            part = next((one for one in figures["evidence"] if one["number"] == "clicks" and one["side"] == "for"), None)
            line = part and f"The largest part of the change in clicks is {cause_in_words(figures)} ({signed(part['part'])} a day, when the whole change is {signed(part['change'])})."
        elif name == "device_pattern":
            line = f"Clicks fell on {figures['fell']}" + (f" and rose on {figures['other']}." if figures["rose"] else f", while there was no clear change on {figures['other']}.")
        elif name == "data_break":
            line = f"There's a known break in the data ({figures['date']}), so " + ("what it affects isn't used here." if figures["affects"] else "rule that out first.")
        elif name == "clicks_not_comparable":
            line = "Clicks can't be compared across it, so use dates on one side of it."
        elif name == "weekday_mix":
            line = "The two periods don't have the same weekdays with data, so their averages can't be compared. " + {"up": "On the same weekdays clicks rose.", "down": "On the same weekdays clicks fell."}.get(figures["clicks"], "On the same weekdays there's no clear change in clicks.")
        elif name == "no_conflict" and not figures["too_few_days"]:
            line = "So there's no clear change in clicks for the other numbers to disagree with." if figures["clicks"] == "level" else "The other numbers can't be compared across it." if figures["not_comparable"] else "It can't tell whether the average position held." if figures["position_unclear"] else "The numbers don't disagree in any of the ways this looks for."
        elif name == "not_measured":
            if "no Google update" in figures["why"]:
                line = None if NO_UPDATE in out else NO_UPDATE
            elif figures["what"] not in missing:                 # two reports can fail for the same update
                missing.append(figures["what"])
        if line:
            out.append(line)
    out += updates(windows)
    if missing:
        out.append(f"{len(missing)} comparison{'' if len(missing) == 1 else 's'} couldn't be made. The findings say why.")
    return out
