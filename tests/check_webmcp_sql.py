"""From the repository root, python tests/check_webmcp_sql.py _site. No credentials or network."""
import contextlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile

sys.path[:0] = [str(Path.cwd()/folder) for folder in (".", "site", "GSC-setup")]
import showcase
from toolkit import fetch

with tempfile.TemporaryDirectory() as folder:
    cases = Path(folder)/"sql.json"
    subprocess.run(["node", "tests/webmcp-analysis.cjs", sys.argv[1], str(cases)], check=True)
    cfg = showcase.history(Path(folder)/"shop")
    cfg.update(project="demo-fixture", dataset="wdt")
    paths = {Path(p).stem:Path(p) for p in json.loads(Path("site/reports.json").read_text())}
    sql_count = bq_count = 0
    with contextlib.closing(sqlite3.connect(cfg["sqlite_db"])) as db:
        db.execute("PRAGMA query_only=ON")
        for case in json.loads(cases.read_text()):
            sql, params, engine = case["sql"], case["parameters"], case["engine"]
            assert set(params) == set(re.findall(r"@(\w+)",sql))
            ref = fetch.translate(paths[case["report"]].read_text(),cfg,engine,
                                  ["https://example.com/blog/%=https://www.example.com/guides/%"]).strip()
            dates = sorted(set(re.findall(r"'\d{4}-\d{2}-\d{2}'",ref)))
            for date, key in zip(dates,["previousStart","previousEnd","start","end"][-len(dates):]):
                ref = ref.replace(date, "'"+params[key]+"'")
            assert params["property"] == cfg["site_url"]
            literal = re.sub(r"@(\w+)",lambda m:"'"+params[m[1]]+"'",sql)
            assert literal == ref, case["report"]
            if engine == "bigquery":
                assert "`demo-fixture.wdt." in sql
                bq_count += 1
                continue
            got = db.execute(sql,params).fetchall()
            assert got == db.execute(ref).fetchall() and got,case["report"]
            if case["report"]=="site_overview":
                for site in (cfg["site_url"],"sc-domain:absent.test"):
                    bound=dict(params,property=site,end=params["start"])
                    expected=db.execute("SELECT SUM(clicks) FROM searchdata_site_impression WHERE site_url=? AND data_date=? AND search_type='WEB'",(site,bound["start"])).fetchone()[0]
                    assert db.execute(sql,bound).fetchone()[0]==expected
            sql_count+=1
    assert (sql_count,bq_count)==(35,36)
    print(sql_count,"SQLite queries executed and matched.",bq_count,"BigQuery variants matched offline.")
