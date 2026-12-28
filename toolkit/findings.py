"""What a playbook found: each sentence with its source, a name and its figures. The parts that several playbooks share are here too."""
from .reports import periods
from .summary import summary


def against_dates(start, end, compare, cfg):
    """The comparison named with its dates, for findings titles: the answer contract needs both periods' dates."""
    _, (first, last) = periods(start, end, compare, cfg)
    name = "the same weekdays last year" if compare == "yoy" else "the previous period"
    return f"{name} {first}..{last}"


def pct_change(now, before):
    return round(100 * (now - before) / before, 1) if before else None


def as_number(value):
    return None if value in (None, "") else float(value)


class Findings:
    def __init__(self, title):
        self.title, self.items, self.limits, self.sources = title, [], [], []
        self.data = []

    def add(self, text, source, name, **figures):
        """One finding: the sentence, the report it came from, a name that never changes and the figures in the sentence.
        Anything that needs a number reads it from the figures and never from the sentence."""
        self.items.append((text, source))
        self.data.append({"name": name, "figures": figures})

    def figures(self, name):
        """The figures of the first finding with this name, or None."""
        return next((entry["figures"] for entry in self.data if entry["name"] == name), None)

    def as_data(self):
        return [{"text": text, "source": source, **entry} for (text, source), entry in zip(self.items, self.data)]

    def summary(self):
        return summary(self.as_data())

    def limit(self, text):
        if text not in self.limits:
            self.limits.append(text)

    def markdown(self):
        lines, short = [f"# {self.title}", ""], self.summary()
        if short:
            lines += ["## In short", ""] + [f"- {line}" for line in short] + ["", "## Findings", ""]
        lines += [f"{number}. {text}  \n   _source: {source}_" for number, (text, source) in enumerate(self.items, 1)]
        lines += ["", "## Limits", ""] + [f"- {limit}" for limit in self.limits]
        lines += ["", "## Runs", ""] + [f"- {folder}" for folder in self.sources]
        return "\n".join(lines) + "\n"


def moves(rows, key, *more):
    """The change in clicks per day of each row, for a finding's figures."""
    return [{key: row[key], "clicks_change_per_day": as_number(row["clicks_change_per_day"]), **{column: row.get(column) for column in more}} for row in rows]


def known_p(p):
    """A p-value for a finding's figures. JSON has no NaN, so one that can't be worked out is None."""
    return None if p is None or p != p else p


def reach_figures(reach, pages_prev, pages_now):
    return {"pages_prev": pages_prev, "pages_now": pages_now, "change_pct": pct_change(pages_now, pages_prev),
            "segments": [{column: row[column] for column in ("segment", "pages_change_pct", "queries_change_pct")} for row in reach["rows"]]}


def add_headline(findings, result, source):
    site = next((row for row in result["rows"] if row.get("source_table") == "searchdata_site_impression"), None)
    if not site:
        findings.add("no site-table data in this window", source, "no_data")
        return None
    findings.add(f"Clicks per day {site['clicks_per_day_prev']} -> {site['clicks_per_day_now']} "
                 f"({site['clicks_change_pct']}%); impressions per day {site['impressions_per_day_prev']} -> "
                 f"{site['impressions_per_day_now']}; CTR {site['ctr_prev']} -> {site['ctr_now']}; average position "
                 f"{site['position_prev']} -> {site['position_now']} (lower is higher on the page).", source, "headline",
                 **{column: site[column] for column in ("clicks_per_day_prev", "clicks_per_day_now", "clicks_change_pct", "impressions_per_day_prev",
                                                        "impressions_per_day_now", "ctr_prev", "ctr_now", "position_prev", "position_now")})
    for note in result["notes"]:
        if note.startswith("cross-check"):
            findings.add(note, source, "cross_check")
    return site


def add_ranked(findings, result, key, label, source):
    rows = sorted(result["rows"], key=lambda row: abs(as_number(row["clicks_change_per_day"]) or 0), reverse=True)
    parts = [f"{row[key]} {row['clicks_change_per_day']:+g}/day ({row['share_of_total_change_pct']}% of the change)" for row in rows]
    if parts:
        findings.add(f"By {label}, largest first: " + "; ".join(parts) + ".", source, f"by_{key}", rows=moves(rows, key, "share_of_total_change_pct"))
    return rows
