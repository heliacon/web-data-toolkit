"""The colours of every chart: the dashboard, report.html and the website read them from here.

Black is now, grey is before and yellow is what was lost. Yellow is hard to see on white by itself, so every yellow mark
has an outline (--edge) and every change has a sign. The skill in skills/search-charts lists the contrast figures."""

LIGHT = {"up": "#141413", "down": "#ffd21f", "edge": "#141413", "neutral": "#8f8d86", "muted": "#6f6d67", "grid": "#e4e3de", "axis": "#a9a79f",
         "now": "#141413", "prev": "#6f6d67", "before": "#d6d5d0", "gained": "rgba(20,20,19,.13)", "band": "rgba(120,118,112,.14)"}
DARK = {"up": "#f0efec", "down": "#ffd21f", "edge": "#ffd21f", "neutral": "#8f8d86", "muted": "#a3a19a", "grid": "#30302e", "axis": "#6b6963",
        "now": "#f0efec", "prev": "#a3a19a", "before": "#4a4945", "gained": "rgba(240,239,236,.20)", "band": "rgba(181,179,171,.16)"}


def css(colours):
    return ";".join(f"--{name}:{value}" for name, value in colours.items())
