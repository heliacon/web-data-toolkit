# Knowledge base for agents

1. **Before the first analysis**, read the files below in this order.
2. **Before you write any conclusion**, go back to [mistakes.md](mistakes.md) and [answer-contract.md](answer-contract.md).

| Read | Why |
|---|---|
| [glossary.md](glossary.md) | the terms the reports and findings use, defined once |
| [skills/search-console-data/SKILL.md](../skills/search-console-data/SKILL.md) | what the numbers are (tables, position maths, anonymised queries, breaks) |
| [skills/gsc-analysis/SKILL.md](../skills/gsc-analysis/SKILL.md) | how to run a question: playbook first, then reports, then SQL |
| [docs/questions.md](../docs/questions.md) | the one map from a question to the playbook, report or SQL file that answers it |
| [worked-example-traffic-change.md](worked-example-traffic-change.md) | a full run on synthetic data: the findings, a good answer, a bad answer and why |
| [skills/seo-diagnosis/SKILL.md](../skills/seo-diagnosis/SKILL.md) | how to interpret a change: the triage checklist (the toolkit's order, built from Google's guide), the shape of the line and the evidence each explanation needs |
| [skills/search-stats/SKILL.md](../skills/search-stats/SKILL.md) | before calling a change real: which test, weekday matching, how to read p |
| [mistakes.md](mistakes.md) | the analysis mistakes seen in real sessions and what to do instead |
| [answer-contract.md](answer-contract.md) | what every answer about this data must contain, with a checklist to copy |
| [skills/search-charts/SKILL.md](../skills/search-charts/SKILL.md) | when the answer needs a chart or a dashboard (worked example: `toolkit/dashboard.py`, drawn by `toolkit/charts.py`) |

Everything here is brand-neutral. Site-specific values (property, brand pattern, segments, events) live only in the
user's `toolkit/config.json`, which is never committed.
