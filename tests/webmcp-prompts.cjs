// node tests/webmcp-prompts.cjs _site
// Check prompt coverage and replay the corresponding structured inputs, without an LLM.
const fs = require("node:fs"), vm = require("node:vm"), assert = require("node:assert/strict");
const read = file => fs.readFileSync((process.argv[2] || "_site") + "/" + file, "utf8");
const guide = read("webmcp/index.html"), index = JSON.parse(read("search.json"));
const prompts = [...guide.matchAll(/<pre[^>]*><code>Use ([a-z_]+)\b[^<]*<\/code><\/pre>/g)].map(m=>m[1]);
const base = "https://heliacon.github.io/web-data-toolkit/";
const tools = new Map();
const el = { setAttribute(){}, addEventListener(){}, querySelector(){return el;}, append(){} };
const document = { modelContext:{registerTool(tool){tools.set(tool.name,tool);}},
  currentScript:{src:base+"find.js"},body:el,createElement:()=>({...el}),querySelector:s=>s===".search"?el:null };
const ctx = vm.createContext({document,window:{HTMLDialogElement:true},URL,addEventListener(){},
  fetch:async url=>{assert.equal(url,base+"search.json");return {ok:true,json:async()=>index};}});
for (const file of ["find","measure","tool-data","webmcp-sql","webmcp"]) vm.runInContext(read(file+".js"),ctx);
assert.equal(prompts.length,15);
assert.deepEqual([...prompts].sort(), [...tools.keys()].sort());
assert(index.some(p=>p.u==="/web-data-toolkit/webmcp/"));
assert(read("sitemap.xml").includes(base+"webmcp/"));
for (const slug of ["prompts","google-search-console-ai-agents","tools/seo-calculators"])
  assert(read(slug+"/index.html").split("<main")[1].includes('href="/web-data-toolkit/webmcp/"'));
const run = async (n,args) => {
  const answer = await tools.get(prompts[n-1]).execute(args);
  assert(!answer.error,prompts[n-1]+" "+answer.error);
  return answer;
};
const series = (year,length,f) => Array.from({length},(_,i)=>({
  date:new Date(Date.UTC(year,0,i+1)).toISOString().slice(0,10),clicks:f(i)}));
(async()=>{
  const scenario=await run(1,{impressions:10000,clicks:150,lowCtrPct:2,highCtrPct:4});
  assert.equal(scenario.low.totalClicks,200);assert.equal(scenario.high.totalClicks,400);
  const queries=["Acme boots","red boots","blue boots"].map((query,i)=>({query,clicks:20-10*i,impressions:100}));
  const ctr=await run(2,{rows:queries.map(r=>({...r,position:5})),targetImpressions:1000,targetPosition:5});
  assert.equal(ctr.estimate.clicks,100);
  const unknown=await tools.get(prompts[1]).execute({impressions:1000});
  assert.match(unknown.error,/Use only these keys: rows, targetPosition, targetImpressions, excludeBrands/);
  const brand=await run(3,{rows:queries.slice(0,2),brands:["Acme"]});
  assert.equal(brand.brandClicksPct.toFixed(1),"66.7");assert.equal(brand.brandImpressionsPct,50);
  const regex=await run(4,{terms:["boots","C++"],examples:["Boots","bootstraps","C++"]});
  assert.equal(regex.matches.join(","),"true,false,true");
  const groups=await run(5,{searches:["red boots","blue boots","boots for rain","green hat"]});
  assert.equal(groups.groups[0].group,"boots");assert.equal(groups.groups[0].searches,3);
  const a="https://example.org/a", b="https://example.org/b";
  const competing=await run(6,{rows:[{query:"boots",page:a,impressions:60,clicks:6},{query:"boots",page:b,impressions:40,clicks:2}]});
  assert.match(competing.shareBasis,/impressions/);
  assert.equal(competing.queries[0].pages.map(p=>p.share).join(","),"0.6,0.4");
  const daily=series(2026,56,i=>i<28?10:20).map(r=>({...r,impressions:100}));
  const allQueries=await run(2,{rows:queries.map(q=>({...q,position:5})),targetPosition:5,targetImpressions:1000,excludeBrands:[]});
  assert.equal(allQueries.estimate.clicks,100);
  const periods=await run(7,{days:28,rows:daily});
  assert.equal(periods.clicksPerDay.changePct,100);
  assert.equal(periods.clicksPerDay.change,10);assert.equal(periods.impressionsPerDay.change,0);
  const update=await run(8,{start:"2026-03-27",end:"2026-03-28"});
  assert.equal(update.start,"2026-03-27");assert.equal(update.end,"2026-03-28");
  assert.match(update.summary,/Listed overlaps/);
  assert(update.updates.some(u=>u.start==="2026-03-27" && u.name==="core update"));
  const move=await run(9,{before:[{page:a,clicks:100,impressions:200}],after:[{page:b,clicks:80,impressions:200}],
    beforeDays:10,afterDays:10,moves:[{from:a,to:b}]});
  assert.equal(move.kept,0.8);
  const decay=await run(10,{rows:series(2024,168,i=>i<84?100:20).map(r=>({...r,page:a}))});
  assert.match(decay.note,/84-day ranges/);
  assert.equal(decay.rows[0].change,-0.8);assert.equal(decay.year,false);
  const season=await run(11,{rows:series(2024,731,i=>new Date(Date.UTC(2024,0,i+1)).getUTCMonth()===5?200:10)});
  assert(season.seasonal);assert.match(season.method,/No statistical significance test/);
  const combined=await run(12,{days:28,daily,queries,brands:["Acme"],scenario:{lowCtrPct:10,highCtrPct:25}});
  assert(combined.updates.calendarEntries>0);
  assert.equal(combined.updates.updates.length,0);
  assert.match(combined.updates.summary,/No confirmed overlaps from 2026-01-01 to 2026-02-25/);
  assert.equal(combined.traffic.clicksPerDay.change,10);assert.equal(combined.brand.brandClicksPct.toFixed(1),"66.7");
  assert.equal(combined.scenario.low.totalClicks,280);assert.equal(combined.scenario.high.totalClicks,700);
  // Simulated days must run the same code as explicit observations, including leap days.
  const sim={start:"2026-01-01",beforeClicks:10,afterClicks:20,impressions:100};
  for(const [n,input,length,reference] of [
    [7,{days:28,simulation:sim},56,periods],
    [10,{simulation:{start:"2024-01-01",page:a,beforeClicks:100,afterClicks:20}},168,decay],
    [11,{simulation:{firstYear:2024,peakMonth:6,baseClicks:10,peakClicks:200}},731,season],
    [12,{days:28,simulation:sim,queries,brands:["Acme"],scenario:{lowCtrPct:10,highCtrPct:25}},56,combined]
  ]) {
    const {dataSource,syntheticDailyData,generatedDays,...actual}=await run(n,input);
    assert.match(dataSource,/Simulated daily traffic/);
    assert(!Object.hasOwn(reference,"dataSource"));
    assert.equal(syntheticDailyData,true);
    assert.equal(generatedDays,length);
    assert.deepEqual(JSON.parse(JSON.stringify(actual)),JSON.parse(JSON.stringify(reference)));
    assert(!Object.hasOwn(reference,"syntheticDailyData"));
  }
  const csv=guide.match(/Query,Clicks,Impressions\n[^<]+/)[0].trim();
  const escaped=await tools.get(prompts[12]).execute({csv:csv.replaceAll("\n","\\n")});
  assert.match(escaped.error,/real line breaks/);
  const check=await run(13,{lines:csv.split("\n")});
  assert.deepEqual(check,await run(13,{csv}));
  for (const bad of [{},{csv,lines:csv.split("\n")},{lines:["only header"]},
      {lines:["a,b","line\nbreak"]},{lines:["a,b","x".repeat(2001)]},
      {lines:Array(501).fill("a,b")},{lines:Array(500).fill("x".repeat(2000))}])
    assert((await tools.get(prompts[12]).execute(bad)).error);
  assert.equal(check.skippedReasons[0].example,"row 3: 15 clicks and 10 impressions");
  assert.equal(check.parsedRows,1);assert.equal(check.skippedRows,1);
  const choices=await run(14,{question:"top queries by clicks"});
  assert.equal(choices.matches[0].report,"site_top_queries");
  const sql=await run(14,{report:choices.matches[0].report,engine:"sqlite",property:"sc-domain:example.org",start:"2026-01-01",end:"2026-01-28"});
  for (const field of ["property","start","end"]) assert(sql.sql.includes("@"+field) && sql.parameters[field]);
  const search=await run(15,{query:"regex tool"});
  assert(search.results[0].url.endsWith("/tools/seo-calculators/#regex-for-search-console"));
  console.log("15 rendered prompts cover every registered tool. 31 calls checked, including nine expected rejections and four simulation comparisons.");
})().catch(e=>{console.error(e);process.exitCode=1;});
