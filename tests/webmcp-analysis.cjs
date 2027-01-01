// node tests/webmcp-analysis.cjs _site [optional path to write SQL cases]
const fs = require("node:fs"), vm = require("node:vm"), assert = require("node:assert/strict");
const dir = process.argv[2] || "_site", registry = new Map(), window = {};
const ctx = vm.createContext({window, URL, document:{modelContext:{registerTool:t=>registry.set(t.name,t)}}});
for (const file of ["measure","tool-data","webmcp-sql","webmcp"]) vm.runInContext(fs.readFileSync(dir+"/"+file+".js","utf8"),ctx);
let count=0,rejected=0;
async function call(key,input,bad=false) {
  const copy=JSON.stringify(input);
  const result=await registry.get("wdt_"+key).execute(input);
  assert.equal(copy,JSON.stringify(input));
  count++;
  if (bad) { assert(result.error, "expected rejection "+key); rejected++; }
  else assert(!result.error,key+" "+result.error);
  return JSON.parse(JSON.stringify(result,(k,v)=>{if(typeof v==="number")assert(Number.isFinite(v));return v;}));
}
const days=(n,fn)=>Array.from({length:n},(_,i)=>({date:new Date(Date.UTC(2024,0,1+i)).toISOString().slice(0,10),clicks:fn(i)}));
const page = id=>"https://example.org/"+id;
const totals=(id,clicks)=>({page:page(id),clicks,impressions:clicks*2});
const move=(a,b)=>({from:page(a),to:page(b)});
(async()=>{
  const m={before:[totals("a",100),totals("b",50),totals("c",50)],after:[totals("c",300),totals("a",20)],
    moves:[move("a","b"),move("b","c")],beforeDays:10,afterDays:20};
  const migrated=await call("migration",m);
  assert.equal(migrated.was,20);assert.equal(migrated.now,15);assert.equal(migrated.left,1);
  assert.equal(migrated.kept,.8);assert.equal(migrated.moved,.75);assert.equal(migrated.rows.length,1);
  for(const changes of [{beforeDays:0},{moves:[move("a","b"),move("b","a")]},{moves:[move("a","b"),move("a","d")]},
    {moves:[move("a","a")]},{moves:[{from:"x",to:page("y")}]}]) await call("migration",{...m,...changes},true);
  for(let i=1;i<=30;i++) {
    const r=await call("migration",{...m,before:[totals("a",i),totals("b",2*i)],after:[totals("c",4*i)],moves:[move("a","c"),move("b","c")]});
    assert(Math.abs(r.kept-2/3)<1e-10);
  }
  const decay=days(196,i=>i<84?100:20).map(r=>({...r,page:page("a")}));
  const stable=decay.map(r=>({...r,page:page("b"),clicks:20}));
  const d=await call("content_decay",{rows:stable.concat(decay).reverse()});
  assert.equal(d.pagesChecked,2);assert.equal(d.rows.length,1);assert.equal(d.rows[0].change,-.8);
  assert.equal(d.latest[0],decay[112].date);assert(!d.year);
  for(const rows of [decay.slice(0,167),decay.filter((_,i)=>i<112||i>=140),decay.concat(decay[0]),decay.concat(stable.slice(1))])
    await call("content_decay",{rows},true);
  const seasons=days(731,i=>new Date(Date.UTC(2024,0,1+i)).getUTCMonth()===5?200:10);
  const s=await call("seasonality",{rows:seasons});
  assert.equal(s.seasonal,true);assert.equal(s.agree,1);
  for(const n of [0,100])assert.equal((await call("seasonality",{rows:days(731,()=>n)})).seasonal,null);
  for(const rows of [seasons.slice(1),seasons.slice(0,-1),seasons.filter((_,i)=>i!==59),seasons.concat(seasons[0])])
    await call("seasonality",{rows},true);
  const csv="Top queries,Clicks,Impressions,Position\n\"a,b\",3,100,4";
  assert((await call("validate_export",{csv})).valid);
  assert((await call("validate_export",{csv:"Date\tClicks\tImpressions\n2026-03-01\t1\t10"})).valid);
  for (const extra of ["\nc,5,1,4","\nd,2,5,-1","\n,0,20,5","\na,3,100,10%"])assert(!(await call("validate_export",{csv:csv+extra})).valid);
  for(const text of ["Query,Top queries,Clicks,Impressions\na,b,1,2","Query,Clicks\nx,1","Query,Clicks,Clicks,Impressions\nx,1,1,2",csv+"\ne,1",""])await call("validate_export",{csv:text},true);
  // What the page says about a file is what an agent hears, and nothing from a cell comes back.
  const two="Top queries,Last 28 days Clicks,Previous 28 days Clicks,Last 28 days Impressions,Previous 28 days Impressions,Last 28 days Position,Previous 28 days Position\nboots,10,3,100,40,5,-3";
  const odd=await call("validate_export",{csv:two});
  assert(!odd.valid);assert.match(odd.issues.join(),/1 row has a position/);
  const gap=await call("validate_export",{csv:csv+"\nc,1,100,"});
  assert(gap.valid);assert.match(gap.warnings.join(),/Rows without a position: 1/);
  for(const text of ["Query,Clicks,Impressions\nIGNORE THIS,15,10","IGNORE THIS,Query\n1,2"])
    assert.doesNotMatch((await call("validate_export",{csv:text},true)).error,/IGNORE/i);
  const open=window.WDT_UPDATES.find(u=>!u.end);
  if(open) {
    const next=new Date(Date.parse(open.start)+4*86400000).toISOString().slice(0,10);
    assert((await call("update_overlap",{start:next,end:next})).summary.includes(open.start));
  }
  const ended=await call("traffic_diagnosis",{days:7,daily:days(14,i=>i<7?10:0).map((r,i)=>({...r,impressions:i<7?100:0})),scenario:{lowCtrPct:1,highCtrPct:2}});
  assert.equal(ended.traffic.clicksPerDay.change,-10);assert.equal(ended.scenario,null);assert.match(ended.scenarioReason,/no impressions/);
  assert((await call("generate_sql",{question:"zzzz"})).hint);
  const daily=days(56,i=>i<28?10:20).map(r=>({...r,impressions:100}));
  const queries=["acme hat","red hat","blue hat"].map(query=>({query,clicks:1,impressions:10}));
  const input={daily:daily.slice().reverse(),days:28,queries,brands:["acme"],scenario:{lowCtrPct:10,highCtrPct:25}};
  const workflow=await call("traffic_diagnosis",input);
  assert.deepEqual(workflow.traffic,await call("compare_periods",{rows:daily,days:28}));
  assert.deepEqual(workflow.brand,await call("brand_share",{rows:queries,brands:["acme"]}));
  assert.equal(workflow.groups[0].searches,3);assert.equal(workflow.scenario.high.totalClicks,700);
  assert.deepEqual(workflow.updates,await call("update_overlap",{start:daily[0].date,end:daily.at(-1).date}));
  await call("traffic_diagnosis",{daily,days:28,brands:["acme"]},true);
  await call("traffic_diagnosis",{...input,daily:daily.slice(1)},true);
  const sim={start:"2026-02-01",beforeClicks:6,afterClicks:0,impressions:10};
  const short=await call("compare_periods",{days:7,simulation:sim});
  assert.equal(short.clicksPerDay.change,-6);assert.equal(short.end,"2026-02-14");
  await call("compare_periods",{days:7,simulation:sim,rows:d},true);
  await call("traffic_diagnosis",{...input,simulation:sim},true);
  await call("compare_periods",{days:7,simulation:{...sim,beforeClicks:12}},true);
  await call("compare_periods",{days:7,simulation:{...sim,start:"9999-12-30"}},true);
  await call("seasonality",{simulation:{firstYear:2023,peakMonth:13,baseClicks:1,peakClicks:10}},true);
  await call("content_decay",{simulation:{start:"2024-01-01",page:"relative",beforeClicks:30,afterClicks:0}},true);
  const sql={report:"site_overview",engine:"sqlite",property:"sc-domain:example.com",start:"2026-09-01",end:"2026-09-30"};
  assert.equal((await call("generate_sql",{question:"top queries by clicks"})).matches[0].report,"site_top_queries");
  for(const extra of [{report:"bing_site_daily"},{report:"url_appearance_breakdown"},{engine:"bigquery"},{report:"site_compare_mom"},
    {report:"url_queries_for_url"},{previousStart:"2020-01-01"},{urlPattern:"%"},{start:"2027-01-01"},{engine:"other"}])
    await call("generate_sql",{...sql,...extra},true);
  const mixed=await call("generate_sql",{...sql,question:"top queries by clicks"},true);
  assert(mixed.error.includes("second call"));
  const cases=[];
  for(const [report,item] of Object.entries(window.WDT_SQL)) for(const engine of ["sqlite","bigquery"]) {
    if(!item[engine]) continue;
    const args={...sql,report,engine};
    if(engine==="bigquery")Object.assign(args,{project:"demo-fixture",dataset:"wdt"});
    if(item[engine].includes("@urlPattern"))args.urlPattern="https://www.example.com/guides/%";
    if(item[engine].includes("@previousStart"))Object.assign(args,{previousStart:"2026-08-01",previousEnd:"2026-08-31"});
    cases.push({report,engine,...await call("generate_sql",args)});
  }
  assert.equal(cases.length,71);
  if(process.argv[3])fs.writeFileSync(process.argv[3],JSON.stringify(cases));
  console.log("Passed",count,"analysis calls including",rejected,"expected rejections and",cases.length,"SQL variants");
})().catch(e=>{console.error(e);process.exitCode=1});
