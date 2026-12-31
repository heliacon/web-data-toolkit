// The tools that read a Search Console export in your browser. The sums are in measure.js. This file only draws, and neither of them
// sends anything: the page's own policy (Content-Security-Policy) stops the browser from doing it too.
const M = Measure;
const UPDATES = window.WDT_UPDATES || [], EXAMPLES = window.WDT_EXAMPLES || {}, BRAND = window.WDT_BRAND || "";

const el = (tag, set = {}, ...inside) => {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(set)) if (name.startsWith("on")) node.addEventListener(name.slice(2), value); else if (value !== null && value !== false) node.setAttribute(name, value === true ? "" : value);
  node.append(...inside.flat().filter((one) => one !== null && one !== undefined));
  return node;
};
const SVG = "http://www.w3.org/2000/svg";
const draw = (tag, set, text) => {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(set)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  return node;
};
const whole = (value) => (value === null || value === undefined ? "" : Math.round(value).toLocaleString("en-GB"));
const tenth = (value) => (value === null || value === undefined ? "" : value.toLocaleString("en-GB", { minimumFractionDigits: 1, maximumFractionDigits: 1 }));
const percent = (value, places = 1) => (value === null || value === undefined ? "" : `${(value * 100).toFixed(places)}%`);
const signed = (value, show = whole) => { const text = show(Math.abs(value)); return /[1-9]/.test(text) ? (value < 0 ? "\u2212" : "+") + text : text; };
const count = (number, one, many = one + "s") => `${number.toLocaleString("en-GB")} ${number === 1 ? one : many}`;

// ---- parts

let made = 0;
// A spreadsheet needs 1,234 and \u221284 as numbers. The first column is a name, and a name can look like a number.
const plain = (row) => row.map((cell, n) => (n && typeof cell === "string" && /^[+\u2212]?\d{1,3}(,\d{3})*(\.\d+)?$/.test(cell) ? Number(cell.replace(/,/g, "").replace("\u2212", "-")) : cell));
const table = (title, heads, rows, { most = 25, file = null, name = title, note = null, full = null, id = null } = {}) => {
  const named = id ? { id } : {};
  if (!rows.length) return el("div", {}, el("h3", named, title), el("p", {}, note || "Nothing to list."));
  const shown = rows.slice(0, most), save = () => {
    const link = el("a", { download: `${file || title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.csv`, href: URL.createObjectURL(new Blob([M.toCsv(heads, full || rows.map(plain))], { type: "text/csv" })) });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  return el("div", {}, el("h3", named, title), note ? el("p", {}, note) : null,
    el("div", { class: "scroll", tabindex: 0, role: "region", "aria-label": title }, el("table", { class: "data" }, el("thead", {}, el("tr", {}, heads.map((head) => el("th", {}, head)))),
      el("tbody", {}, shown.map((row) => el("tr", {}, row.map((cell) => el("td", {}, cell === null || cell === undefined ? "" : String(cell)))))))),
    el("p", { class: "caption" }, rows.length > most ? `The first ${most} of ${rows.length.toLocaleString("en-GB")}. ` : "", el("button", { type: "button", class: "small", onclick: save }, `Download ${name[0].toLowerCase() + name.slice(1)} as CSV`)));
};

const lines = (title, series, { days, bands = [], format = whole, top = null } = {}) => {
  const small = window.innerWidth < 640, width = small ? 380 : 900, height = small ? 240 : 300, [left, right, high, low] = [small ? 46 : 60, 12, 26, 26], values = series.flatMap((one) => one.values.filter((value) => value !== null)), peak = Math.max(...values, 0) * 1.05;
  const most = top || (format === whole && peak < 40 ? 4 * Math.max(1, Math.ceil(peak / 4)) : peak) || 1;        // whole numbers need whole steps
  const x = (n) => left + (width - left - right) * n / Math.max(1, days.length - 1), y = (value) => height - low - (height - high - low) * value / most, id = `chart${made += 1}`;
  const svg = draw("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-labelledby": id });
  svg.append(draw("title", { id }, title));
  for (let tick = 0; tick <= 4; tick += 1) svg.append(draw("line", { x1: left, x2: width - right, y1: y(most * tick / 4), y2: y(most * tick / 4), class: "tool-grid" }), draw("text", { x: left - 8, y: y(most * tick / 4) + 4, "text-anchor": "end" }, format(most * tick / 4)));
  for (const band of bands) {
    const inside = days.map((day, n) => [day, n]).filter(([day]) => day >= band.start && day <= (band.end || "9999")).map(([, n]) => n);
    if (!inside.length) continue;
    const mark = draw("rect", { x: x(inside[0]), y: high - 12, width: Math.max(4, x(inside.at(-1)) - x(inside[0])), height: 6, class: "tool-band" });
    mark.append(draw("title", {}, `${band.name}: ${band.start} to ${band.end || "ongoing"}`));
    svg.append(mark);
  }
  for (const one of series) {
    let path = "", pen = "M";
    one.values.forEach((value, n) => { if (value === null) pen = "M"; else { path += `${pen}${x(n).toFixed(1)},${y(value).toFixed(1)}`; pen = "L"; } });
    svg.append(draw("path", { d: path, class: `tool-line ${one.kind || ""}` }));
  }
  for (let n = 0; n < days.length; n += Math.max(1, Math.ceil(days.length / (small ? 3 : 6)))) svg.append(draw("text", { x: x(n), y: height - 6, "text-anchor": n ? "middle" : "start" }, days[n]));
  return el("figure", {}, el("figcaption", {}, title, series.length > 1 ? `. ${series.map((one) => `${one.name}: ${{ thick: "thick line", thin: "thin line", dash: "dashed line" }[one.kind]}`).join(", ")}` : ""), svg, el("details", {}, el("summary", {}, "The figures"), table(title, ["", ...series.map((one) => one.name)], days.map((day, n) => [day, ...series.map((one) => (one.values[n] === null ? "" : format === whole ? tenth(one.values[n]) : format(one.values[n])))]), { most: 400 })));
};
const week = (values) => values.map((_value, n) => { const some = values.slice(Math.max(0, n - 6), n + 1).filter((value) => value !== null); return some.length ? some.reduce((a, b) => a + b, 0) / some.length : null; });

const limits = (...items) => el("div", {}, el("h3", {}, "What this file can't tell you"), el("ul", {}, items.flat().filter(Boolean).map((item) => el("li", {}, item))));
const box = (label, set = {}, hint = null) => { const input = el(set.rows ? "textarea" : "input", { autocomplete: "off", spellcheck: "false", ...set }); return { input, view: el("label", {}, label, hint ? el("small", {}, hint) : null, input) }; };

// Reads files or pasted rows and hands over {name, table} for each one that has something in it, and whether it's the example.
// example is the name of an example file and named is the brand box, which the example fills in with its own brand.
const source = (label, use, example = null, named = null) => {
  const say = el("p", { role: "status", class: "tool-say" }), picker = el("input", { type: "file", multiple: true, accept: ".csv,.tsv,.txt,.zip" }), paste = el("textarea", { rows: 4, "aria-label": `${label}: paste rows with their headings`, spellcheck: "false" });
  const draft = el("small", { class: "tool-draft" }), back = el("button", { type: "button", class: "small", onclick: () => restore() }, "Go back to your own file");
  back.hidden = true;
  let turn = 0;                                          // a large file that's still being read must not replace a newer one
  let sample = false, said = "", own = null, inUse = null, kept = "";                      // own is the last file of somebody's own, which stays out of the example
  const tell = (text) => { said = text; say.textContent = text; };
  const hand = (good) => { back.hidden = !(example && sample && own); use(good, sample); };
  // An empty list goes to the tool when nothing could be read, so the answer from the file before doesn't stay under the reason.
  const reject = (why) => { tell(why); hand([]); };
  const mark = () => { draft.textContent = paste.value.trim() && paste.value !== inUse ? "These rows aren't in use. Choose Use these rows to read them." : ""; };
  const run = (texts) => {
    const good = [], bad = [];
    for (const [name, text] of Object.entries(texts)) { try { good.push({ name, table: M.readTable(M.parseCsv(text)) }); } catch (error) { if (!/^filters?\.csv$/i.test(name)) bad.push(`${name}: ${error.message}`); } }
    const left = ({ table: one }) => (one.left.length ? `, ${count(one.skipped, "row")} left out: ${one.left.map((some) => `${some.rows.toLocaleString("en-GB")} with ${some.why}${some.first ? `, such as ${some.first}` : ""}`).join("; ")}` : "");
    const guessed = good.filter((one) => one.table.guess).map((one) => one.name).join(" and "), unsure = good.filter((one) => one.table.unsure);
    if (!good.length) { reject(bad.join(" ") || "There's nothing in there to read."); return; }
    tell([`Read ${good.map((one) => `${one.name} (${count(one.table.rows.length, "row")}${left(one)})`).join(", ")}.`, guessed && `The headings aren't in English, so I took ${guessed} for searches.`,
      ...unsure.map((one) => (one.table.names[0] ? `The dates in the headings of ${one.name} can be read in two ways. I took ${one.table.names[0]} as the later period, because Search Console writes that one first.` : `The headings of ${one.name} don't have dates that I can read. I took the first column of each number as the later period, because Search Console writes that one first.`)), bad.length && `Not read: ${bad.join(" ")}`].filter(Boolean).join(" "));
    if (!sample) own = { good, said };
    hand(good);
  };
  // The brand of the example goes in with it and out again when a file of your own comes, unless you've changed it.
  // Going back to your own file always brings back the brand you had with it.
  const brand = (now, whole = false) => { if (named && now) { if (!sample) kept = named.value || ""; named.value = BRAND; } else if (named && sample && (whole || named.value === BRAND)) named.value = kept; sample = now; };
  const again = (texts, made = false, pasted = false) => { turn += 1; picker.value = ""; inUse = pasted ? paste.value : null; brand(made); if (!made) own = null; run(texts); mark(); };
  const restore = () => { turn += 1; brand(false, true); tell(own.said); hand(own.good); };
  paste.addEventListener("input", mark);
  picker.addEventListener("change", async () => {
    const texts = {}, mine = turn += 1;
    inUse = null; mark();
    if (picker.files.length) { brand(false); own = null; tell("Reading the file."); hand([]); } else tell(said === "Reading the file." ? "" : said);      // a large one takes a while, and the last answer isn't about it
    try {
      for (const file of picker.files) {
        if (file.size > 100e6) throw new Error(`${file.name} is over 100MB, which is too much for a browser.`);
        const inside = /\.zip$/i.test(file.name) ? await M.unzip(await file.arrayBuffer()) : { [file.name]: await file.text() };
        for (const [name, text] of Object.entries(inside)) texts[name in texts ? `${file.name}: ${name}` : name] = text;
      }
      if (mine !== turn) return;
      if (Object.keys(texts).length) run(texts); else if (picker.files.length) reject("There's no CSV file in there.");
    } catch (error) { if (mine === turn) reject(error.message); }
  });
  const view = el("div", { class: "tool-source" }, el("label", {}, label, picker), el("details", {}, el("summary", {}, "Or paste the rows"), paste, draft, el("button", { type: "button", onclick: () => again({ "the pasted rows": paste.value }, false, true) }, "Use these rows")),
    example && EXAMPLES[example] ? el("button", { type: "button", class: "small", onclick: () => again({ "the example file": EXAMPLES[example] }, true) }, "Try it with an example") : null, back, say);
  view.read = again;
  // Takes the file out again. Rows that were pasted go with it.
  view.clear = () => { turn += 1; picker.value = ""; if (inUse !== null) paste.value = ""; inUse = null; brand(false); own = null; tell(""); hand([]); mark(); picker.focus?.(); };
  // What the line under the file says while something else is used in its place. Without a text it's about the file again.
  view.instead = (text) => { say.textContent = text || said; };
  return view;
};
const best = M.pick;
// A short line for a screen reader. The tables themselves would be read out whole on every key press.
const live = el("p", { class: "tool-live", role: "status" });
document.body.append(live);
// Shows the result of a tool, or the reason why there's none. Without files there's nothing to show. A tool keeps the files and
// not what it took from them, so a file of the wrong kind can't leave the rows of the last one behind.
const VERDICT = { "no clear change": "can't be told apart from normal day-to-day variation, which isn't proof that nothing changed", "too few days to tell": "can't be tested, because there are too few days" };
const says = (verdict) => VERDICT[verdict] || `is ${verdict}`;
const into = (place, make, files = null) => { try { place.replaceChildren(...[files && !files.length ? [] : make()].flat().filter(Boolean)); live.textContent = place.querySelector(".tool-answer")?.textContent || (place.firstChild ? "The results are ready." : ""); } catch (error) { place.replaceChildren(el("p", { class: "note" }, error.message)); live.textContent = error.message; } place.setAttribute("aria-busy", "false"); };
// Works the answer out again shortly after the last key, or at once when somebody leaves the box. The answer from before is dimmed until then.
const waits = (input, out, show) => {
  let timer = null, last = input.value;
  const go = () => { clearTimeout(timer); last = input.value; show(); };
  input.addEventListener("input", () => { if (out.firstChild) out.setAttribute("aria-busy", "true"); clearTimeout(timer); timer = setTimeout(go, 400); });
  input.addEventListener("change", () => { if (input.value !== last) go(); });
};
const place = () => el("div", { class: "tool-out" });
const brandBox = () => box("Your brand", { placeholder: "acme|acme shop" }, "Brand searches get far more clicks, so they're left out of the comparison. Put | between spellings.");
const brandOf = (input) => M.brandOf(input.value);
const cutNote = (tables) => (tables.some((one) => one.cut) ? "The file stops at a round number of rows, so it's probably cut off. Search Console only exports the 1,000 rows with the most clicks." : null);
// How many searches the brand takes out, with a way to undo it, and whether that's all of them.
const branded = (rows, test, clear) => {
  const left = test ? M.brandShare(rows, test).brand.searches : 0;
  return { all: left > 0 && left === rows.length, note: left ? el("p", { class: "note" }, `Your brand leaves out ${left.toLocaleString("en-GB")} of ${count(rows.length, "search", "searches")}. `, el("button", { type: "button", class: "small", onclick: clear }, "Clear the brand")) : null };
};
const spot = (value) => (value === null || value === undefined ? "unavailable" : tenth(value));
const compared = (got) => el("p", {}, `${got.start} to ${got.to} against ${got.paired ? "the earlier period in the file" : `${got.from} to ${got.rows[0].at(-1).date}`}`);
const nameOf = (row) => row.query ?? row.page;

// Which days were compared, because the file or the number asked for doesn't always give what somebody expects.
const NAMES = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"];
const span = (got) => {
  const gone = NAMES.filter((_name, n) => !got.weekdays.includes(n)), without = gone.length ? ` ${gone.join(" and ")} are left out, because one of the periods has none.` : "";
  if (!got.paired) return `This is ${got.length} days up to ${got.to} against the ${got.length} days before, from ${got.from}. Mondays are only compared with Mondays.${got.days.some((one) => one !== got.length) ? ` There's data on ${got.days[1]} of the later days and ${got.days[0]} of the earlier ones, and each weekday counts the same in both averages.` : ""}${without}`;
  return `This compares ${got.days[1]} days of the later period, from ${got.start} to ${got.to}, with the days next to them in the file.${got.left ? ` ${count(got.left, "later day")} from ${got.start} on ${got.left === 1 ? "is" : "are"} left out, because one of the periods has no data there.` : ""}`
    + ` The file doesn't have the dates of the earlier period, so I've taken it to be the one just before${got.taken !== got.span ? `, and its ${got.span} days to be ${got.taken} with one missing` : ""}. If you compared with last year or more days are missing at either end, a Monday may be set against another weekday.${without}`;
};
const listed = () => (UPDATES.length ? `The list has updates from ${UPDATES.map((one) => one.start).sort()[0]} to ${UPDATES.map((one) => one.end || one.start).sort().at(-1)}` : "The list is empty");

// ---- the tools

const TOOLS = {
  analyser(root) {
    const out = place(), brand = brandBox(), using = el("div", { class: "tool-files" });
    let now = [], earlier = [], sample = false, pairing = null;
    const clear = () => { brand.input.value = ""; show(); };
    const show = () => { pairing = null; into(out, make, now); list(); };
    // Both files by name, also when the earlier one's panel is closed. The example only has its own.
    const list = () => {
      const line = (name, files, view, button, more = "") => (files.length ? el("p", {}, `${name}: ${files.map((one) => one.name).join(", ")}${more}. `, el("button", { type: "button", class: "small", onclick: () => view.clear() }, button)) : null);
      using.replaceChildren(...(sample ? [] : [line("Your file", now, mine, "Remove your file"), line("Earlier file", earlier, old, "Remove the earlier file", pairing?.from === "own" ? ", which isn't used because your file has two periods of its own" : "")]).filter(Boolean));
      panel.hidden = sample;
    };
    const make = () => {
      const part = now.some((one) => one.table.parts.includes("query")) ? "query" : "page", main = best(now, part), test = part === "query" ? brandOf(brand.input) : null, what = part === "query" ? "search" : "page", many = part === "query" ? "searches" : "pages";
      const parts = [el("h2", {}, "Results")], mark = branded(main.rows, test, clear);
      parts.push(mark.note);
      if (!mark.all) parts.push(...lists(main, test, what, many));
      pairing = M.comparison(main, sample ? [] : earlier, part);
      const two = pairing.rows;
      if (pairing.why) parts.push(el("h2", {}, "The two periods"), el("p", { class: "note" }, `They can't be compared, because of the earlier file. ${pairing.why}`));
      if (two) {
        const moved = M.moved(two), change = (row) => [nameOf(row), whole(row.before.clicks), whole(row.clicks), signed(row.change), ...(placed ? [`${spot(row.before.position)} \u2192 ${spot(row.position)}`] : [])], placed = two.some((row) => row.position !== null || row.before.position !== null), heads = [what, "before", "now", "change", ...(placed ? ["position"] : [])];
        parts.push(el("h2", {}, "The two periods"), pairing.names?.every(Boolean) ? el("p", {}, `The later period is ${pairing.names[0]} and the earlier one is ${pairing.names[1]}, from the headings in your file.`) : null, el("p", {}, `The ${many} in the files had ${whole(moved.before.clicks)} clicks before and ${whole(moved.now.clicks)} now. Impressions went from ${whole(moved.before.impressions)} to ${whole(moved.now.impressions)}.`),
          table("Lost most", heads, moved.lost.map(change), { most: 10, name: `lost ${many}` }), table("Gained most", heads, moved.gained.map(change), { most: 10, name: `gained ${many}` }), table("Where the change is", ["", many, "change in clicks"], moved.states.map((one) => [one.state, whole(one.rows), signed(one.change)]), { name: "change by group", note: "A row that's only in one of the files may have dropped off the end of the export, so it isn't always new or gone." }));
      }
      const tables = [...now, ...(pairing.from === "earlier" ? earlier : [])].map((one) => one.table);
      parts.push(limits(cutNote(tables), part === "query" ? "Which page each search leads to, and so whether two pages compete. Search Console exports them in separate files." : "Which searches lead to each page. Search Console exports them in separate files.", two ? "Whether the change is more than normal ups and downs. That takes the days, so use the traffic drop tool with Chart.csv." : "What changed. Compare two dates in Search Console before you export, or add an earlier file.",
        "Searches that Google doesn't name. They're in the totals in Search Console but never in a list.", "What's above you on the page, such as adverts or an AI Overview. They lower the click rate too.", !test && part === "query" ? "How your ordinary searches do by themselves. You haven't filled in a brand, so brand searches are in the comparison and make the others look worse." : null));
      return parts;
    };
    const lists = (main, test, what, many) => {
      const list = M.shortlist(main.rows, test), none = M.noClicks(main.rows, test), parts = [];
      const hidden = test ? main.rows.filter((row) => !row.clicks && row.impressions > 0 && test.test(row.query || "")).length : 0, amount = (n) => `${whole(n)} ${n === 1 ? what : many}`;
      const left = hidden ? ` ${amount(hidden)} with no clicks ${hidden === 1 ? "matches" : "match"} your brand and ${hidden === 1 ? "isn't" : "aren't"} in this list.` : "";
      parts.push(table("Your shortlist", [what, "why", "clicks", "impressions", "position", "extra clicks"], list.map((row) => [nameOf(row), row.why.join(". "), whole(row.clicks), whole(row.impressions), tenth(row.position), `about ${whole(row.extra)}`]), { most: 15, file: "shortlist", name: "shortlist", full: list.map((row) => [nameOf(row), row.why.join(". "), row.clicks, row.impressions, row.position, Math.round(row.extra)]),
        note: list.length ? "Extra clicks is what your own click rate would bring for the impressions you have now, over the same dates as the file. It's an estimate and not a promise, and the lines can't be added up." : none.length ? el("span", {}, `No ${what} met the shortlist criteria. `, el("a", { href: "#no-clicks" }, `View ${amount(none.length)} with impressions and no clicks`), ".") : `No ${what} met the shortlist criteria.` }));
      try {
        const curve = M.curve(main.rows, test), at = [...Array(20)].map((_one, n) => curve.find((row) => row.position === n + 1) || null);
        parts.push(lines("Your click rate by position", [{ name: "your own", values: at.map((row) => row && row.ctr), kind: "thin" }, { name: "smoothed", values: at.map((row) => row && row.curve), kind: "thick" }], { days: at.map((_one, n) => String(n + 1)), format: (value) => percent(value, 0) }));
        parts.push(table("Click rate by position", ["position", many, "impressions", "clicks", "CTR", "smoothed"], curve.map((row) => [row.position, row.searches, whole(row.impressions), whole(row.clicks), percent(row.ctr), percent(row.curve)]), { most: 20 }));
      } catch (error) { parts.push(el("h3", {}, "Your click rate by position"), el("p", {}, error.message)); }
      try {
        const near = M.striking(main.rows, test);
        parts.push(table("Just off page one", [what, "clicks", "impressions", "position", "extra clicks near position 8"], near.rows.map((row) => [nameOf(row), whole(row.clicks), whole(row.impressions), tenth(row.position), `about ${whole(row.extra)}`]), { note: `At an average position from 10 to 20, with 100 impressions or more. Your ${many} at positions 7 to 9 have a click rate of ${percent(near.rate)}.` }));
      } catch (error) { parts.push(el("h3", {}, "Just off page one"), el("p", {}, error.message)); }
      parts.push(table("No clicks", [what, "impressions", "position", "clicks to expect", "flag"], none.map((row) => [nameOf(row), whole(row.impressions), tenth(row.position), row.expected === null ? "insufficient data" : tenth(row.expected), row.odd ? "unusual" : ""]), { id: "no-clicks", name: `${many} with no clicks`, note: none.length ? `Unusual means your click rate would have brought 3 or more. The others may just have had too few impressions or a low position. Insufficient data means your file has too little near that position to say, or the position is past 20.${left}` : `There are none in this file.${left}` }));
      return parts;
    };
    waits(brand.input, out, show);
    const mine = source("Your export from Search Console, as a ZIP or CSV", (files, made) => { now = files; sample = made; show(); }, "queries", brand.input), old = source("The earlier export", (files) => { earlier = files; show(); });
    const panel = el("details", {}, el("summary", {}, "Add an earlier period from another file"), old);
    root.append(mine, brand.view, panel, using, out);
  },

  curve(root) {
    const out = place(), brand = brandBox(), at = box("Position", { type: "number", min: 1, max: 20, step: 0.1, value: 5 }), shown = box("Impressions", { type: "number", min: 1, value: 1000 });
    let files = [];
    const clear = () => { brand.input.value = ""; show(); };
    const show = () => into(out, () => {
      const rows = best(files, "query").rows, mark = branded(rows, brandOf(brand.input), clear);
      if (mark.all) return [mark.note];
      const curve = M.curve(rows, brandOf(brand.input)), cells = new Map(curve.map((row) => [row.position, [row.clicks, row.impressions, (row.position - 1) * row.impressions]])), line = new Map(curve.map((row) => [row.position, row.curve]));
      let answer = null;
      try {
        const asked = M.amount(at.input.value, "Position", { whole: false, least: 1, most: 20 }), times = M.amount(shown.input.value, "Impressions", { least: 1 }), near = curve.some((row) => Math.abs(row.position - asked) <= 1);
        answer = near ? `${whole(M.expectedRate(cells, line, asked) * times)} clicks at your own click rate of ${percent(M.expectedRate(cells, line, asked))}` : "You have no searches near that position, so it can't be told.";
      } catch (error) { answer = error.message; }
      return [mark.note, el("p", { class: "tool-answer" }, answer),
        table("Your click rate by position", ["position", "searches", "impressions", "CTR", "smoothed"], curve.map((row) => [row.position, row.searches, whole(row.impressions), percent(row.ctr), percent(row.curve)]), { most: 20 })];
    }, files);
    [brand, at, shown].forEach((one) => one.input.addEventListener("input", show));
    root.append(source("Queries.csv from your export", (some) => { files = some; show(); }, "queries", brand.input), el("div", { class: "filters" }, at.view, shown.view), brand.view, out);
  },

  scenario(root) {
    const out = place(), boxes = [box("Impressions", { type: "number", min: 1, value: 10000 }), box("Clicks now", { type: "number", min: 0, value: 150 }), box("Low CTR, %", { type: "number", min: 0, max: 100, step: 0.1, value: 2 }), box("High CTR, %", { type: "number", min: 0, max: 100, step: 0.1, value: 4 })];
    const show = () => into(out, () => {
      const [impressions, clicks, low, high] = [["Impressions", { least: 1 }], ["Clicks now"], ["Low CTR", { whole: false, most: 100 }], ["High CTR", { whole: false, most: 100 }]].map(([name, rules], n) => M.amount(boxes[n].input.value, name, rules)), got = M.scenario({ impressions, clicks, low: low / 100, high: high / 100 });
      return [el("p", { class: "tool-answer" }, `${signed(got.low)} to ${signed(got.high)} clicks`), el("p", {}, `Your click rate is ${percent(got.now, 2)} now. This keeps your impressions where they are, and a better position can change those too.`)];
    });
    boxes.forEach((one) => one.input.addEventListener("input", show));
    root.append(el("div", { class: "filters" }, boxes.map((one) => one.view)), out);
    show();
  },

  brand(root) {
    const out = place(), brand = box("Your brand", { placeholder: "acme|acme shop" }, "Put | between spellings.");
    let files = [];
    const show = () => into(out, () => {
      const test = brandOf(brand.input);
      if (!test) return [el("p", {}, "Fill in your brand.")];
      const rows = best(files, "query").rows, got = M.brandShare(rows, test), all = got.brand.clicks + got.other.clicks, shown = got.brand.impressions + got.other.impressions, line = (name, one) => [name, whole(one.searches), whole(one.clicks), percent(all ? one.clicks / all : null), whole(one.impressions), percent(shown ? one.impressions / shown : null)];
      return [el("p", { class: "tool-answer" }, all ? `${percent(got.brand.clicks / all)} of the clicks in this file are from brand searches` : "There are no clicks in this file"), table("Brand and non-brand", ["", "searches", "clicks", "share", "impressions", "share"], [line("brand", got.brand), line("non-brand", got.other)]),
        table("Counted as brand", ["search", "clicks"], rows.filter((row) => test.test(row.query)).sort((a, b) => b.clicks - a.clicks).map((row) => [row.query, whole(row.clicks)]), { most: 10, note: "Check these, because a short name can match other words." }), el("p", {}, "It only counts the searches in the file. The ones Google doesn't name could be either.")];
    }, files);
    brand.input.addEventListener("input", show);
    root.append(source("Queries.csv from your export", (some) => { files = some; show(); }, "queries", brand.input), brand.view, out);
  },

  regex(root) {
    const out = place(), words = box("Words to match, one on each line", { rows: 4 }), entire = el("input", { type: "checkbox", checked: true }), tests = box("Searches to try it on, one on each line", { rows: 4 });
    const show = () => into(out, () => {
      if (!words.input.value.trim()) return [];
      const text = M.writeRegex(words.input.value.split("\n"), entire.checked), test = M.toRegex(text), tried = tests.input.value.split("\n").map((one) => one.trim()).filter(Boolean);
      return [el("p", {}, `Choose Custom (regex) in the query filter of Search Console and paste this. It has ${text.length} of the 4,096 characters you can use.`), el("pre", { tabindex: 0 }, el("code", {}, text)), tried.length ? table("Your searches", ["search", ""], tried.map((one) => [one, test.test(one) ? "matches" : "doesn't match"]), { most: 100 }) : null];
    });
    [words, tests].forEach((one) => one.input.addEventListener("input", show)); entire.addEventListener("change", show);
    root.append(words.view, el("label", { class: "tool-check" }, entire, " Whole words only, so tent doesn't match content"), tests.view, out);
  },

  group(root) {
    const out = place(), paste = box("Or type searches, one on each line", { rows: 4 });
    let files = [];
    // Typed searches come first. A file empties the box, so what's shown is always the last thing somebody gave it.
    const typed = () => paste.input.value.split("\n").map((one) => one.trim()).filter(Boolean).map((query) => ({ query, clicks: 0, impressions: 0 }));
    const show = () => into(out, () => {
      const mine = typed(), rows = mine.length ? mine : files.length ? best(files, "query").rows : [], figures = !mine.length;
      from.instead(mine.length ? `These are the ${count(mine.length, "typed search", "typed searches")}.${files.length ? " The file isn't used while there's something in the box." : ""}` : null);
      if (!rows.length) return [];
      return [table("Groups", ["group", "searches", ...(figures ? ["clicks", "impressions"] : []), "for example"], M.group(rows).map((one) => [one.group, whole(one.searches), ...(figures ? [whole(one.clicks), whole(one.impressions)] : []), one.examples.join(", ")]), { note: "Each search is in one group, the word it shares with the most others, and a group needs 3 searches. It goes by words and doesn't know that tent and shelter mean the same." })];
    });
    paste.input.addEventListener("input", show);
    const from = source("Queries.csv from your export", (some) => { files = some; paste.input.value = ""; show(); }, "queries");
    root.append(from, paste.view, out);
  },

  significance(root) {
    const out = place(), length = box("Days in each period", { type: "number", min: 7, max: 364, value: 28 }, "Use a multiple of 7."), used = el("p", { class: "tool-used" });
    let files = [];
    const show = () => { used.textContent = ""; into(out, make, files); };
    const make = () => {
      const got = M.drop(best(files, "date"), Number(length.input.value));
      used.textContent = M.daysNote(got, Number(length.input.value));
      const line = (name, one) => [name, tenth(one.before), tenth(one.now), signed(one.change, tenth), one.verdict];
      return [compared(got), el("p", { class: "tool-answer" }, `The change in clicks ${says(got.verdict)}`), table("A day on average", ["", "before", "now", "change", "that's"], [line("clicks", got), line("impressions", got.impressionsTest)], { name: "daily averages", note: span(got) })];
    };
    waits(length.input, out, show);
    root.append(source("Chart.csv or Dates.csv from your export", (some) => { files = some; show(); }, "dates"), length.view, used, out);
  },

  drop(root) {
    const out = place(), length = box("Days in each period", { type: "number", min: 7, max: 364, value: 28 }, "Use a multiple of 7."), used = el("p", { class: "tool-used" });
    let files = [];
    const show = () => { used.textContent = ""; into(out, make, files); };
    const make = () => {
      const got = M.drop(best(files, "date"), Number(length.input.value)), [before, now] = got.rows, shown = got.paired ? now : [...before, ...now], since = shown[0].date, late = UPDATES.filter((one) => one.start <= got.to && (one.end || "9999") >= since);
      used.textContent = M.daysNote(got, Number(length.input.value));
      // With two periods in one file the earlier dates aren't known, so its days are drawn under the later ones they're next to in the file.
      const day = (iso) => M.iso(Date.parse(`${iso}T00:00:00Z`) - got.gap * 86400000), was = new Map(before.map((row) => [row.date, row.clicks]));
      const drawn = got.paired ? [{ name: "earlier", values: shown.map((row) => was.get(day(row.date)) ?? null), kind: "dash" }, { name: "later", values: shown.map((row) => row.clicks), kind: "thick" }]
        : [{ name: "each day", values: shown.map((row) => row.clicks), kind: "thin" }, { name: "7-day average", values: week(shown.map((row) => row.clicks)), kind: "thick" }];
      const parts = [compared(got), el("p", { class: "tool-answer" }, `Clicks went from ${tenth(got.clicks[0])} to ${tenth(got.clicks[1])} a day. That ${says(got.verdict)}.`),
        el("p", {}, `The change in impressions accounts for ${signed(got.fromImpressions, tenth)} clicks a day and the change in click rate for ${signed(got.fromRate, tenth)}. ${late.length ? `These Google updates are in ${got.paired ? "the later dates" : "the dates"}: ${late.map((one) => `${one.name} (${one.start} to ${one.end || "ongoing"})`).join(", ")}. That's timing and doesn't show a cause.` : `No Google update on the list is in ${got.paired ? "the later dates" : "these dates"}.`} ${listed()}.`), el("p", {}, span(got)),
        lines("Clicks by day", drawn, { days: shown.map((row) => row.date), bands: UPDATES })];
      const both = files.filter((one) => one.table.periods === 2 && !one.table.parts.includes("date"));
      for (const { table: some } of both.filter((one) => ["query", "page", "device", "country"].some((part) => one.table.parts.includes(part)))) { const part = some.parts[0], moved = M.moved(some.rows); parts.push(table(`Lost most by ${part}`, [part, "before", "now", "change"], moved.lost.map((row) => [row[part], whole(row.before.clicks), whole(row.clicks), signed(row.change)]), { most: 10, note: got.paired ? null : "This compares the two periods you chose in Search Console, and they can be other dates than the ones above." })); }
      parts.push(limits(both.length ? null : "Which pages or searches it comes from. Compare the two periods in Search Console, export that and choose the ZIP.", "The cause. It could also be the season, a change on your site or tracking of robots by Google.", got.held < 380 ? "Whether it happens every year. That takes the same weeks of last year." : null));
      return parts;
    };
    waits(length.input, out, show);
    root.append(source("Your export, with Chart.csv or Dates.csv in it", (some) => { files = some; show(); }, "dates"), length.view, used, out);
  },

  updates(root) {
    const out = place();
    root.append(source("Chart.csv or Dates.csv from your export", (files) => into(out, () => {
      const days = M.daily(best(files, "date")), near = (from, to) => days.filter((row) => row.date >= from && row.date <= to), day = (iso, move) => M.iso(Date.parse(`${iso}T00:00:00Z`) + move * 86400000), mean = (rows) => (rows.length ? rows.reduce((sum, row) => sum + row.clicks, 0) / rows.length : null);
      const rows = UPDATES.filter((one) => one.start <= days.at(-1).date && (one.end || "9999") >= days[0].date).map((one) => {
        const before = near(day(one.start, -14), day(one.start, -1)), end = one.end || days.at(-1).date, after = near(day(end, 1), day(end, 14)), other = UPDATES.some((two) => two !== one && two.start <= day(end, 14) && (two.end || "9999") >= day(one.start, -14));
        return [one.name, one.start, one.end || "ongoing", before.length === 14 ? tenth(mean(before)) : "not enough days", after.length === 14 ? tenth(mean(after)) : "not enough days", other ? "another update is close, so they can't be told apart" : ""];
      });
      return [lines("Clicks by day, with Google updates along the top", [{ name: "each day", values: days.map((row) => row.clicks), kind: "thin" }, { name: "7-day average", values: week(days.map((row) => row.clicks)), kind: "thick" }], { days: days.map((row) => row.date), bands: UPDATES }),
        table("Each update", ["update", "from", "to", "clicks a day in the 14 days before", "in the 14 days after", ""], rows, { note: `${listed()}, so an update before or after that isn't here.` }), limits("Whether an update caused a change. Two things at the same time isn't proof, and the season moves clicks too.", "Which pages it touched. That takes a file with pages and dates.")];
    }, files), "dates"), out);
  },

  competing(root) {
    const out = place();
    root.append(source("A file with the query and the page on each row", (files) => into(out, () => {
      const file = files.find((one) => one.table.parts.includes("query") && one.table.parts.includes("page")) || files[0], got = M.competing(file.table);
      return [table("Searches that show two or more of your pages", ["search", "impressions", "clicks", "pages, with their share of the impressions and average position"], got.map((one) => [one.query, whole(one.impressions), whole(one.clicks), one.pages.map((page) => `${page.page} (${percent(page.share, 0)}${page.position === null ? "" : `, ${tenth(page.position)}`})`).join("  ")]), { note: got.length ? "Each page has 10% or more of the impressions of a search with 100 or more." : "No search with 100 impressions shows two pages that each have 10% or more of them." }),
        limits("Whether Google keeps swapping them. That takes dates too, and two pages for one search can be a good thing.", cutNote([file.table]))];
    }, files), "competing"), out);
  },

  decay(root) {
    const out = place();
    root.append(source("A file with the page and the date on each row", (files) => into(out, () => {
      const file = files.find((one) => one.table.parts.includes("page") && one.table.parts.includes("date")) || files[0], got = M.decay(file.table), line = (row) => [row.page, tenth(row.before), tenth(row.now), percent(row.change, 0), row.ago === null ? "no data" : tenth(row.ago), row.seasonal ? "probably seasonal" : "fading"];
      return [table("Pages that have been falling for months", ["page", "clicks a day at their best", "now", "change", "a year ago", ""], got.rows.map(line), { note: "Their best 12 weeks against the latest 12, for pages with 30 clicks or more at their best that are still down in each of the last three months." }),
        limits(got.year ? null : "Whether a page is only out of season. The file doesn't have the same weeks of last year.", "Why. It could be a lower position, fewer searches or a lower click rate.")];
    }, files), "decay"), out);
  },

  seasons(root) {
    const out = place(), names = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    root.append(source("A file with two full years of dates", (files) => into(out, () => {
      const got = M.seasons(best(files, "date"));
      return [el("p", { class: "tool-answer" }, got.seasonal ? "The last two years go up and down in the same months, so this may be seasonal" : "The last two years don't go up and down in the same months, so I wouldn't call it seasonal"),
        lines("Clicks a day against the usual month of that year", got.rows[0].levels.map((_one, n, all) => ({ name: got.years[n], values: got.rows.map((row) => row.levels[n]), kind: n === all.length - 1 ? "thick" : n === all.length - 2 ? "thin" : "dash" })), { days: names.map((name) => name.slice(0, 3)), format: (value) => percent(value, 0) }),
        table("Each month", ["month", ...got.years], got.rows.map((row) => [names[Number(row.month) - 1], ...row.levels.map((value) => percent(value, 0))]), { most: 12, note: "100% is an ordinary month of that year." }), limits("Whether it's the season or something you do at the same time every year.", "The next year. Two years can agree by luck, and it takes three to be sure. Steady growth or decline is taken out before the years are compared.")];
    }, files), "seasons"), out);
  },

  migration(root) {
    const out = place(), days = [box("Days in the earlier file", { type: "number", min: 1, value: 28 }), box("Days in the later file", { type: "number", min: 1, value: 28 })], moves = box("Old and new addresses, with a comma between them", { rows: 4, placeholder: "https://www.example.com/old/,https://www.example.com/new/" }), files = [[], []];
    const boxes = [...days, moves];
    let sample = false, typed = [], filled = [];              // what was in the boxes before the example, and what the example put there
    const show = () => into(out, () => {
      if (!files[0].length || !files[1].length || !moves.input.value.trim()) return [];
      const { list, left } = M.movesOf(moves.input.value), got = M.migration(best(files[0], "page"), best(files[1], "page"), list, days.map((one, n) => M.amount(one.input.value, `Days in the ${n ? "later" : "earlier"} file`, { least: 1 })));
      const share = (value) => (value === null ? "" : percent(value, 0)), note = got.was ? ` That's ${share(got.moved)} moved to the new address and ${share(got.kept)} kept at both addresses.` : "";
      return [left.length ? el("p", { class: "note" }, `${count(list.length, "line")} of your list ${list.length === 1 ? "is" : "are"} used and ${left.length} ${left.length === 1 ? "is" : "are"} left out, because both addresses have to start with https:// or http:// (row ${left.slice(0, 5).join(", ")}${left.length > 5 ? " and more" : ""}).`) : null,
        el("p", { class: "tool-answer" }, `The pages you moved had ${tenth(got.was)} clicks a day. The new addresses have ${tenth(got.now)} and the old ones still have ${tenth(got.left)}.${note}`),
        table("Each new page", ["new page", "old pages", "before", "at the new address", "still at the old ones", "moved to the new address", "kept at both addresses", "to check"], got.rows.map((row) => [row.to, row.from.join("  "), tenth(row.was), tenth(row.now), tenth(row.left), share(row.moved), share(row.kept), [row.known ? "" : "no old address of it is in the earlier file, so check how it's written", row.seen ? "" : "not seen in search yet"].filter(Boolean).join("; ")]), { note: "Clicks a day. Moved to the new address is what the new page has now, as a share of what it and the old pages had before. Kept at both addresses also counts what the old pages still get." }),
        table("Pages with clicks that are gone and aren't in your list", ["page", "clicks a day before"], got.missing.map((row) => [row.page, tenth(row.was)])), limits("Whether the redirects work. That takes a crawl.", "Whether the site as a whole fell in the same weeks. Look at that first.", cutNote(files.map((one) => one)))];
    });
    // Your own file doesn't go with the other half of the example.
    const take = (n) => (some, made) => {
      if (sample && !made) { sample = false; boxes.forEach((one, at) => { if (one.input.value === filled[at]) one.input.value = typed[at]; }); both[1 - n].clear(); }
      files[n] = some;
      show();
    };
    boxes.forEach((one) => waits(one.input, out, show));
    const both = [source("Pages.csv from before the move", take(0)), source("Pages.csv from after the move", take(1))];
    const example = () => { if (!sample) typed = boxes.map((one) => one.input.value); sample = true; filled = ["28", "28", EXAMPLES.moves]; boxes.forEach((one, at) => { one.input.value = filled[at]; }); ["before", "after"].forEach((name, n) => both[n].read({ [`the example from ${name} the move`]: EXAMPLES[name] }, true)); };
    root.append(EXAMPLES.moves ? el("button", { type: "button", class: "small", onclick: example }, "Try it with an example") : null, ...both, el("div", { class: "filters" }, days.map((one) => one.view)), moves.view, out);
  },
};

document.querySelectorAll("[data-tool]").forEach((root) => { root.replaceChildren(); TOOLS[root.dataset.tool](root); });
