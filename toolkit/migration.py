"""Did a move to new addresses work? It puts moved_pages, moved_weeks and moved_index in one place."""
from .findings import Findings, as_number
from .moves import ALL


def back_in(rows, group):
    """The first full week in which a group had its old clicks a day again and kept them in the week after, or None."""
    weeks = [row for row in rows if row["group"] == group and row["days"] == 7]
    good = [as_number(row["pct_of_before"]) is not None and as_number(row["pct_of_before"]) >= 100 for row in weeks]
    follows = lambda n: weeks[n + 1]["week"] == weeks[n]["week"] + 1           # a week without all of its days was left out above, and nobody knows how that one was
    return next((weeks[n]["week"] for n in range(len(weeks) - 1) if good[n] and good[n + 1] and follows(n)), None)


def migration(ctx, top=5):
    start, end = ctx["start"], ctx["end"]
    then = "the same weekdays last year" if ctx["compare"] == "yoy" else "the days before it"
    findings = Findings(f"What the move kept: {start}..{end} against {then} (search type {ctx['search_type']})")
    pages, weeks = (ctx["run"](report, start, end, ctx["compare"]) for report in ("moved_pages", "moved_weeks"))
    findings.sources += [pages["folder"], weeks["folder"]]
    whole, rest = (next(row for row in pages["rows"] if row["level"] == level) for level in ("all", "rest"))
    each = [row for row in pages["rows"] if row["level"] == "page"]
    kept = lambda row: "had no clicks before" if row["kept_pct"] is None else f"kept {row['kept_pct']}% of their clicks a day"
    findings.add(f"The {whole['old_pages']} moved addresses {kept(whole)} ({whole['clicks_per_day_before']} before and {whole['clicks_per_day_now']} now, kept at both addresses). " + (f"{whole['moved_to_new_pct']}% moved to the new address. " if whole["moved_to_new_pct"] is not None else "") + "Pages that didn't move "
                 + ("have no clicks to compare with." if rest["kept_pct"] is None else f"are at {rest['kept_pct']}% of theirs."), "moved_pages", "move_clicks",
                 old_pages=whole["old_pages"], kept_pct=whole["kept_pct"], moved_to_new_pct=whole["moved_to_new_pct"], before=whole["clicks_per_day_before"], now=whole["clicks_per_day_now"], rest_pct=rest["kept_pct"])
    if whole["searches_before"]:
        findings.add(f"{whole['searches_kept']} of the {whole['searches_before']} searches that brought clicks before are still shown with the new or the old address. {whole['old_address_pct'] or 0}% of the impressions still go to old addresses.",
                     "moved_pages", "move_searches", kept=whole["searches_kept"], before=whole["searches_before"], old_address_pct=whole["old_address_pct"])
    week, full = back_in(weeks["rows"], ALL), [row for row in weeks["rows"] if row["group"] == ALL and row["days"] == 7]
    findings.add(f"Clicks were back to the level before the move in week {week} and stayed there the week after." if week else
                 f"Clicks haven't been back to the level before the move for two full weeks in a row. The last full week is at {full[-1]['pct_of_before']}%." if full and full[-1]["pct_of_before"] is not None else
                 "There isn't a full week after the move to compare yet.", "moved_weeks", "move_recovery", week=week, last_pct=full[-1]["pct_of_before"] if full else None)
    groups = [row for row in pages["rows"] if row["level"] == "group"]
    if len(groups) > 1:
        said = []
        for row in groups:
            back = back_in(weeks["rows"], row["key"])
            said.append(f"{row['key']}: " + (f"{row['kept_pct']}% kept" if row["kept_pct"] is not None else "no clicks before") + (f", back in week {back}" if back else ""))
        findings.add("By page group: " + "; ".join(said) + ".", "moved_pages, moved_weeks", "move_groups", groups=[{"group": row["key"], "kept_pct": row["kept_pct"]} for row in groups])
    lost = [row for row in each if row["clicks_per_day_now"] < row["clicks_per_day_before"]]
    for row in lost[:top]:
        text = f"{row['key']} went from {row['clicks_per_day_before']} to {row['clicks_per_day_now']} clicks a day" + (f", with {row['old_pages']} old pages moved to it" if row["old_pages"] > 1 else f" (it was {row['old_page']})")
        findings.add(text + f". {row['searches_kept']} of its {row['searches_before']} searches are still shown with it.", "moved_pages", "move_page", page=row["key"], old_page=row["old_page"],
                     old_pages=row["old_pages"], before=row["clicks_per_day_before"], now=row["clicks_per_day_now"])
    if len(lost) > top:
        findings.add(f"{len(lost) - top} more new pages have fewer clicks a day than before. moved_pages has them all.", "moved_pages", "move_more_pages", pages=len(lost) - top)
    away = [row for row in each if row["searches_elsewhere"]]
    if away:
        away.sort(key=lambda row: (-row["searches_elsewhere"], row["key"]))
        findings.add("Some searches now show another page and not the one in your file: " + "; ".join(f"{row['searches_elsewhere']} of {row['key']}, mostly on {row['shown_instead']}" for row in away[:3])
                     + (f"; and {len(away) - 3} more pages" if len(away) > 3 else "") + ". Check that the old addresses go where you meant.", "moved_pages", "move_elsewhere", pages=len(away))
    many = [row for row in each if row["old_pages"] > 1]
    if many:
        many.sort(key=lambda row: (-row["old_pages"], row["key"]))
        findings.add(f"{len(many)} new page{' has' if len(many) == 1 else 's have'} more than one old page: " + "; ".join(f"{row['key']} has {row['old_pages']}" + (f" and kept {row['kept_pct']}%" if row["kept_pct"] is not None else "") for row in many[:3])
                     + ". They're compared with all of their old pages together.", "moved_pages", "move_many_to_one", pages=len(many))
    inspected(ctx, findings)
    for note in pages["notes"]:
        if note.startswith("CHECK"):
            findings.limit(note[len("CHECK: "):])
    findings.limit("the comparison is with the same weekdays last year, so anything else that changed in that year is in it. Pages that didn't move show how much of that there was" if ctx["compare"] == "yoy" else
                   "the comparison is with the days before the move, so a season or a Google update is in it. Pages that didn't move show how much of that there was")
    findings.limit("a redirect is only known for old addresses you've inspected, and the inspection gives the page Google chose and not each step of the redirect. A crawl of the old addresses shows that")
    return findings


def inspected(ctx, findings):
    """What the index check says about the old addresses, when there is one."""
    try:
        checked = ctx["run"]("moved_index", ctx["start"], ctx["end"])
    except (SystemExit, ValueError) as error:
        return findings.limit(f"which page Google chose for the old addresses wasn't checked ({error})")
    findings.sources.append(checked["folder"])
    wrong, still = ([row for row in checked["rows"] if row["what"] == what] for what in ("Google chose another page", "no redirect"))
    more = lambda rows: (f"; and {len(rows) - 3} more" if len(rows) > 3 else "") + "."
    if wrong:
        findings.add(f"{len(wrong)} old address{' redirects and Google chose' if len(wrong) == 1 else 'es redirect and Google chose'} another page than the one in your file: "
                     + "; ".join(f"{row['old_page']} has {row['google_chose']} and not {row['planned']}" for row in wrong[:3]) + more(wrong) + " Open them to see where the redirect goes, because Google can choose another page than the one it was sent to.", "moved_index", "move_wrong_destination",
                     pages=len(wrong), first=[{"old": row["old_page"], "google_chose": row["google_chose"], "planned": row["planned"]} for row in wrong[:3]])
    if still:
        findings.add(f"{len(still)} old address{' has' if len(still) == 1 else 'es have'} no redirect that Google saw: "
                     + "; ".join(f"{row['old_page']} ({row['state']}" + (f", and Google chose {row['google_chose']}" if row["google_chose"] else "") + ")" for row in still[:3]) + more(still),
                     "moved_index", "move_no_redirect", pages=len(still), first=[row["old_page"] for row in still[:3]])
    for note in checked["notes"]:
        if note.startswith("CHECK"):
            findings.limit(note[len("CHECK: "):])
