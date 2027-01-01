# Documentation website

The live site is at **[heliacon.github.io/web-data-toolkit](https://heliacon.github.io/web-data-toolkit/)**.

It stays as it was published with v1.5.0. Each push to `main` runs the tests and builds the site as a check, and doesn't publish it. To build it on your own computer:

```
python3 -m pip install -r site/requirements.txt
python3 site/build.py
```

| To change | Edit |
|---|---|
| A guide | Its file in `docs/`, `skills/`, `kb/` or `RUNBOOK.md` |
| The home page, the example page or a browser tool | `site/home.md`, `site/example.md` or `site/tools/` |
| A page's address, name, title or search description | `site/pages.json` |
| An SQL report's title or search description | `site/reports.json`. The notes on its page are the comments at the top of the SQL file |
| The text of a playbook page | `PLAYBOOK_TITLES` and `PLAYBOOK_TEXT` in `site/build.py` |
| The report finder | `site/finder.json` |

Text between `<!-- agents -->` and `<!-- /agents -->` is for agents that read the file and isn't on the website.
