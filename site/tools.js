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
// A cell is a text or {text, view}: the text goes into the download and the view on the page.
const wordOf = (cell) => (cell && typeof cell === "object" ? cell.text : cell);
// An address as its path, with the whole one behind it. When the addresses of a list have different hosts, the path alone would hide which one it is.
const paths = (all) => {
  const host = (url) => (/^https?:\/\/[^/?#]*/i.exec(url) || [""])[0], one = new Set(all.map(host)).size === 1;
  return (url) => { const short = one ? url.slice(host(url).length) || "/" : url; return short === url ? url : { text: url, view: () => el("details", { class: "tool-url" }, el("summary", {}, short), el("span", {}, url)) }; };
};
// key has the columns that a narrow screen starts with, and any screen when there are more than six. A button shows the others, and the download always has all of them.
const table = (title, heads, rows, { most = 25, file = null, name = title, note = null, full = null, id = null, key = null } = {}) => {
  const named = id ? { id } : {};
  if (!rows.length) return el("div", {}, el("h3", named, title), el("p", {}, note || "Nothing to list."));
  const shown = rows.slice(0, most), made = sampling ? "example-" : "", label = `${sampling && !/^example/i.test(name) ? "example " : ""}${name[0].toLowerCase()}${name.slice(1)}`, save = () => {
    const link = el("a", { download: `${made}${(file || title.toLowerCase().replace(/[^a-z0-9]+/g, "-")).replace(/^example-/, "")}.csv`, href: URL.createObjectURL(new Blob([M.toCsv(heads, full || rows.map((row) => plain(row.map(wordOf))))], { type: "text/csv" })) });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  const many = key && heads.length > 6 ? " tool-many" : "", more = (n) => (key && !key.includes(n) ? "tool-more" : null), region = el("div", { class: `scroll${many}`, tabindex: 0, role: "region", "aria-label": title }, el("table", { class: "data" }, el("thead", {}, el("tr", {}, heads.map((head, n) => el("th", { scope: "col", class: more(n) }, head)))),
    el("tbody", {}, shown.map((row) => el("tr", {}, row.map((cell, n) => el("td", { class: more(n) }, cell === null || cell === undefined ? "" : cell.view ? cell.view() : String(cell))))))));
  let all = false;
  const every = key && el("button", { type: "button", class: `small tool-every${many}`, "aria-expanded": "false", onclick: () => { all = !all; region.setAttribute("class", `scroll${many}${all ? " tool-all" : ""}`); every.setAttribute("aria-expanded", String(all)); every.textContent = all ? "Show fewer columns" : `Show all ${heads.length} columns`; } }, `Show all ${heads.length} columns`);
  return el("div", {}, el("h3", named, title), note ? el("p", {}, note) : null, every, region,
    el("p", { class: "caption" }, rows.length > most ? `The first ${most} of ${rows.length.toLocaleString("en-GB")}. ` : "", el("button", { type: "button", class: "small", onclick: save }, `Download ${label} as CSV`)));
};

const lines = (title, series, { days, bands = [], format = whole, top = null, across = "day", note = null } = {}) => {
  const small = window.innerWidth < 640, width = small ? 380 : 900, height = small ? 240 : 300, [left, right, high, low] = [small ? 46 : 60, 12, 26, 26], values = series.flatMap((one) => one.values.filter((value) => value !== null)), peak = Math.max(...values, 0) * 1.05;
  const most = top || (format === whole && peak < 40 ? 4 * Math.max(1, Math.ceil(peak / 4)) : peak) || 1;        // whole numbers need whole steps
  const x = (n) => left + (width - left - right) * n / Math.max(1, days.length - 1), y = (value) => height - low - (height - high - low) * value / most, id = `chart${made += 1}`;
  const svg = draw("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-labelledby": id });
  svg.append(draw("title", { id }, title));
  for (let tick = 0; tick <= 4; tick += 1) svg.append(draw("line", { x1: left, x2: width - right, y1: y(most * tick / 4), y2: y(most * tick / 4), class: "tool-grid" }), draw("text", { x: left - 8, y: y(most * tick / 4) + 4, "text-anchor": "end" }, format(most * tick / 4)));
  const within = (band) => days.map((day, n) => [day, n]).filter(([day]) => day >= band.start && day <= (band.end || "9999")).map(([, n]) => n), shade = draw("rect", { y: high - 12, height: height - high - low + 12, x: 0, width: 0, class: "tool-span" }), picked = el("p", { class: "tool-picked" });
  svg.append(shade);
  for (const band of bands) {
    const inside = within(band);
    if (!inside.length) continue;
    const mark = draw("rect", { x: x(inside[0]), y: high - 12, width: Math.max(4, x(inside.at(-1)) - x(inside[0])), height: 6, class: "tool-band" });
    mark.append(draw("title", {}, `${band.name}: ${band.start} to ${band.end || "ongoing"}`));
    svg.append(mark);
  }
  for (const one of series) {
    let path = "", pen = "M";
    // A value with none on either side is a dot.
    one.values.forEach((value, n) => { if (value === null) pen = "M"; else { path += `${pen}${x(n).toFixed(1)},${y(value).toFixed(1)}${pen === "M" && (one.values[n + 1] ?? null) === null ? "h0" : ""}`; pen = "L"; } });
    svg.append(draw("path", { d: path, class: `tool-line ${one.kind || ""}` }));
  }
  for (let n = 0; n < days.length; n += Math.max(1, Math.ceil(days.length / (small ? 3 : 6)))) svg.append(draw("text", { x: x(n), y: height - 6, "text-anchor": n ? "middle" : "start" }, days[n]));
  const figure = el("figure", { tabindex: -1 }, el("figcaption", {}, title, series.length > 1 ? `. ${series.map((one) => `${one.name}: ${{ thick: "thick line", thin: "thin line", dash: "dashed line" }[one.kind]}`).join(", ")}` : ""), picked, svg, note ? el("p", { class: "caption" }, note) : null, el("details", {}, el("summary", {}, "The figures"), table(title, [across, ...series.map((one) => one.name)], days.map((day, n) => [day, ...series.map((one) => (one.values[n] === null ? (one.none ? { text: "", view: () => one.none } : "") : format === whole ? tenth(one.values[n]) : format(one.values[n])))]), { most: 400 })));
  // Marks the dates of one band, for a button next to its name in a table.
  figure.mark = (band) => {
    const inside = within(band), from = x(inside[0]);
    shade.setAttribute("x", from); shade.setAttribute("width", Math.max(4, x(inside.at(-1)) - from));
    picked.textContent = `Marked: ${band.name}, ${band.start} to ${band.end || "ongoing"}.`;
    announce(picked.textContent);
    figure.focus?.({ preventScroll: true }); figure.scrollIntoView?.({ block: "nearest" });
  };
  return figure;
};
// The clicks of each day with their seven-day average. rows are the days to draw and all the days of the file, because the average of the first ones needs the days before them.
const byDay = (title, rows, all = rows) => {
  const dates = M.calendar(rows), clicks = new Map(rows.map((row) => [row.date, row.clicks])), gone = dates.length - rows.length;
  return lines(title, [{ name: "each day", values: dates.map((date) => clicks.get(date) ?? null), kind: "thin", none: "no data" }, { name: "7-day average", values: M.weekly(all, dates), kind: "thick", none: "needs 7 days" }],
    { days: dates, bands: UPDATES, note: gone ? `${count(gone, "date")} in between ${gone === 1 ? "has" : "have"} no data. The average needs all seven days.` : null });
};

const limits = (...items) => el("div", {}, el("h3", {}, "What this file can't tell you"), el("ul", {}, items.flat().filter(Boolean).map((item) => el("li", {}, item))));
// Two or more ways to go, as buttons of which one is on.
const choice = (label, options, use) => {
  const buttons = options.map(([name, value]) => el("button", { type: "button", class: "small", "aria-pressed": "false", onclick: () => { view.pick(value); use(value); } }, name)), view = el("div", { class: "tool-choice", role: "group", "aria-label": label }, buttons);
  view.pick = (value) => buttons.forEach((one, n) => one.setAttribute("aria-pressed", String(options[n][1] === value)));
  return view;
};
const box = (label, set = {}, hint = null) => { const input = el(set.rows ? "textarea" : "input", { autocomplete: "off", spellcheck: "false", ...set }); return { input, view: el("label", {}, label, hint ? el("small", {}, hint) : null, input) }; };

// Reads files or pasted rows and hands over {name, table} for each one that has something in it, and whether it's the example.
// example is the name of an example file and named is the brand box, which the example fills in with its own brand.
// boxes are the other ones of the tool: what was in them before the example comes back with your own file.
const source = (label, use, example = null, named = null, boxes = []) => {
  const say = el("p", { class: "tool-say" }), picker = el("input", { type: "file", multiple: true, accept: ".csv,.tsv,.txt,.zip" }), paste = el("textarea", { rows: 4, "aria-label": `${label}: paste rows with their headings`, spellcheck: "false" });
  const draft = el("small", { class: "tool-draft" }), pasting = el("details", {}, el("summary", {}, "Or paste the rows"), paste, draft, el("button", { type: "button", onclick: () => again({ "the pasted rows": paste.value }, false, true) }, "Use these rows")), back = el("button", { type: "button", class: "small", onclick: () => restore() }, "Go back to your own file");
  back.hidden = true;
  let turn = 0;                                          // a large file that's still being read must not replace a newer one
  let sample = false, said = "", own = null, inUse = null, kept = "", before = [], opened = false;                      // own is the last file of somebody's own, which stays out of the example
  const tell = (text) => { said = text; say.textContent = text; };
  const hand = (good) => { back.hidden = !(example && sample && own); use(good, sample); };
  // An empty list goes to the tool when nothing could be read, so the answer from the file before doesn't stay under the reason.
  const reject = (why, short = why) => { tell(why); heard = short; hand([]); };
  const mark = () => { draft.textContent = paste.value.trim() && paste.value !== inUse ? "These rows aren't in use. Choose Use these rows to read them." : ""; };
  const run = (texts) => {
    const good = [], bad = [];
    for (const [name, text] of Object.entries(texts)) { try { good.push({ name, table: M.readTable(M.parseCsv(text)) }); } catch (error) { if (!/^filters?\.csv$/i.test(name)) bad.push(`${name}: ${error.message}`); } }
    const left = ({ table: one }) => (one.left.length ? `, ${count(one.skipped, "row")} left out: ${one.left.map((some) => `${some.rows.toLocaleString("en-GB")} with ${some.why}${some.first ? `, such as ${some.first}` : ""}`).join("; ")}` : "");
    const unplaced = good.filter((one) => one.table.unplaced.rows).map(({ name, table: { unplaced: one } }) => `${count(one.rows, "row")} of ${name} ${one.rows === 1 ? "has" : "have"} a position that can't be right, such as ${one.first}. A position is a number of 1 or more. The clicks are used and the position isn't.`);
    const guessed = good.filter((one) => one.table.guess).map((one) => one.name).join(" and "), unsure = good.filter((one) => one.table.unsure);
    if (!good.length) { reject(bad.join(" ") || "There's nothing in there to read.", bad[0]); return; }
    tell([`Read ${good.map((one) => `${one.name} (${count(one.table.rows.length, "row")}${left(one)})`).join(", ")}.`, guessed && `The headings aren't in English, so I took ${guessed} for searches.`,
      ...unsure.map((one) => (one.table.names[0] ? `The dates in the headings of ${one.name} can be read in two ways. I took ${one.table.names[0]} as the later period, because Search Console writes that one first.` : `The headings of ${one.name} don't have dates that I can read. I took the first column of each number as the later period, because Search Console writes that one first.`)), ...unplaced, bad.length && `Not read: ${bad.join(" ")}`].filter(Boolean).join(" "));
    if (!sample) own = { good, said, inUse };
    const [read, out] = ["rows", "skipped"].map((what) => good.reduce((sum, one) => sum + (what === "rows" ? one.table.rows.length : one.table.skipped), 0));
    heard = `Read ${count(read, "row")}${out ? ` and left out ${whole(out)}` : ""}.`;
    hand(good);
  };
  // The brand of the example goes in with it and out again when a file of your own comes, unless you've changed it.
  // Going back to your own file always brings back the brand you had with it.
  // Pasted text is folded away while the example is there, so it isn't in view when somebody shares their screen.
  const brand = (now, whole = false) => { if (now && !sample) opened = Boolean(pasting.open); if (now) pasting.open = false; else if (sample && whole) pasting.open = opened; if (now && !sample) before = boxes.map((one) => one.input.value); else if (!now && sample && whole) boxes.forEach((one, n) => { one.input.value = before[n]; }); if (named && now) { if (!sample) kept = named.value || ""; named.value = BRAND; } else if (named && sample && (whole || named.value === BRAND)) named.value = kept; sample = now; };
  const again = (texts, made = false, pasted = false) => { turn += 1; picker.value = ""; inUse = pasted ? paste.value : null; brand(made); if (!made) own = null; run(texts); mark(); };
  const restore = (move = true) => { turn += 1; brand(false, true); tell(own.said); inUse = own.inUse; mark(); heard = "Your own file is back."; hand(own.good); if (move) picker.focus?.(); };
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
  const view = el("div", { class: "tool-source" }, el("label", {}, label, picker), pasting,
    example && EXAMPLES[example] ? el("button", { type: "button", class: "small", onclick: () => again({ "the example file": EXAMPLES[example] }, true) }, "Try it with an example") : null, back, say);
  view.read = again;
  // Takes the file out again. Rows that were pasted go with it.
  view.clear = () => { turn += 1; picker.value = ""; if (inUse !== null) paste.value = ""; inUse = null; brand(false); own = null; tell(""); hand([]); mark(); picker.focus?.(); };
  // For a tool with one example for two files: is there a file of somebody's own behind the example, and what was here before it.
  view.held = () => own !== null;
  view.home = () => { if (own) restore(false); else { turn += 1; if (sample) pasting.open = opened; brand(false); tell(""); hand([]); mark(); } };
  return view;
};
const best = M.pick;
// Whether the result that's being made is the example's, which the tool tells into. The result says so and its downloads too.
let sampling = false;
// One short line for a screen reader: how many rows were read, and the answer or what's wrong. The tables themselves would be read out whole on
// every key press. heard is what the file has to say, and the result that follows takes it along.
const live = el("p", { class: "tool-live", role: "status" });
document.body.append(live);
let heard = "", soon = null, starting = true;                 // nothing is read out for a tool that only fills itself in when the page opens
const announce = (...some) => { if (starting) return; const text = [heard, ...some].filter(Boolean).join(" "); heard = ""; clearTimeout(soon); soon = setTimeout(() => { live.textContent = text; }, 300); };
// Shows the result of a tool, or the reason why there's none. Without files there's nothing to show. A tool keeps the files and
// not what it took from them, so a file of the wrong kind can't leave the rows of the last one behind.
const VERDICT = { "no clear change": "can't be told apart from normal day-to-day variation, which isn't proof that nothing changed", "too few days to tell": "can't be tested, because there are too few days" };
const says = (verdict) => VERDICT[verdict] || `is ${verdict}`;
const into = (place, make, files = null, sample = false) => {
  const inside = place.contains?.(document.activeElement);
  place.tell = null;
  sampling = sample;
  try { const parts = [files && !files.length ? [] : make()].flat().filter(Boolean); place.replaceChildren(...(sampling && parts.length ? [el("p", {}, el("b", {}, "This is example data, not yours."))] : []), ...parts); announce(place.tell || place.querySelector(".tool-answer")?.textContent || (place.firstChild ? "The results are ready." : "")); } catch (error) { place.replaceChildren(el("p", { class: "note" }, error.message)); announce(error.message); }
  place.setAttribute("aria-busy", "false");
  place.fold.show(true);
  if (inside) place.fold.focus?.();                         // the button somebody was on has gone with the old result
};
// Works the answer out again shortly after the last key, or at once when somebody leaves the box. The answer from before is dimmed until then.
const waits = (input, out, show) => {
  let timer = null, last = input.value;
  const go = () => { clearTimeout(timer); last = input.value; show(); };
  input.addEventListener("input", () => { if (out.firstChild) out.setAttribute("aria-busy", "true"); clearTimeout(timer); timer = setTimeout(go, 400); });
  input.addEventListener("change", () => { if (input.value !== last) go(); });
};
// The pattern with a button that copies it. When the browser says no, it's selected to copy by hand.
const copyOf = (text) => {
  const pre = el("pre", { tabindex: 0 }, el("code", {}, text)), refused = () => { getSelection().selectAllChildren(pre); announce("Selected. Copy it with your keyboard."); button.textContent = "Selected, now copy it"; };
  const button = el("button", { type: "button", class: "small", onclick: async () => { try { await navigator.clipboard.writeText(text); announce("Copied."); button.textContent = "Copied"; } catch { refused(); } setTimeout(() => { button.textContent = "Copy regex"; }, 3000); } }, "Copy regex");
  return el("div", {}, pre, button);
};
// Where the result goes. The button above it folds the result away, and the file and the boxes stay as they are.
const place = () => {
  const out = el("div", { class: "tool-out", id: `result${made += 1}` }), fold = el("button", { type: "button", class: "small tool-fold", "aria-controls": out.set?.id || out.id, onclick: () => fold.show(out.hidden) });
  fold.show = (open) => { fold.hidden = !out.firstChild; out.hidden = !open; fold.textContent = open ? "Hide the result" : "Show the result"; fold.setAttribute("aria-expanded", String(open)); };
  out.fold = fold; fold.show(true);
  return out;
};
const brandBox = () => box("Your brand", { placeholder: "acme|acme shop" }, "Exclude queries containing your brand. Separate spellings with a vertical bar.");
const brandOf = (input) => M.brandOf(input.value);
const cutNote = (tables) => (tables.some((one) => one.cut) ? "The file stops at a round number of rows, so it's probably cut off. Search Console only exports the 1,000 rows with the most clicks." : null);
// Rows without a name, such as the searches Google doesn't name. They're left out, and this says what's on them.
const unnamed = (one, what, from = "") => (one?.rows ? el("p", { class: "note" }, `${count(one.rows, "row")}${from} ${one.rows === 1 ? "has" : "have"} no ${what} and ${one.rows === 1 ? "is" : "are"} left out, with ${count(one.clicks, "click")} and ${count(one.impressions, "impression")}.`) : null);
const NO_POSITION = "This file has no positions. Include the Position column to calculate CTR by position.";
// How many searches the brand takes out, with a way to undo it, and whether that's all of them.
const branded = (rows, test, clear) => {
  const left = test ? M.brandShare(rows, test).brand.searches : 0;
  return { all: left > 0 && left === rows.length, note: left ? el("p", { class: "note" }, `Your brand leaves out ${left.toLocaleString("en-GB")} of ${count(rows.length, "search", "searches")}. `, el("button", { type: "button", class: "small", onclick: clear }, "Clear the brand")) : null };
};
const spot = (value) => (value === null || value === undefined ? "unavailable" : tenth(value));
const compared = (got) => el("p", {}, `${got.start} to ${got.to} against ${got.paired ? "the earlier period in the file" : `${got.from} to ${got.rows[0].at(-1).date}`}`);
const nameOf = (row) => row.query ?? row.page;

// Which days were compared, because the file or the number asked for doesn't always give what somebody expects.
// What's missing stands above the result. How it's done is behind a heading.
const NAMES = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"];
const coverage = (got) => {
  const gone = NAMES.filter((_name, n) => !got.weekdays.includes(n)), notes = [
    got.days.some((one) => one !== got.length) && `${got.days[1]} of ${got.length} days available \u00b7 previous period ${got.days[0]} of ${got.length}.`,
    got.left > 0 && `${count(got.left, "later day")} from ${got.start} on ${got.left === 1 ? "is" : "are"} left out, because one of the periods has no data there.`,
    gone.length && `${gone.join(" and ")} are left out, because one of the periods has none.`,
    got.paired && got.by !== "headings" && `The file doesn't have the dates of the earlier period, so I've taken it to be ${got.taken} days before.`].filter(Boolean);
  return notes.length ? el("p", { class: "note" }, notes.join(" ")) : null;
};
const methods = (got) => el("details", {}, el("summary", {}, "How the days are compared"), el("p", {}, `${!got.paired ? "" : `This compares ${got.days[1]} days of the later period, from ${got.start} to ${got.to}, with the days next to them in the file.${
  got.by === "headings" ? ` The headings put the two periods ${got.taken} days apart.`
    : got.by === "year" ? " The headings say that the earlier period is from a year before. Without its dates a Monday may be set against another weekday."
    : got.by === "pattern" ? ` Some days may be missing. The weekdays of both periods fit best when the two are ${got.taken} days apart. If you compared with last year then that can be wrong.`
    : ` The earlier period is taken to be the one just before${got.taken !== got.span ? `, and its ${got.span} days to be ${got.taken} with one missing` : ""}. If you compared with last year or more days are missing at either end, a Monday may be set against another weekday.`} `}We weight both periods by the weekdays in the later period.`));
const listed = () => (UPDATES.length ? `The list has updates from ${UPDATES.map((one) => one.start).sort()[0]} to ${UPDATES.map((one) => one.end || one.start).sort().at(-1)}` : "The list is empty");

// ---- the tools

const TOOLS = {
  analyser(root) {
    const out = place(), brand = brandBox(), using = el("div", { class: "tool-files" });
    let now = [], earlier = [], sample = false, pairing = null, asked = "query";
    const has = (part) => now.some((one) => one.table.parts.includes(part)), kind = () => (has(asked) || !has(asked === "query" ? "page" : "query") ? asked : asked === "query" ? "page" : "query");
    const which = choice("What to list", [["Queries", "query"], ["Pages", "page"]], (part) => { asked = part; show(); });
    const clear = () => { brand.input.value = ""; show(); brand.input.focus?.(); };
    const show = () => { pairing = null; which.hidden = !(has("query") && has("page")); which.pick(kind()); brand.view.hidden = now.length > 0 && kind() === "page"; into(out, make, now, sample); list(); };
    // Both files by name, also when the earlier one's panel is closed. The example only has its own.
    const list = () => {
      const line = (name, files, view, button, more = "") => (files.length ? el("p", {}, `${name}: ${files.map((one) => one.name).join(", ")}${more}. `, el("button", { type: "button", class: "small", onclick: () => view.clear() }, button)) : null);
      using.replaceChildren(...(sample ? [] : [line("Your file", now, mine, "Remove your file"), line("Earlier file", earlier, { clear: () => { panel.open = true; old.clear(); } }, "Remove the earlier file", pairing?.from === "own" ? ", which isn't used because your file has two periods of its own" : "")]).filter(Boolean));
      panel.hidden = sample;
    };
    const make = () => {
      const part = kind(), main = best(now, part), test = part === "query" ? brandOf(brand.input) : null, what = part === "query" ? "search" : "page", many = part === "query" ? "searches" : "pages";
      const parts = [el("h2", {}, "Results")], mark = branded(main.rows, test, clear);
      parts.push(unnamed(main.unnamed, what), mark.note);
      if (!mark.all) parts.push(...lists(main, test, what, many)); else out.tell = "Your brand leaves out every search.";
      pairing = M.comparison(main, sample ? [] : earlier, part, test);
      const gone = pairing.rows ? pairing.all - pairing.rows.length : 0, two = pairing.rows?.length ? pairing.rows : null;
      if (pairing.why) parts.push(el("h2", {}, "The two periods"), el("p", { class: "note" }, `They can't be compared, because of the earlier file. ${pairing.why}`));
      if (gone && !two) parts.push(el("h2", {}, "The two periods"), el("p", {}, "Your brand leaves out every search in both periods."));
      if (two) {
        const moved = M.moved(two), called = paths(two.map(nameOf)), change = (row) => [called(nameOf(row)), whole(row.before.clicks), whole(row.clicks), signed(row.change), ...(placed ? [`${spot(row.before.position)} \u2192 ${spot(row.position)}`] : [])], placed = two.some((row) => row.position !== null || row.before.position !== null), heads = [what, "before", "now", "change", ...(placed ? ["position"] : [])];
        parts.push(el("h2", {}, "The two periods"), pairing.names?.every(Boolean) ? el("p", {}, `The later period is ${pairing.names[0]} and the earlier one is ${pairing.names[1]}, from the headings in your file.`) : null, unnamed(pairing.unnamed, what, " of the earlier file"), gone ? el("p", { class: "note" }, `Your brand leaves out ${whole(gone)} of ${count(pairing.all, "search", "searches")} here, in both periods. `, mark.note ? null : el("button", { type: "button", class: "small", onclick: clear }, "Clear the brand")) : null, el("p", {}, `The ${many} in the files had ${whole(moved.before.clicks)} clicks before and ${whole(moved.now.clicks)} now. Impressions went from ${whole(moved.before.impressions)} to ${whole(moved.now.impressions)}.`),
          table("Lost most", heads, moved.lost.map(change), { most: 10, name: `lost ${many}`, key: [0, 2, 3] }), table("Gained most", heads, moved.gained.map(change), { most: 10, name: `gained ${many}`, key: [0, 2, 3] }), table("Where the change is", ["group", many, "change in clicks"], moved.states.map((one) => [one.state, whole(one.rows), signed(one.change)]), { name: "change by group", note: "A row that's only in one of the files may have dropped off the end of the export, so it isn't always new or gone." }));
      }
      const daily = !sample && now.find((one) => one.table.parts.includes("date") && !one.table.parts.includes(part));
      if (daily) parts.push(el("h2", {}, "The daily trend"), el("p", {}, `${daily.name} has ${count(new Set(daily.table.rows.map((row) => row.date)).size, "day")}. The `, el("a", { href: "../search-console-file-tools/#traffic-drop" }, "traffic drop tool"), ` compares the latest of them with the ones before, for all your searches together${test ? ", your brand too" : ""}. Choose the file again there, because nothing is passed on. What each ${what} lost or gained isn't in the daily figures. ${two ? "That's in the two periods above." : "That takes a second export, or two dates compared in Search Console."}`));
      const tables = [...now, ...(pairing.from === "earlier" ? earlier : [])].map((one) => one.table);
      parts.push(limits(cutNote(tables), part === "query" ? "Which page each search leads to, and so whether two pages compete. Search Console exports them in separate files." : "Which searches lead to each page. Search Console exports them in separate files.", two ? "Whether the change is more than normal ups and downs. That takes the days, so use the traffic drop tool with Chart.csv." : `What each ${what} lost or gained. Compare two dates in Search Console before you export, or add an earlier file.`,
        "Searches that Google doesn't name. They're in the totals in Search Console but never in a list.", "What's above you on the page, such as adverts or an AI Overview. They lower the click rate too.", !test && part === "query" ? "How your ordinary searches do by themselves. You haven't filled in a brand, so brand searches are in every list here and can make the others look worse." : null));
      return parts;
    };
    const lists = (main, test, what, many) => {
      const list = M.shortlist(main.rows, test), none = M.noClicks(main.rows, test), parts = [];
      const hidden = test ? main.rows.filter((row) => !row.clicks && row.impressions > 0 && test.test(row.query || "")).length : 0, amount = (n) => `${whole(n)} ${n === 1 ? what : many}`;
      const left = hidden ? ` ${amount(hidden)} with no clicks ${hidden === 1 ? "matches" : "match"} your brand and ${hidden === 1 ? "isn't" : "aren't"} in this list.` : "";
      const called = paths(main.rows.map(nameOf)), whose = sample ? "Example" : "Your", by = (value) => tenth(value).replace(/\.0$/, ""), first = list.find((row) => row.rest);
      // One reason on the page for what the download has as two flags.
      const reason = (row) => [row.expected >= 0 && row.why.some((why) => !why.startsWith("Just")) ? `${count(row.clicks, "click")} \u00b7 about ${whole(row.expected)} expected at position ${by(row.position)}` : null, row.why.includes("Just off page one") ? `Just off page one${row.why.length > 1 ? "" : ` at position ${by(row.position)}`}` : null].filter(Boolean).join(". ");
      const empty = `There are none in this file.${left}`;
      if (!main.positions) {
        out.tell = NO_POSITION;
        return [el("p", { class: "note" }, `${NO_POSITION} The shortlist needs it too.`), table("No clicks", [what, "impressions"], none.map((row) => [called(nameOf(row)), whole(row.impressions)]), { id: "no-clicks", name: `${many} with no clicks`, note: none.length ? `Without positions there's no telling which of them should have had clicks.${left}` : empty })];
      }
      out.tell = list.length ? `${amount(list.length)} on the shortlist.` : `No ${what} met the shortlist criteria.`;
      parts.push(table(`${whose} shortlist`, [what, "why", "clicks", "impressions", "position", "extra clicks"], list.map((row) => [called(nameOf(row)), reason(row), whole(row.clicks), whole(row.impressions), tenth(row.position), `about ${whole(row.extra)}`]), { most: 15, file: "shortlist", name: sample ? "example shortlist" : "shortlist", key: [0, 1], full: list.map((row) => [nameOf(row), reason(row), row.clicks, row.impressions, row.position, Math.round(row.extra)]),
        note: list.length ? `Estimates use other ${many} at similar positions. They overlap, so don't add them. Extra clicks are for the dates in the file.${first ? ` A ${what} with 100 impressions or more isn't compared with itself. For ${nameOf(first)} that leaves ${count(first.rest[0], "click")} in ${count(first.rest[1], "impression")} at position ${first.at}, so the estimate can differ from the click rates below.` : ""}` : none.length ? el("span", {}, `No ${what} met the shortlist criteria. `, el("a", { href: "#no-clicks" }, `View ${amount(none.length)} with impressions and no clicks`), `. One of those is only on the shortlist when your click rate would have brought 3 clicks or more.`) : `No ${what} met the shortlist criteria.` }));
      try {
        const curve = M.curve(main.rows, test), at = [...Array(20)].map((_one, n) => curve.find((row) => row.position === n + 1) || null);
        parts.push(lines(`${whose} click rate by position`, [{ name: "your own", values: at.map((row) => row && row.ctr), kind: "thin" }, { name: "smoothed", values: at.map((row) => row && row.curve), kind: "thick" }], { days: at.map((_one, n) => String(n + 1)), format: (value) => percent(value, 0), across: "position" }));
        parts.push(table("Click rate by position", ["position", many, "impressions", "clicks", "CTR", "smoothed"], curve.map((row) => [row.position, row.searches, whole(row.impressions), whole(row.clicks), percent(row.ctr), percent(row.curve)]), { most: 20, key: [0, 1, 4] }));
      } catch (error) { parts.push(el("h3", {}, `${whose} click rate by position`), el("p", {}, error.message)); }
      try {
        const near = M.striking(main.rows, test);
        parts.push(table("Just off page one", [what, "clicks", "impressions", "position", "extra clicks near position 8"], near.rows.map((row) => [called(nameOf(row)), whole(row.clicks), whole(row.impressions), tenth(row.position), `about ${whole(row.extra)}`]), { key: [0, 3, 4], note: `At an average position from 10 to 20, with 100 impressions or more. ${whose} ${many} at positions 7 to 9 have a click rate of ${percent(near.rate)}.` }));
      } catch (error) { parts.push(el("h3", {}, "Just off page one"), el("p", {}, error.message)); }
      parts.push(table("No clicks", [what, "impressions", "position", "clicks to expect", "flag"], none.map((row) => [called(nameOf(row)), whole(row.impressions), tenth(row.position), row.expected === null ? "insufficient data" : tenth(row.expected), row.odd ? "unusual" : row.expected === null ? "can't tell" : "not unusual"]), { id: "no-clicks", key: [0, 1, 4], name: `${many} with no clicks`, note: none.length ? `Unusual means ${sample ? "the example's" : "your"} click rate would have brought 3 or more. The others may just have had too few impressions or a low position. Insufficient data means your file has too little near that position to say, or the position is past 20.${left}` : empty }));
      return parts;
    };
    waits(brand.input, out, show);
    const mine = source("Your export from Search Console, as a ZIP or CSV", (files, made) => { now = files; sample = made; show(); }, "queries", brand.input), old = source("The earlier export", (files) => { earlier = files; show(); });
    const panel = el("details", {}, el("summary", {}, "Add an earlier period from another file"), old);
    root.append(mine, brand.view, panel, using, which, out.fold, out);
  },

  curve(root) {
    const out = place(), brand = brandBox(), at = box("Position", { type: "number", min: 1, max: 20, step: 0.1, value: 5 }), shown = box("Impressions", { type: "number", min: 1, value: 1000 });
    let files = [], sample = false;
    const clear = () => { brand.input.value = ""; show(); brand.input.focus?.(); };
    const show = () => into(out, () => {
      const { rows, unnamed: none, positions } = best(files, "query");
      if (!positions) return [el("p", { class: "note" }, NO_POSITION)];
      const mark = branded(rows, brandOf(brand.input), clear);
      if (mark.all) return [mark.note];
      const curve = M.curve(rows, brandOf(brand.input)), cells = new Map(curve.map((row) => [row.position, [row.clicks, row.impressions, (row.position - 1) * row.impressions]])), line = new Map(curve.map((row) => [row.position, row.curve]));
      let answer = null, from = null;
      try {
        const asked = M.amount(at.input.value, "Position", { whole: false, least: 1, most: 20 }), times = M.amount(shown.input.value, "Impressions", { least: 1 }), near = curve.some((row) => Math.abs(row.position - asked) <= 1);
        answer = "You have no searches near that position, so it can't be told.";
        if (near) { const used = M.behind(curve, asked), all = curve.reduce((sum, row) => sum + row.searches, 0), where = used.first === used.last ? `position ${used.first}` : `positions ${used.first} to ${used.last}`, own = Math.floor(asked + 0.5) >= used.first && Math.floor(asked + 0.5) <= used.last;
          answer = `${whole(M.expectedRate(cells, line, asked) * times)} clicks at ${sample ? "the example's" : "your own"} click rate of ${percent(M.expectedRate(cells, line, asked))}${own ? "" : `, taken from ${where}`}`;
          from = `The rate comes from ${count(used.searches, "search", "searches")} at ${where}, out of ${whole(all)} with 10 impressions or more and a position up to 20.`; }
      } catch (error) { answer = error.message; }
      return [unnamed(none, "search"), mark.note, el("p", { class: "tool-answer" }, answer), from && el("p", {}, from),
        table(`${sample ? "Example" : "Your"} click rate by position`, ["position", "searches", "impressions", "CTR", "smoothed"], curve.map((row) => [row.position, row.searches, whole(row.impressions), percent(row.ctr), percent(row.curve)]), { most: 20, key: [0, 1, 3] })];
    }, files, sample);
    [brand, at, shown].forEach((one) => one.input.addEventListener("input", show));
    root.append(source("Queries.csv from your export", (some, made) => { files = some; sample = made; show(); }, "queries", brand.input, [at, shown]), el("div", { class: "filters" }, at.view, shown.view), brand.view, out.fold, out);
  },

  scenario(root) {
    const out = place(), boxes = [box("Impressions", { type: "number", min: 1, value: 10000 }), box("Clicks now", { type: "number", min: 0, value: 150 }), box("Low CTR, %", { type: "number", min: 0, max: 100, step: 0.1, value: 2 }), box("High CTR, %", { type: "number", min: 0, max: 100, step: 0.1, value: 4 })];
    const show = () => into(out, () => {
      const [impressions, clicks, low, high] = [["Impressions", { least: 1 }], ["Clicks now"], ["Low CTR", { whole: false, most: 100 }], ["High CTR", { whole: false, most: 100 }]].map(([name, rules], n) => M.amount(boxes[n].input.value, name, rules)), got = M.scenario({ impressions, clicks, low: low / 100, high: high / 100 });
      const [least, most] = [got.low, got.high].map((change) => M.estimate(clicks, change));
      return [el("p", { class: "tool-answer" }, least.total === most.total ? `${whole(least.total)} projected clicks (${signed(least.change)})` : `${signed(least.change)} to ${signed(most.change)} clicks, so ${whole(least.total)} to ${whole(most.total)} in total`), el("p", {}, `You have ${count(clicks, "click")} now, a click rate of ${percent(got.now, 2)}. The impressions stay at ${whole(impressions)}.`)];
    });
    boxes.forEach((one) => one.input.addEventListener("input", show));
    root.append(el("div", { class: "filters" }, boxes.map((one) => one.view)), out);
    show();
  },

  brand(root) {
    const out = place(), brand = box("Your brand", { placeholder: "acme|acme shop" }, "Matches parts of words. For example, pine also matches pineapple. Separate spellings with a vertical bar.");
    let files = [], sample = false;
    const show = () => into(out, () => {
      const test = brandOf(brand.input);
      if (!test) return [el("p", {}, "Fill in your brand.")];
      const { rows, unnamed: none } = best(files, "query"), got = M.brandShare(rows, test), all = got.brand.clicks + got.other.clicks, shown = got.brand.impressions + got.other.impressions, part = (some, every) => (every ? percent(some / every) : { text: "", view: () => "\u2014" }), line = (name, one) => [name, whole(one.searches), whole(one.clicks), part(one.clicks, all), whole(one.impressions), part(one.impressions, shown)];
      return [unnamed(none, "search"), el("p", { class: "tool-answer" }, all ? `${percent(got.brand.clicks / all)} of the clicks in this file are from brand searches` : "There are no clicks in this file"), table("Brand and non-brand", ["group", "searches", "clicks", "share of clicks", "impressions", "share of impressions"], [line("brand", got.brand), line("non-brand", got.other)], { key: [0, 3, 5] }),
        table("Counted as brand", ["search", "clicks"], rows.filter((row) => test.test(row.query)).sort((a, b) => b.clicks - a.clicks).map((row) => [row.query, whole(row.clicks)]), { most: 10, note: "Check these for other words that have your brand in them." }), el("p", {}, "It only counts the searches in the file. The ones Google doesn't name could be either.")];
    }, files, sample);
    brand.input.addEventListener("input", show);
    root.append(source("Queries.csv from your export", (some, made) => { files = some; sample = made; show(); }, "queries", brand.input), brand.view, out.fold, out);
  },

  regex(root) {
    const out = place(), words = box("Words to match, one on each line", { rows: 4 }), entire = el("input", { type: "checkbox", checked: true }), tests = box("Searches to try it on, one on each line", { rows: 4 });
    const show = () => into(out, () => {
      if (!words.input.value.trim()) return [];
      const text = M.writeRegex(words.input.value.split("\n"), entire.checked), test = M.toRegex(text), tried = tests.input.value.split("\n").map((one) => one.trim()).filter(Boolean);
      return [el("p", {}, `Choose Custom (regex) in the query filter of Search Console and paste this. It has ${text.length} of the 4,096 characters you can use.`), copyOf(text), tried.length ? table("Your searches", ["search", "result"], tried.map((one) => [one, test.test(one) ? "matches" : "doesn't match"]), { most: 100 }) : null];
    });
    [words, tests].forEach((one) => one.input.addEventListener("input", show)); entire.addEventListener("change", show);
    root.append(words.view, el("label", { class: "tool-check" }, entire, " Whole words only, so tent doesn't match content"), tests.view, out.fold, out);
  },

  group(root) {
    const out = place(), paste = box("Searches, one on each line", { rows: 4 });
    let files = [], sample = false, mode = "file";
    // The file and the typed searches are kept apart, so the figures of a file never stand next to somebody's own list.
    const show = () => into(out, () => {
      const typed = mode === "text", file = !typed && files.length ? best(files, "query") : null, rows = typed ? paste.input.value.split("\n").map((one) => one.trim()).filter(Boolean).map((query) => ({ query, clicks: 0, impressions: 0 })) : file ? file.rows : [];
      if (!rows.length) return [];
      const groups = M.group(rows);
      const shared = groups.filter((one) => one.group !== "(no shared word)").length, each = groups.reduce((sum, one) => sum + one.searches, 0);
      const from = typed ? `${count(each, "typed search", "typed searches")}${each < rows.length ? ` on ${whole(rows.length)} lines` : ""}` : count(each, "search", "searches");
      out.tell = `${shared ? count(shared, "group") : "No groups"} from ${from}.`;
      return [unnamed(file?.unnamed, "search"), table("Groups", ["group", "searches", ...(typed ? [] : ["clicks", "impressions"]), "for example"], groups.map((one) => [one.group, whole(one.searches), ...(typed ? [] : [whole(one.clicks), whole(one.impressions)]), one.examples.join(", ")]), { key: typed ? null : [0, 1, 2], note: `From ${from}${typed ? "" : " in the file"}.${typed && each < rows.length ? " A line that's there twice counts once." : ""} Each query goes under its most common shared word. A group needs three queries.` }),
        el("details", {}, el("summary", {}, "How the groups are made"), el("p", {}, "Words are matched as they're written, so tent and tents are two words and tent and shelter have nothing in common. When two words are equally common, the first one in the alphabet is used. Words such as the, for and best don't count."))];
    }, null, sample && mode === "file");
    paste.input.addEventListener("input", show);
    const from = source("Queries.csv from your export", (some, made) => { files = some; sample = made; show(); }, "queries"), swap = (to) => { mode = to; from.hidden = to !== "file"; paste.view.hidden = to !== "text"; };
    const which = choice("Where the searches come from", [["From a file", "file"], ["Type them in", "text"]], (to) => { swap(to); show(); });
    which.pick("file"); swap("file");
    root.append(which, from, paste.view, out.fold, out);
  },

  significance(root) {
    const out = place(), length = box("Days in each period", { type: "number", min: 7, max: 364, value: 28 }, "Use a multiple of 7."), used = el("p", { class: "tool-used" });
    let files = [], sample = false;
    const show = () => { used.textContent = ""; into(out, make, files, sample); };
    const make = () => {
      const asked = M.amount(length.input.value, "Days in each period"), got = M.drop(best(files, "date"), asked);
      used.textContent = M.daysNote(got, asked);
      const line = (name, one) => [name, tenth(one.before), tenth(one.now), signed(one.change, tenth), one.verdict];
      return [compared(got), coverage(got), el("p", { class: "tool-answer" }, `The change in clicks ${says(got.verdict)}`), table("A day on average", ["what", "before", "now", "change", "result"], [line("clicks", got), line("impressions", got.impressionsTest)], { name: "daily averages", key: [0, 3, 4] }), methods(got)];
    };
    waits(length.input, out, show);
    root.append(source("Chart.csv or Dates.csv from your export", (some, made) => { files = some; sample = made; show(); }, "dates", null, [length]), length.view, used, out.fold, out);
  },

  drop(root) {
    const out = place(), length = box("Days in each period", { type: "number", min: 7, max: 364, value: 28 }, "Use a multiple of 7."), used = el("p", { class: "tool-used" });
    let files = [], sample = false;
    const show = () => { used.textContent = ""; into(out, make, files, sample); };
    const make = () => {
      const asked = M.amount(length.input.value, "Days in each period"), got = M.drop(best(files, "date"), asked), [before, now] = got.rows, shown = got.paired ? now : [...before, ...now], since = shown[0].date, late = UPDATES.filter((one) => one.start <= got.to && (one.end || "9999") >= since);
      used.textContent = M.daysNote(got, asked);
      // With two periods in one file the earlier dates aren't known, so its days are drawn under the later ones they're next to in the file.
      const day = (iso) => M.iso(Date.parse(`${iso}T00:00:00Z`) - got.gap * 86400000), was = new Map(before.map((row) => [row.date, row.clicks]));
      const dates = M.calendar(shown), later = new Map(now.map((row) => [row.date, row.clicks]));
      const chart = got.paired ? lines("Clicks by day", [{ name: "earlier", values: dates.map((date) => was.get(day(date)) ?? null), kind: "dash", none: "no data" }, { name: "later", values: dates.map((date) => later.get(date) ?? null), kind: "thick", none: "no data" }], { days: dates, bands: UPDATES })
        : byDay("Clicks by day", shown, M.daily(best(files, "date")));
      const parts = [compared(got), coverage(got), el("p", { class: "tool-answer" }, `${signed(got.change, tenth)} clicks a day, from ${tenth(got.clicks[0])} to ${tenth(got.clicks[1])}`),
        el("p", {}, `${signed(got.fromImpressions, tenth)} comes from impressions and ${signed(got.fromRate, tenth)} from click rate. The change ${says(got.verdict)}.`),
        chart,
        el("h3", {}, "Google updates in these dates"), late.length ? el("ul", {}, late.map((one) => el("li", {}, `${one.name}: ${one.start} to ${one.end || "ongoing"}`))) : null,
        el("p", {}, `${late.length ? "That's timing and doesn't show a cause." : `No Google update on the list is in ${got.paired ? "the later dates" : "these dates"}.`} ${listed()}.`),
        methods(got)];
      const both = files.filter((one) => one.table.periods === 2 && !one.table.parts.includes("date"));
      for (const { table: some } of both.filter((one) => ["query", "page", "device", "country"].some((part) => one.table.parts.includes(part)) && M.unnamed(one.table.rows, [one.table.parts[0]]).rows < one.table.rows.length)) { const part = some.parts[0], { rows } = M.pick([{ table: some }], part), moved = M.moved(rows); const called = paths(rows.map((row) => row[part])); parts.push(table(`Lost most by ${part}`, [part, "before", "now", "change"], moved.lost.map((row) => [called(row[part]), whole(row.before.clicks), whole(row.clicks), signed(row.change)]), { most: 10, key: [0, 2, 3], note: got.paired ? null : "This compares the two periods you chose in Search Console, and they can be other dates than the ones above." })); }
      parts.push(limits(both.length ? null : "Which pages or searches it comes from. Compare the two periods in Search Console, export that and choose the ZIP.", "The cause. It could also be the season, a change on your site or tracking of robots by Google.", got.held < 380 ? "Whether it happens every year. That takes the same weeks of last year." : null));
      return parts;
    };
    waits(length.input, out, show);
    root.append(source("Your export, with Chart.csv or Dates.csv in it", (some, made) => { files = some; sample = made; show(); }, "dates", null, [length]), length.view, used, out.fold, out);
  },

  updates(root) {
    const out = place();
    root.append(source("Chart.csv or Dates.csv from your export", (files, made) => into(out, () => {
      const days = M.daily(best(files, "date")), near = (from, to) => days.filter((row) => row.date >= from && row.date <= to), day = (iso, move) => M.iso(Date.parse(`${iso}T00:00:00Z`) + move * 86400000), mean = (rows) => (rows.length ? rows.reduce((sum, row) => sum + row.clicks, 0) / rows.length : null);
      const chart = byDay("Clicks by day, with Google updates along the top", days);
      const rows = UPDATES.filter((one) => one.start <= days.at(-1).date && (one.end || "9999") >= days[0].date).map((one) => {
        const held = days.some((row) => row.date >= one.start && row.date <= (one.end || "9999"));             // the file can miss every day of it, and then there's nothing to mark
        const before = near(day(one.start, -14), day(one.start, -1)), end = one.end || days.at(-1).date, after = near(day(end, 1), day(end, 14)), other = UPDATES.some((two) => two !== one && two.start <= day(end, 14) && (two.end || "9999") >= day(one.start, -14)), full = before.length === 14 && after.length === 14;
        return [!held ? `${one.name} (${one.start}, no data on its days)` : { text: one.name, view: () => el("button", { type: "button", class: "tool-link", onclick: () => chart.mark(one) }, one.name, el("small", {}, one.start)) }, one.start, one.end || "ongoing", before.length === 14 ? tenth(mean(before)) : "not enough days", after.length === 14 ? tenth(mean(after)) : "not enough days", full ? signed(mean(after) - mean(before), tenth) : "can't tell", other ? "another update is close, so they can't be told apart" : "no other update close"];
      });
      out.tell = `${count(rows.length, "Google update")} in these dates.`;
      return [chart, table("Each update", ["update", "from", "to", "clicks a day, 14 days before", "clicks a day, 14 days after", "change", "other updates"], rows, { key: [0, 5, 6], note: `Choose an update to mark its dates on the chart. Dates show overlap. Check affected pages and queries before attributing the change to an update. ${listed()}.` }), limits("Which pages an update touched. That takes a file with pages and dates.")];
    }, files, made), "dates"), out.fold, out);
  },

  competing(root) {
    const out = place();
    root.append(source("A file with the query and the page on each row", (files, made) => into(out, () => {
      const file = files.find((one) => one.table.parts.includes("query") && one.table.parts.includes("page")) || files[0], got = M.competing(file.table);
      const called = paths(got.flatMap((one) => one.pages.map((page) => page.page))), share = (page) => percent(page.share, 0), at = (page) => (page.position === null ? "" : tenth(page.position));
      const split = (pages) => ({ text: pages.map((page) => `${page.page} (${share(page)}${at(page) && `, ${at(page)}`})`).join("  "), view: () => el("ul", { class: "tool-split" }, pages.map((page) => { const cell = called(page.page); return el("li", {}, el("b", {}, share(page)), el("div", {}, cell.view ? cell.view() : cell, at(page) && el("small", {}, `position ${at(page)}`))); })) });
      out.tell = `${count(got.length, "search", "searches")} to review.`;
      const placed = got.some((one) => one.pages.some((page) => page.position !== null));
      return [unnamed(M.unnamed(file.table.rows, ["query", "page"]), "search or page"), table("Searches to review", ["search", `pages, with their share of the impressions${placed ? " and average position" : ""}`, "impressions", "clicks"], got.map((one) => [one.query, split(one.pages), whole(one.impressions), whole(one.clicks)]), { key: [0, 1], note: got.length ? "Queries with at least 100 impressions and two pages with at least 10% each. Two pages in the results don't prove any harm." : "No search with 100 impressions shows two pages that each have 10% or more of them." }),
        limits("Whether Google keeps swapping them. That takes dates too.", cutNote([file.table]))];
    }, files, made), "competing"), out.fold, out);
  },

  decay(root) {
    const out = place();
    root.append(source("A file with the page and the date on each row", (files, made) => into(out, () => {
      const file = files.find((one) => one.table.parts.includes("page") && one.table.parts.includes("date")) || files[0], got = M.decay(file.table), called = paths(got.rows.map((row) => row.page)), line = (row) => [called(row.page), `${row.peak[0]} to ${row.peak[1]}`, tenth(row.before), tenth(row.now), percent(row.change, 0).replace("-", "\u2212"), row.ago === null ? "no data" : tenth(row.ago), row.seasonal ? "probably seasonal" : "fading"];
      out.tell = `${count(got.rows.length, "page")} below ${got.rows.length === 1 ? "its" : "their"} peak.`;
      return [got.days < 84 ? el("p", { class: "note" }, `${got.days} of 84 days available in the latest three four-week blocks.`) : null,
        got.thin.length ? el("p", { class: "note" }, `${got.thin.map((one) => `${one.from} to ${one.to} has data on ${one.days} of its 28 days`).join(", and ")}. A block needs 14, so a peak in or across ${got.thin.length === 1 ? "that one" : "those"} isn't seen.`) : null, unnamed(got.unnamed, "page"), got.rows.length ? null : el("p", { class: "tool-answer" }, "No page is far enough below its peak to list."), table("Pages below their peak", ["page", "peak", "clicks a day at the peak", `clicks a day from ${got.latest[0]} to ${got.latest[1]}`, "change", "clicks a day in the same weeks a year before", "status"], got.rows.map(line), { key: [0, 4, 6], note: `The best three four-week blocks in a row of each page against the latest three, ${got.latest[0]} to ${got.latest[1]}. It lists pages with 30 clicks or more at their peak that are down 30% or more and below the peak in each of the latest three blocks.` }),
        limits(got.year ? null : "Whether a page is only out of season. The file doesn't have the same weeks of last year.", "Why. It could be a lower position, fewer searches or a lower click rate.")];
    }, files, made), "decay"), out.fold, out);
  },

  seasons(root) {
    const out = place(), names = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    root.append(source("A file with two full years of dates", (files, made) => into(out, () => {
      const got = M.seasons(best(files, "date"));
      const some = got.rows.some((row) => row.levels.some((value) => value !== null)), year = el("p", {}, `The two years are ${got.years.slice(-2).join(" and ")}.`);
      if (!some) return [el("p", { class: "tool-answer" }, got.reason), year];
      return [el("p", { class: "tool-answer" }, got.reason), got.seasonal ? el("p", {}, "Repeated campaigns can produce this too.") : null, got.years.length > 2 ? year : null,
        lines("Clicks a day against the average of that year", got.rows[0].levels.map((_one, n, all) => ({ name: got.years[n], values: got.rows.map((row) => row.levels[n]), kind: n === all.length - 1 ? "thick" : n === all.length - 2 ? "thin" : "dash" })), { days: names.map((name) => name.slice(0, 3)), format: (value) => percent(value, 0), across: "month" }),
        table("Each month", ["month", ...got.years], got.rows.map((row) => [names[Number(row.month) - 1], ...row.levels.map((value) => (value === null ? { text: "", view: () => "no clicks to compare" } : percent(value, 0)))]), { most: 12, note: "100% = that year's average daily clicks across the 12 monthly averages." }), limits("Whether it's the season or something you do at the same time every year.", "The next year. Two years can agree by luck. Steady growth or decline is taken out before the years are compared.")];
    }, files, made), "seasons"), out.fold, out);
  },

  migration(root) {
    const out = place(), days = [box("Days in the earlier file", { type: "number", min: 1, value: 28 }), box("Days in the later file", { type: "number", min: 1, value: 28 })], moves = box("Old and new addresses, with a comma between them", { rows: 4, placeholder: "https://www.example.com/old/,https://www.example.com/new/" }), files = [[], []];
    const boxes = [...days, moves];
    let sample = false, typed = [], filled = [];              // what was in the boxes before the example, and what the example put there
    const show = () => into(out, () => {
      if (!files[0].length || !files[1].length || !moves.input.value.trim()) return [];
      const { list, left } = M.movesOf(moves.input.value), [before, after] = files.map((some) => best(some, "page")), got = M.migration(before, after, list, days.map((one, n) => M.amount(one.input.value, `Days in the ${n ? "later" : "earlier"} file`, { least: 1 })));
      // More than all of it means that the addresses get more than both of them had together, and 180% kept is hard to read.
      const more = (value) => `${value.toFixed(1)}\u00d7 the previous daily clicks across both URLs`, big = [got.moved, got.kept].map((value) => value > 1 && percent(value, 0) !== "100%");
      const headline = () => (big[1] ? `${big[0] ? `The new address gets ${more(got.moved)}` : `${share(got.moved)} moved to the new address`}. Both addresses together get ${big[0] && got.left === 0 ? "the same" : more(got.kept)}` : `${share(got.moved)} moved to the new address and ${share(got.kept)} kept at both addresses`);
      const checks = (row) => [row.known ? "" : "no old address of it is in the earlier file, so check how it's written", row.seen ? "" : "not seen in search yet"].filter(Boolean).join("; "), cells = (row, show, part) => [row.from.join("  "), show(row.was), show(row.now), show(row.left), part(row.moved), part(row.kept), checks(row)], exact = (value) => Number(value.toFixed(6));
      const share = (value) => (value === null ? "" : percent(value, 0)), short = paths(got.rows.map((row) => row.to)), old = paths(got.missing.map((row) => row.page)), known = got.rows.filter((row) => row.known).length;
      // What to check stands under the address until all columns are there.
      const warned = (row) => { const cell = short(row.to); return checks(row) ? { text: row.to, view: () => el("div", {}, cell.view ? cell.view() : cell, el("small", { class: "tool-warn" }, checks(row))) } : cell; };
      return [left.length ? el("p", { class: "note" }, `${count(list.length, "line")} of your list ${list.length === 1 ? "is" : "are"} used and ${left.length} ${left.length === 1 ? "is" : "are"} left out, because both addresses have to start with https:// or http:// (row ${left.slice(0, 5).join(", ")}${left.length > 5 ? " and more" : ""}).`) : null,
        unnamed(before.unnamed, "page", " of the earlier file"), unnamed(after.unnamed, "page", " of the later file"),
        el("p", { class: "tool-answer" }, got.was ? headline() : known ? "The pages you moved had no clicks before" : "None of the old addresses is in the earlier file, so check how they're written"),
        !known ? null : el("p", {}, `The pages you moved had ${tenth(got.was)} clicks a day. The new addresses have ${tenth(got.now)} and the old ones still have ${tenth(got.left)}.`),
        known && known < got.rows.length ? el("p", { class: "note" }, `${count(got.rows.length - known, "new page")} of ${whole(got.rows.length)} ${got.rows.length - known === 1 ? "has" : "have"} no old address in the earlier file, so these figures don't have what ${got.rows.length - known === 1 ? "it" : "they"} had before.`) : null,
        table("Each new page", ["destination", "old pages", "clicks a day before", "clicks a day at the destination", "clicks a day still at the old pages", "moved", "kept", "to check"], got.rows.map((row) => [warned(row), ...cells(row, tenth, share)]),
          { key: [0, 5, 6], name: "new pages", file: "each-new-page", full: got.rows.map((row) => [row.to, ...cells(row, exact, (value) => (value === null ? "" : percent(value, 2)))]) }),
        table("Pages with clicks that are gone and aren't in your list", ["page", "clicks a day before"], got.missing.map((row) => [old(row.page), tenth(row.was)])), limits("Whether the redirects work. That takes a crawl.", "Whether the site as a whole fell in the same weeks. Look at that first.", cutNote(files.map((one) => one)))];
    }, null, sample);
    // Your own file doesn't go with the other half of the example, so that one goes back to what it was before.
    // A box you changed while the example was there stays with a new file, and the way back brings back what you had.
    const leave = (whole = false) => { sample = false; boxes.forEach((one, at) => { if (whole || one.input.value === filled[at]) one.input.value = typed[at]; }); };
    const take = (n) => (some, made) => {
      if (sample && !made) { leave(); both[1 - n].home(); }
      files[n] = some;
      back.hidden = !(sample && both.some((one) => one.held()));
      show();
    };
    const back = el("button", { type: "button", class: "small", onclick: () => { leave(true); both.forEach((one) => one.home()); first.focus?.(); } }, "Go back to your own files");
    back.hidden = true;
    boxes.forEach((one) => waits(one.input, out, show));
    const both = [source("Pages.csv from before the move", take(0)), source("Pages.csv from after the move", take(1))];
    const example = () => { if (!sample) typed = boxes.map((one) => one.input.value); sample = true; filled = ["28", "28", EXAMPLES.moves]; boxes.forEach((one, at) => { one.input.value = filled[at]; }); ["before", "after"].forEach((name, n) => both[n].read({ [`the example from ${name} the move`]: EXAMPLES[name] }, true)); };
    const first = el("button", { type: "button", class: "small", onclick: example }, "Try it with an example");
    root.append(...(EXAMPLES.moves ? [first, back] : []), ...both, el("div", { class: "filters" }, days.map((one) => one.view)), moves.view, out.fold, out);
  },
};

document.querySelectorAll("[data-tool]").forEach((root) => { root.replaceChildren(); TOOLS[root.dataset.tool](root); });
starting = false;

// On a page with several tools one is open at a time, so every one starts near the top. The address says which, and that keeps a link to a tool, a
// reload and Back working. Closing a tool only hides it: its file and its result stay. Without JavaScript everything is open.
const roots = [...document.querySelectorAll("[data-tool]")];
if (roots.length > 1) {
  const heads = [...document.querySelectorAll("main h2[id]")], parts = roots.map((root) => {
    const head = heads.filter((one) => one.compareDocumentPosition(root) & Node.DOCUMENT_POSITION_FOLLOWING).at(-1), body = el("div", { class: "tool-body" });
    while (head.nextSibling && !head.nextSibling.matches?.("h2, span[id]:empty")) body.append(head.nextSibling);
    const link = el("a", { href: `#${head.id}` }, ...head.childNodes);
    head.append(link); head.after(body); head.classList.add("tool-head");
    return { head, body, link };
  });
  // The headings open a tool too, so on a narrow screen the list of links is behind one button.
  const names = document.querySelectorAll(".tool-list a"), list = document.querySelector(".tool-list"), fold = (shut) => { list.classList.toggle("shut", shut); menu.setAttribute("aria-expanded", String(!shut)); }, menu = el("button", { type: "button", class: "tool-menu", onclick: () => fold(!list.classList.contains("shut")) }, "Choose a tool");
  if (list) { list.before(menu); fold(true); names.forEach((name) => name.addEventListener("click", () => fold(true))); }
  const open = (part) => {
    for (const one of parts) { one.body.hidden = one !== part; one.link.setAttribute("aria-expanded", String(one === part)); }
    names.forEach((name) => { if (name.hash === `#${part.head.id}`) name.setAttribute("aria-current", "true"); else name.removeAttribute("aria-current"); });
  };
  const go = (address) => {
    let id = address.split("#")[1] || "";
    try { id = decodeURIComponent(id); } catch { /* not an address of this page */ }
    const target = id ? document.getElementById(id) : null;
    let at = target;
    while (at?.matches("span[id]:empty")) at = at.nextElementSibling;          // the old name of a heading stands in front of it
    const part = target ? parts.find((one) => one.head.contains(at) || one.body.contains(at)) : id ? null : parts[0];
    if (!part) return false;                               // another heading of the page, and the tool that's open stays open
    open(part);
    if (target) target.scrollIntoView();
    return true;
  };
  if (!go(document.URL)) open(parts[0]);
  addEventListener("hashchange", (event) => go(event.newURL));
}
