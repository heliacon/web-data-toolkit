// Read-only WebMCP adapters. Use only the arguments, the public update list and Measure.
// Never inspect the page's forms, pasted data, file pickers or current calculation.
(() => {
  let api;
  try { api = document.modelContext; } catch { return; }
  if (!api?.registerTool) return;
  const M = Measure, here = document.currentScript?.src;
  const object = (properties, required = Object.keys(properties)) =>
    ({ type: "object", properties, required, additionalProperties: false });
  const list = (items, maxItems = 500, minItems = 1) => ({ type: "array", items, minItems, maxItems });
  const text = { type: "string", minLength: 1, maxLength: 256 };
  const csvText = { type:"string", minLength:1, maxLength:1000000, description:"Delimited text including the header row" };
  const date = { ...text, format: "date", maxLength: 10, description: "Calendar date YYYY-MM-DD" };
  const count = { type: "integer", minimum: 0, maximum: 1e12 };
  const percent = { type: "number", minimum: 0, maximum: 100 };
  const metrics = { clicks: count, impressions: count };
  const position = { type: "number", minimum: 1, maximum: 100000 };
  const queryRows = list(object({ query: text, ...metrics }));
  const brands = { ...list(text, 20), description: "Literal brand spellings, matched anywhere without case sensitivity" };
  const fail = (message) => { throw new Error(message); };

  // Check the same bounds even when a client skips JSON Schema validation.
  function validate(s, value, path) {
    if (s.type === "object") {
      if (!value || typeof value !== "object" || Array.isArray(value)) fail(path + " must be an object.");
      if (Object.keys(value).some(k => !Object.hasOwn(s.properties, k))) fail(path + " contains an unknown field. Use only these keys: " + Object.keys(s.properties).join(", ") + ".");
      for (const key of s.required) if (!Object.hasOwn(value, key)) fail(path + "." + key + " is required.");
      for (const key of Object.keys(value)) validate(s.properties[key], value[key], path + "." + key);
      if (Object.hasOwn(value, "clicks") && value.clicks > value.impressions) fail(path + ": clicks exceed impressions.");
    } else if (s.type === "array") {
      if (!Array.isArray(value) || value.length < s.minItems || value.length > s.maxItems)
        fail(path + " needs " + s.minItems + " to " + s.maxItems + " entries.");
      value.forEach((item, i) => validate(s.items, item, path + "[" + i + "]"));
    } else if (s.type === "string") {
      if (s.enum && !s.enum.includes(value)) fail(path + " must be one of " + s.enum.join(", "));
      if (s === csvText) {
        if (typeof value !== "string" || !value.trim() || value.length > s.maxLength) fail("Supply CSV text up to one million characters.");
        return;
      }
      if (typeof value !== "string" || !value.trim() || value.length > s.maxLength || /[\u0000-\u001f]/.test(value))
        fail(path + " needs nonblank single-line text up to " + s.maxLength + " characters.");
      if (s.format === "date" && (!/^\d{4}-\d{2}-\d{2}$/.test(value) || !Number.isFinite(Date.parse(value)) ||
          M.iso(Date.parse(value)) !== value)) fail(path + " needs a valid YYYY-MM-DD date.");
    } else if (s.type === "boolean") {
      if (typeof value !== "boolean") fail(path + " must be true or false.");
    } else if (!Number.isFinite(value) || value < s.minimum || value > s.maximum ||
               (s.type === "integer" && !Number.isInteger(value)) || (s.multipleOf && value % s.multipleOf)) {
      fail(path + " must be " + s.type + " from " + s.minimum + " to " + s.maximum +
        (s.multipleOf ? " in multiples of " + s.multipleOf : "") + ".");
    }
  }
  const actions = new Map();
  function run(name, input) {
    const { inputSchema, calculate } = actions.get(name);
    validate(inputSchema, input, "input");
    return calculate(input);
  }
  async function register(name, description, inputSchema, calculate) {
    actions.set(name, { inputSchema, calculate });
    try {
      await api.registerTool({
        name: "wdt_" + name, description, inputSchema, annotations: { readOnlyHint: true },
        async execute(input) {
          try {
            return await run(name, input);
          } catch (e) {
            return { error: e.message };
          }
        }
      });
    } catch {
      // Registration can be blocked by browser policy. Other tools still work.
    }
  }

  const brandTest = (names) => {
    if (!names?.length) return null;
    const literals = names.map(name => name.trim().toLowerCase());
    return { test: query => literals.some(name => query.toLowerCase().includes(name)) };
  };
  const unique = (rows, key) => {
    if (new Set(rows.map(r => r[key].trim())).size !== rows.length) fail("Supply one row per " + key + ".");
  };

  register("traffic_scenario", "Estimate total clicks and changes at two CTR percentages with impressions held fixed.",
    object({ impressions: { ...count, minimum: 1 }, clicks: count, lowCtrPct: percent, highCtrPct: percent }),
    ({ impressions, clicks, lowCtrPct, highCtrPct }) => {
      const result = M.scenario({ impressions, clicks, low: lowCtrPct / 100, high: highCtrPct / 100 });
      const estimate = delta => { const { total, change } = M.estimate(clicks, delta); return { totalClicks: total, changeClicks: change }; };
      return { impressions, clicks, currentCtrPct: result.now * 100, low: estimate(result.low), high: estimate(result.high) };
    });

  register("ctr_by_position", "Fit a CTR curve to supplied query totals and estimate clicks near an observed position. CTR values are fractions.",
    object({ rows: list(object({ query: text, ...metrics, position })), targetPosition: { ...position, maximum: 20 },
      targetImpressions: { ...count, minimum: 1 }, excludeBrands: { ...brands, minItems:0, description:"Only exclude brand names explicitly requested by the user. An empty list includes every query." } }, ["rows", "targetPosition", "targetImpressions"]),
    ({ rows, targetPosition, targetImpressions, excludeBrands }) => {
      unique(rows, "query");
      const curve = M.curve(rows, brandTest(excludeBrands));
      if (!curve.some(row => Math.abs(row.position - targetPosition) <= 1))
        return { curve, estimate: null, reason: "No eligible searches near the requested position." };
      const cells = new Map(curve.map(r => [r.position, [r.clicks, r.impressions, (r.position - 1) * r.impressions]]));
      const rate = M.expectedRate(cells, new Map(curve.map(r => [r.position, r.curve])), targetPosition);
      return { curve, estimate: { targetPosition, targetImpressions, ctr: rate,
        clicks: Math.round(rate * targetImpressions), evidence: M.behind(curve, targetPosition) } };
    });

  register("brand_share", "Split supplied query totals into brand and non-brand. Shares cover supplied rows only.",
    object({ rows: queryRows, brands }), ({ rows, brands }) => {
      unique(rows, "query");
      const { brand, other } = M.brandShare(rows, brandTest(brands));
      const share = key => brand[key] + other[key] ? 100 * brand[key] / (brand[key] + other[key]) : null;
      return { brand, other, brandClicksPct: share("clicks"), brandImpressionsPct: share("impressions") };
    });

  register("query_regex", "Build a Search Console filter from literal terms and test it against optional example searches.",
    object({ terms: list(text, 100), wholeWords: { type: "boolean", default: true }, examples: list(text, 100, 0) }, ["terms"]),
    ({ terms, wholeWords = true, examples = [] }) => {
      const pattern = M.writeRegex(terms, wholeWords), re = M.toRegex(pattern);
      return { pattern, matches: examples.map(example => re.test(example.trim())),
        boundaries: wholeWords ? "whole words" : "substring",
        note: wholeWords ? "A word ends where a letter, a number or an underscore of any language ends. Adding a term never removes a match."
          : "The terms match inside longer words too." };
    });

  register("group_queries", "Group searches by words shared by at least three rows. Provide either text searches or query totals.",
    object({ searches: list(text), rows: queryRows }, []), ({ searches, rows }) => {
      if (!!rows === !!searches) fail("Provide either rows or searches.");
      if (rows) unique(rows, "query");
      const groups = M.group(rows || searches.map(query => ({ query: query.trim() })));
      return { groups: rows ? groups : groups.map(({ group, searches, examples }) => ({ group, searches, examples })) };
    });

  // Short synthetic examples for agents with limited tool-call budgets.
  // A simulation never supplies missing observations for a real export.
  const dailyExample = object({ start: date, beforeClicks: count, afterClicks: count, impressions: count });
  const decayExample = object({ start: date, page: text, beforeClicks: count, afterClicks: count });
  const seasonalExample = object({
    firstYear: { type: "integer", minimum: 1900, maximum: 9998 },
    peakMonth: { type: "integer", minimum: 1, maximum: 12 },
    baseClicks: count, peakClicks: count
  });
  function syntheticRows(example, days) {
    if (Object.hasOwn(example, "firstYear")) {
      const {firstYear, peakMonth, baseClicks, peakClicks} = example;
      const start = Date.UTC(firstYear, 0, 1), end = Date.UTC(firstYear + 2, 0, 1);
      return Array.from({length: (end-start)/86400000}, (_, i) => {
        const day = new Date(start + i*86400000);
        return { date: M.iso(day), clicks: day.getUTCMonth()+1 === peakMonth ? peakClicks : baseClicks };
      });
    }
    const start = Date.parse(example.start);
    const length = days ?? 84; // decay compares two 12-week windows
    if (start + (2*length-1)*86400000 >= Date.UTC(10000, 0, 1)) fail("Choose an earlier start date.");
    return Array.from({length: 2*length}, (_,i) => ({
      date: M.iso(start + i*86400000),
      clicks: i < length ? example.beforeClicks : example.afterClicks,
      ...(example.page ? {page: example.page} : {impressions: example.impressions})
    }));
  }
  function registerSeries(example, field, name, description, schema, calculate) {
    const options = object({...schema.properties, simulation:example}, schema.required.filter(key=>key!==field));
    register(name, description + " Supply either " + field + " or synthetic daily values in simulation, never both.", options, input => {
      const {simulation, ...args} = input;
      if (!!simulation === !!args[field]) fail("Supply either " + field + " or simulation.");
      if (!simulation) return calculate(args);
      args[field] = syntheticRows(simulation, args.days);
      validate(schema, args, "input");
      return {dataSource:"Simulated daily traffic. Label it as simulated in your answer.",
        syntheticDailyData:true, generatedDays:args[field].length, ...calculate(args)};
    });
  }

  registerSeries(dailyExample, "rows", "compare_periods", "Compare the latest two complete periods using daily totals. Returns daily averages, permutation tests and the traffic change from impressions and CTR.",
    object({ rows: list(object({ date, ...metrics }), 728, 14), days: { type: "integer", minimum: 7, maximum: 364, multipleOf: 7 } }),
    ({ rows, days }) => {
      unique(rows, "date");
      const sorted = [...rows].sort((a, b) => a.date.localeCompare(b.date)).slice(-2 * days);
      if (sorted.length !== 2 * days || Date.parse(sorted.at(-1).date) - Date.parse(sorted[0].date) !== (2 * days - 1) * 86400000)
        fail("Supply " + (2 * days) + " consecutive dates for the requested comparison. Do not fill missing observations with zeros.");
      const result = M.drop({ parts: ["date"], rows: sorted.map(row => ({ ...row, position: null })) }, days);
      const stats = ({ before, now, change, p, verdict }) => ({ before, now, change, changePct:before ? 100 * change / before : null, p, verdict });
      return { days, earlierStart: result.from, laterStart: result.start, end: result.to, clicksPerDay: stats(result),
        impressionsPerDay: stats(result.impressionsTest), changeFromImpressions: result.fromImpressions,
        changeFromCtr: result.fromRate, note: "No clear change does not prove nothing changed." };
    });

  register("competing_pages", "Find searches where multiple pages each receive at least 10% of impressions and the search has at least 100 impressions. This alone does not prove harm.",
    object({ rows: list(object({ query: text, page: { ...text, maxLength: 2048 }, ...metrics, position },
      ["query", "page", "clicks", "impressions"])) }), ({ rows }) => {
      const clean = rows.map(row => {
        if (row.page.trim() !== row.page || !/^https?:\/\//i.test(row.page) || !URL.canParse(row.page)) fail("Each page needs an absolute HTTP or HTTPS URL.");
        return { position: null, ...row };
      });
      return { shareBasis:"Each page’s share of query impressions, expressed as a fraction.", queries: M.competing({ parts: ["query", "page"], rows: clean }) };
    });

  register("update_overlap", "List Google updates in the bundled calendar overlapping an inclusive date range. Timing does not establish cause.",
    object({ start: date, end: date }), ({ start, end }) => {
      if (end < start) fail("End precedes start.");
      const calendar = window.WDT_UPDATES;
      if (!calendar?.length) fail("Update calendar unavailable.");
      const updates = calendar.filter(row => row.start <= end && (row.end || row.start) >= start);
      const unknownEnd = calendar.filter(row => !row.end && row.start < start);
      const open = unknownEnd.map(row => " The " + row.name + " that began on " + row.start + " has no end date in the calendar, so it may overlap too.").join("");
      return { start, end, calendarEntries:calendar.length, updates,
        summary:updates.length
          ? "Listed overlaps for " + start + " to " + end + ": " + updates.length + "." + open
          : "No confirmed overlaps from " + start + " to " + end + " in the bundled calendar." + open,
        unknownEnd,
        latestListedStart: calendar.map(row => row.start).sort().at(-1),
        note: "Bundled snapshot only. Updates with an unknown end that began before this range may overlap. Timing does not establish cause." };
    });

  const page = { ...text, maxLength: 2048 };
  const pageTotals = list(object({ page, ...metrics }));
  const dayMs = 86400000;
  const checkPage = url => {
    if (!/^https?:\/\/[^/\s]+/i.test(url) || /\s/.test(url) || !URL.canParse(url))
      fail("Supply an absolute HTTP or HTTPS page URL.");
  };
  function complete(rows, minimum) {
    unique(rows, "date");
    const sorted = [...rows].sort((a,b) => a.date.localeCompare(b.date));
    if (sorted.length < minimum || Date.parse(sorted.at(-1).date) - Date.parse(sorted[0].date) !== (sorted.length-1)*dayMs)
      fail("Supply at least " + minimum + " consecutive daily observations without gaps.");
    return sorted;
  }

  register("migration", "Measure click retention from supplied before and after page totals and a URL map. Does not check live redirects.",
    object({ before: pageTotals, after: pageTotals, moves: list(object({ from: page, to: page })),
      beforeDays: { ...count, minimum: 1 }, afterDays: { ...count, minimum: 1 } }),
    ({ before, after, moves, beforeDays, afterDays }) => {
      for (const rows of [before, after]) {
        unique(rows, "page");
        rows.forEach(row => checkPage(row.page));
      }
      const pairs = moves.map(({from,to}) => { checkPage(from); checkPage(to); return [from,to]; });
      const table = rows => ({ parts: ["page"], rows });
      const result = M.migration(table(before), table(after), pairs, [beforeDays,afterDays]);
      return { ...result, note: "Clicks per day. moved is the destination fraction, kept includes residual source clicks. Existing destination traffic counts in the baseline. Missing URLs can reflect partial exports." };
    });

  registerSeries(decayExample, "rows", "content_decay", "Find sustained losses against peak 12-week traffic. Supply continuous daily clicks for each page, including observed zeros.",
    object({ rows: list(object({ page, date, clicks: count }), 10000, 168) }), ({rows}) => {
      const byPage = new Map();
      for (const row of rows) {
        checkPage(row.page);
        const url = row.page.split("#")[0];
        if (!byPage.has(url)) byPage.set(url, []);
        byPage.get(url).push(row);
      }
      let range;
      for (const series of byPage.values()) {
        const daily = complete(series,168);
        const span = daily[0].date + "/" + daily.at(-1).date;
        if (range && range !== span) fail("Use the same observation window for all pages.");
        range = span;
      }
      const result = M.decay({ parts:["date","page"], rows });
      return { ...result, pagesChecked: byPage.size, note: "peak and latest are 84-day ranges. Compare their daily averages (before and now). change is a fraction. A range end is not a single peak day. Only complete four-week blocks ending on the latest date are used.",
        seasonalCheck: result.year ? "Comparison available 52 weeks earlier." : "Insufficient history to rule out seasonality." };
    });

  registerSeries(seasonalExample, "rows", "seasonality", "Compare the last two complete years of consecutive monthly traffic, derived from daily clicks. A repeated pattern is not proof of cause.",
    object({ rows: list(object({ date, clicks: count }), 3660, 730) }), ({rows}) => {
      const series = complete(rows,730);
      const end = new Date(series.at(-1).date);
      if (new Date(end.getTime()+dayMs).getUTCDate() !== 1) fail("End the series on a calendar month's last day.");
      const start = M.iso(Date.UTC(end.getUTCFullYear()-2,end.getUTCMonth()+1,1));
      if (series[0].date > start) fail("Two complete, consecutive years are required.");
      const selected = series.filter(r => r.date >= start);
      const result = M.seasons({ parts:["date"], rows:selected.map(r=>({...r, impressions:0, position:null})) });
      const method = "Descriptive comparison of monthly levels. No statistical significance test was performed.";
      return { method, ...result };
    });

  register("validate_export", "Check supplied CSV or TSV text for Search Console headers, valid metrics and usable dimensions. No file access.",
    object({ csv: csvText, lines: { ...list({...text,maxLength:2000},500,2),
      description:"For short CSV samples, one line per string with headers first. Omit csv." } }, []),
    ({csv,lines}) => {
      if (!!csv === !!lines) fail("Supply either csv or lines.");
      if (lines) {
        csv = lines.join("\n");
        validate(csvText,csv,"input.csv");
      }
      const cells = M.parseCsv(csv);
      if (cells.length < 2 && csv.includes("\\n"))
        fail("Literal backslash-n found. Retry with real line breaks between records. No rows were checked.");
      if (cells.length < 2) fail("Include headers and data rows.");
      const heads = cells[0].map(s=>s.trim().toLowerCase().replace(/_/g," "));
      if (new Set(heads).size !== heads.length || heads.includes("")) fail("Use distinct, nonblank column headings.");
      if (cells.some(r=>r.length !== heads.length)) fail("Column count differs from the header.");
      for (const dimension of [/^(top )?(query|queries|keywords?)$/, /^((top )?pages?|urls?|address)$/, /^(day|date|data date)$/]) {
        if (heads.filter(name=>dimension.test(name)).length>1) fail("Multiple columns identify the same dimension.");
      }
      let table;
      try { table = M.readTable(cells); } catch (e) {
        // The reader quotes the file for a person. An agent only gets the reason, because a cell can hold anything.
        if (/^None of the/.test(e.message)) fail("None of the rows could be used. Clicks and impressions have to be whole numbers, clicks can't be more than impressions and dates look like 2026-11-30.");
        fail(e.message.replace(/, and it has .*$/s, "."));
      }
      const issues = [], warnings = [];
      const dateColumn = heads.findIndex(name=>["day","date","data date"].includes(name));
      if (dateColumn>=0 && cells.slice(1).some(row=>!/^\d{4}-\d{2}-\d{2}$/.test(row[dateColumn].trim())))
        issues.push("Expected dates in YYYY-MM-DD form.");
      const positions = heads.flatMap((name,i)=>name.endsWith("position")?[i]:[]);
      if (cells.slice(1).some(row=>positions.some(i=>row[i].includes("%")))) issues.push("Position cannot be a percentage.");
      if (table.skipped) issues.push(...table.left.map(r => r.rows + (r.rows === 1 ? " row with " : " rows with ") + r.why));
      if (!table.parts.length) issues.push("Missing dimension.");
      for (const part of table.parts) {
        if (table.rows.some(r=>!r[part])) issues.push("Blank " + part + ".");
      }
      if (table.parts.includes("page") && table.rows.some(r=>!/^https?:\/\//i.test(r.page) || !URL.canParse(r.page)))
        issues.push("Expected absolute page URLs.");
      if (table.guess || table.unsure) warnings.push("Verify inferred headings and comparison order.");
      if (table.cut) warnings.push("Check whether the export reached its row limit.");
      if (table.parts.includes("date")) {
        const days = new Set(table.rows.map(r=>r.date)), dates = [...days].sort();
        if (days.size !== table.rows.length && table.parts.length===1) issues.push("Duplicate daily totals.");
        if ((Date.parse(dates.at(-1))-Date.parse(dates[0]))/dayMs+1 !== days.size) warnings.push("Calendar gaps or non-daily rows.");
      }
      if (table.unplaced.rows) issues.push(table.unplaced.rows + (table.unplaced.rows === 1 ? " row has" : " rows have") + " a position that can't be right. It counts as unknown.");
      const unknown = table.rows.filter(r=>[r, ...(r.before ? [r.before] : [])].some(one=>one.impressions && one.position === null)).length;
      if (heads.some(h=>h.endsWith("position")) && unknown > table.unplaced.rows) warnings.push("Rows without a position: " + (unknown - table.unplaced.rows) + ".");
      return { valid: !issues.length, dimensions:table.parts, periods:table.periods, parsedRows:table.rows.length,
        skippedRows:table.skipped,
        skippedReasons:table.left.map(({why,rows,first})=>({why,rows,
          ...(why==="more clicks than impressions" ? {example:first.match(/row [0-9]+: [0-9]+ clicks and [0-9]+ impressions$/)?.[0]} : {})})),
        issues, warnings, note:"Checks the supplied table only. Individual tools also enforce their history and input requirements." };
    });

  // The list of queries is large and few visitors have an agent, so it's only loaded when one asks for it.
  let loading;
  const reports = () => {
    if (window.WDT_SQL) return window.WDT_SQL;
    loading ??= new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = new URL("webmcp-sql.js", here).href;
      script.onload = () => resolve(window.WDT_SQL);
      script.onerror = () => { loading = null; script.remove(); reject(new Error("The list of reports didn't load. Try again.")); };
      document.head.append(script);
    });
    return loading;
  };
  register("generate_sql", "Use two separate calls for discovery and SQL. First send only a question. Then omit question and supply the report ID, engine, property and dates. Returns SQL and bindings without running it.",
    object({ question:text, report:text, engine:{...text,enum:["sqlite","bigquery"]}, property:page,
      start:date, end:date, previousStart:date, previousEnd:date, urlPattern:page, project:text, dataset:text }, []),
    async input => {
      const catalog = await reports();
      if (input.question) {
        if (Object.keys(input).length !== 1) fail("Retry with only question. After the shortlist, send a second call with report and parameters, omitting question.");
        const words = [...new Set(input.question.toLowerCase().match(/[a-z0-9]+/g) || [])]
          .filter(w=>w.length>2 && !"how the are did for and what which with from get show".split(" ").includes(w));
        const matches = Object.entries(catalog).map(([report,item])=>{
          const title = (report.replaceAll("_"," ")+" "+item.title).toLowerCase();
          const score = words.reduce((n,w)=>n+(title.includes(w)?3:item.description.toLowerCase().includes(w)?1:0),0);
          return {report,title:item.title,score,engines:["sqlite","bigquery"].filter(e=>item[e]),url:item.url};
        }).filter(r=>r.score).sort((a,b)=>b.score-a.score).slice(0,5);
        return matches.length ? {matches} : {matches, hint:"No report has these words. Try the metric or the thing you compare, such as queries, pages, countries, movers or positions."};
      }
      const {report,engine,property,start,end,previousStart,previousEnd,urlPattern,project,dataset} = input;
      if (!report || !Object.hasOwn(catalog,report)) fail("Find a public report using question first.");
      const entry = catalog[report];
      if (!engine || !entry[engine]) fail("Choose an available engine for this report.");
      let sql = entry[engine];
      if (!property || !start || !end || start>end) fail("Supply the property and an ordered start and end date.");
      const parameters = {property,start,end};
      if (sql.includes("@previousStart")) {
        if (!previousStart || !previousEnd || previousStart>previousEnd || previousEnd>=start)
          fail("Supply a non-overlapping earlier previousStart and previousEnd.");
        Object.assign(parameters,{previousStart,previousEnd});
      } else if (previousStart || previousEnd) fail("This report does not compare periods.");
      if (sql.includes("@urlPattern")) {
        if (!urlPattern) fail("Supply urlPattern for SQL LIKE, for example % for all pages.");
        parameters.urlPattern=urlPattern;
      } else if (urlPattern) fail("This report does not accept a URL pattern.");
      if (engine==="bigquery") {
        if (!project || !dataset || !/^[a-z][a-z0-9-]{4,28}[a-z0-9]$/.test(project) || !/^[A-Za-z_][A-Za-z0-9_]*$/.test(dataset))
          fail("Supply a valid project ID and dataset name.");
        sql=sql.replaceAll("your-project.searchconsole.",project+"."+dataset+".");
      } else if (project || dataset) fail("SQLite does not take project or dataset.");
      return {sql,parameters,source:entry.url, note:"Bind dates as DATE in BigQuery and ISO text in SQLite. Other parameters are strings. Check period coverage and position completeness before interpreting changes. Preview only."};
    });

  registerSeries(dailyExample, "daily", "traffic_diagnosis", "Compare daily traffic, break down changes, check overlapping updates and optionally model CTR or analyse query totals. No attribution of causes.",
    object({ daily: list(object({ date, ...metrics }),728,14), days:{type:"integer",minimum:7,maximum:364,multipleOf:7},
      queries:queryRows, brands, scenario:object({lowCtrPct:percent,highCtrPct:percent}) },["daily","days"]),
    ({daily,days,queries,brands,scenario})=>{
      if (brands && !queries) fail("Brand analysis needs query totals.");
      const traffic = run("compare_periods",{rows:daily,days});
      const updates = run("update_overlap",{start:traffic.earlierStart,end:traffic.end});
      const result = {traffic, updates, note:"Updates are context only. Optional query totals describe the supplied rows, not all traffic."};
      if (queries) {
        result.groups = run("group_queries",{rows:queries}).groups;
        if (brands) result.brand = run("brand_share",{rows:queries,brands});
      }
      if (scenario) {
        const recent = daily.filter(row=>row.date>=traffic.laterStart);
        const total = key=>recent.reduce((sum,row)=>sum+row[key],0);
        if (total("impressions")) result.scenario = run("traffic_scenario",{...scenario,clicks:total("clicks"),impressions:total("impressions")});
        else Object.assign(result, {scenario:null, scenarioReason:"The later period has no impressions, so a click rate can't be applied to it."});
      }
      return result;
    });
})();
