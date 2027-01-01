// Run from the repository root. No external dependencies or browser needed.
const assert = require("node:assert/strict"), vm = require("node:vm"), fs = require("node:fs");
const M = require("../site/measure.js");
const source = fs.readFileSync(__dirname + "/../site/webmcp.js", "utf8");
const calendar = [{ name: "one", start: "2026-01-01", end: "2026-01-10" },
  { name: "two", start: "2026-01-11", end: null }];
function load(mode) {
  const registry = new Map();
  const document = { modelContext: mode === "off" ? undefined : { registerTool(spec) {
    if (spec.name === mode) return Promise.reject(new Error("Blocked"));
    assert.equal(spec.annotations.readOnlyHint, true);
    assert.equal(spec.inputSchema.additionalProperties, false);
    assert(!registry.has(spec.name));
    registry.set(spec.name, spec);
  } } };
  vm.runInNewContext(source, { document, Measure: M, URL, window: { WDT_UPDATES:calendar } });
  return registry;
}
const registry = load();
let calls = 0, rejected = 0;
async function invoke(key, input, error=false) {
  const snapshot = JSON.stringify(input);
  const answer = await registry.get("wdt_" + key).execute(input);
  assert.equal(JSON.stringify(input), snapshot);
  calls++;
  if (error) { assert.ok(answer.error, key); rejected++; }
  else assert.ok(!answer.error, key + " " + answer.error);
  return JSON.parse(JSON.stringify(answer, (k,v) => {
    if (typeof v === "number") assert.ok(Number.isFinite(v));
    return v;
  }));
}
const invalid = (key, input) => invoke(key,input,true);
const dates = n => Array.from({length:n}, (_,i) => ({
  date: new Date(Date.UTC(2024,1,i+1)).toISOString().slice(0,10), clicks:i<n/2?10:20, impressions:100
}));
(async () => {
  assert.equal(registry.size,14);
  assert.equal(load("off").size,0);
  assert.equal(load("wdt_query_regex").size,13);
  for (const key of registry.keys()) {
    for (const value of [null, {}, { extra: true }]) await invalid(key.slice(4), value);
  }
  for (let i=0;i<=100;i++) {
    const r=await invoke("traffic_scenario",{impressions:10000,clicks:900,lowCtrPct:i,highCtrPct:100});
    assert.equal(r.low.totalClicks,100*i);
    assert.equal(r.low.changeClicks,100*i-900);
    assert.equal(r.high.totalClicks,10000);
  }
  const base={impressions:100,clicks:5,lowCtrPct:2,highCtrPct:4};
  for (const bad of [{impressions:0},{clicks:101},{clicks:-1},{clicks:1.1},{clicks:"2"},
    {lowCtrPct:5},{highCtrPct:101},{lowCtrPct:NaN},{impressions:Infinity}]) await invalid("traffic_scenario",{...base,...bad});
  const rows = ["Acme boots","red boots","blue boots"].map((query,i)=>({query,clicks:20-i*10,impressions:100}));
  const curve={rows:rows.map(r=>({...r,position:5})),targetPosition:5,targetImpressions:1000};
  assert.equal((await invoke("ctr_by_position",curve)).estimate.clicks,100);
  assert.equal((await invoke("ctr_by_position",{...curve,excludeBrands:["acme"]})).estimate.clicks,50);
  assert.equal((await invoke("ctr_by_position",{...curve,targetPosition:15})).estimate,null);
  const pair=[{...curve.rows[0],position:4},{...curve.rows[1],position:6}];
  assert.equal((await invoke("ctr_by_position",{...curve,rows:pair})).estimate.clicks,150);
  for(const bad of [{targetPosition:0},{targetPosition:21},{excludeBrands:["boots"]},{rows:[pair[0],pair[0]]},
      {rows:[{...pair[0],position:null}]},{rows:[{...pair[0],impressions:9,clicks:1}]}]) await invalid("ctr_by_position",{...curve,...bad});
  const brand=await invoke("brand_share",{rows,brands:["acme"]});
  assert.equal(brand.brandClicksPct,2000/30);
  assert.equal(brand.other.clicks,10);
  assert.equal((await invoke("brand_share",{rows,brands:[".*"]})).brand.clicks,0);
  assert.equal((await invoke("brand_share",{rows:[rows[2]],brands:["boots"]})).brandClicksPct,null);
  await invalid("brand_share",{rows,brands:[" "]});
  await invalid("brand_share",{rows:Array(501).fill(rows[0]),brands:["a"]});
  const pattern=await invoke("query_regex",{terms:["boots","C++","boots"],examples:["boots","bootstraps","C++"]});
  assert.deepEqual(pattern.matches,[true,false,true]);
  assert.equal(pattern.boundaries,"whole words");
  assert.deepEqual((await invoke("query_regex",{terms:["東京"],examples:["東京","東京都"]})).matches,[true,false]);
  assert.deepEqual((await invoke("query_regex",{terms:["cat"],wholeWords:false,examples:["cats"]})).matches,[true]);
  await invalid("query_regex",{terms:Array.from({length:20},(_,i)=>"a".repeat(220)+i)});
  const grouped=await invoke("group_queries",{rows});
  assert.equal(grouped.groups[0].group,"boots");
  assert.equal(grouped.groups[0].clicks,30);
  assert.equal((await invoke("group_queries",{searches:["red boots","blue boots"]})).groups[0].group,"(no shared word)");
  await invalid("group_queries",{rows,searches:["x"]});
  for(const days of [7,28,364]) {
    const data=dates(2*days);
    const result=await invoke("compare_periods",{days,rows:data.slice().reverse()});
    assert.equal(result.clicksPerDay.change,10);
    assert.equal(result.changeFromCtr+result.changeFromImpressions,10);
    assert.equal(result.clicksPerDay.p,M.significance(data.slice(days),data.slice(0,days)).p);
    assert.equal(result.impressionsPerDay.p,1);
    assert.equal(result.laterStart,data[days].date);
  }
  const d=dates(14);
  for(const bad of [{days:8},{days:28},{rows:d.slice(1)},{rows:[d[1],...d.slice(1)]},
    {rows:dates(15).filter((_,i)=>i!==5)},{rows:[{...d[0],date:"2024-02-31"},...d.slice(1)]}])
    await invalid("compare_periods",{days:7,rows:d,...bad});
  const pages=["a","b"].map((s,i)=>({query:"boots",page:"https://example.org/"+s,clicks:1,impressions:i?90:10}));
  assert.equal((await invoke("competing_pages",{rows:pages})).queries[0].pages[1].share,0.1);
  assert.equal((await invoke("competing_pages",{rows:[pages[0],{...pages[1],impressions:89}]})).queries.length,0);
  await invalid("competing_pages",{rows:[{...pages[0],page:" "}]});
  await invalid("competing_pages",{rows:[{...pages[0],page:"relative"}]});
  const when=(start,end)=>invoke("update_overlap",{start,end});
  assert.equal((await when("2026-01-10","2026-01-11")).updates.length,2);
  const future=await when("2030-01-01","2030-01-02");
  assert.equal(future.unknownEnd.length,1); assert.equal(future.updates.length,0);
  await invalid("update_overlap",{start:"2026-01-03",end:"2026-01-01"});
  console.log("Passed",calls,"calls including",rejected,"expected rejections");
})().catch(error=>{console.error(error);process.exitCode=1;});
