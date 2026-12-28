"""The colours of every chart: the dashboard, report.html and the website read them from here.

Black is now, grey is before and yellow is what was lost. Yellow is hard to see on white by itself, so every yellow mark
has an outline (--edge) and every change has a sign. The skill in skills/search-charts lists the contrast figures."""
import os

from .files import read_text

LIGHT = {"up": "#141413", "down": "#ffd21f", "edge": "#141413", "neutral": "#8f8d86", "muted": "#6f6d67", "grid": "#e4e3de", "axis": "#a9a79f",
         "now": "#141413", "prev": "#6f6d67", "before": "#d6d5d0", "gained": "rgba(20,20,19,.13)", "band": "rgba(120,118,112,.14)"}
DARK = {"up": "#f0efec", "down": "#ffd21f", "edge": "#ffd21f", "neutral": "#8f8d86", "muted": "#a3a19a", "grid": "#30302e", "axis": "#6b6963",
        "now": "#f0efec", "prev": "#a3a19a", "before": "#4a4945", "gained": "rgba(240,239,236,.20)", "band": "rgba(181,179,171,.16)"}


def css(colours):
    return ";".join(f"--{name}:{value}" for name, value in colours.items())


def fill(style):
    """A stylesheet with the chart colours put in where it asks for them. It has to ask for both the light and the dark ones."""
    for mark, colours in (("/*chart colours light*/", LIGHT), ("/*chart colours dark*/", DARK)):
        if mark not in style:
            raise ValueError(f"the stylesheet has no {mark}")
        style = style.replace(mark, css(colours) + ";")
    return style


def web(*names):
    """The text of files in toolkit/web, one after the other. A page carries its own style and scripts, so it works as a single file."""
    return "\n".join(read_text(os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", name)) for name in names)
