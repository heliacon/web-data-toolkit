// The sums behind the tools on this website. Nothing here touches the page or the network, so it can be tested by itself.
// Where the toolkit has the same sum, tests/test_browser_tools.py checks that both give the same answer.
const Measure = (() => {
  const refuse = (text) => { throw new Error(text); };
  const total = (list, of = (one) => one) => list.reduce((sum, one) => sum + of(one), 0);
  const median = (list) => {
    const sorted = [...list].sort((a, b) => a - b), half = Math.floor(sorted.length / 2);
    return sorted.length % 2 ? sorted[half] : (sorted[half - 1] + sorted[half]) / 2;
  };
  const LONG = 200000;                                   // rows a file can have before a browser gets slow

  // ---- files

  const DAY = 86400000, at = (iso) => Date.parse(iso + "T00:00:00Z"), iso = (time) => new Date(time).toISOString().slice(0, 10);
  // 2026-02-30 has the shape of a date and isn't one: some browsers read it as 2 March and others don't read it.
  const isDay = (text) => /^\d{4}-\d\d-\d\d$/.test(text) && !Number.isNaN(at(text)) && iso(at(text)) === text;

  // Rows of cells. The file can use commas, semicolons or tabs, and a quoted cell can hold any of them and line breaks.
  const parseCsv = (text) => {
    const clean = text.replace(/^\ufeff/, ""), first = clean.split(/\r?\n/, 1)[0];
    const mark = [",", ";", "\t"].map((one) => [first.split(one).length, one]).sort((a, b) => b[0] - a[0])[0][1];
    const rows = [];
    let row = [], cell = "", quoted = false;
    for (let at = 0; at < clean.length; at += 1) {
      const letter = clean[at];
      if (quoted) {
        if (letter !== '"') cell += letter;
        else if (clean[at + 1] === '"') { cell += '"'; at += 1; } else quoted = false;
      } else if (letter === '"' && cell === "") quoted = true;
      else if (letter === mark) { row.push(cell); cell = ""; } else if (letter === "\n") {
        row.push(cell.replace(/\r$/, "")); rows.push(row); row = []; cell = "";
        if (rows.length > LONG) refuse(`This file has more than ${LONG.toLocaleString("en-GB")} rows, which is too many for a browser. Use the toolkit for it.`);
      } else cell += letter;
    }
    if (cell || row.length) { row.push(cell.replace(/\r$/, "")); rows.push(row); }
    // Empty rows go and the others keep their number, so a message names the row that a spreadsheet shows.
    rows.forEach((one, n) => { one.number = n + 1; });
    return rows.filter((one) => one.some((value) => value.trim()));
  };

  // 1,234 and 1 234 and 12.5% and 12,5% as numbers, or null. A dash or an empty cell isn't zero.
  const number = (text) => {
    const written = String(text ?? "").trim().replace(/\s*%$/, "%");
    if (/[\s'\u2019]/.test(written) && !/^[-\u2212]?\d{1,3}([\s'\u2019]\d{3})+([.,]\d+)?%?$/.test(written)) return null;      // a space only groups thousands, so 12 34 isn't a number
    let value = written.replace(/[\s'\u2019]/g, "").replace(/\u2212/g, "-");
    const percent = value.endsWith("%");
    if (percent) value = value.slice(0, -1);
    const comma = value.lastIndexOf(","), dot = value.lastIndexOf(".");
    // With both signs in it the last one is for decimals, and the other has to group by three: 1,234.00 and 1.234,00 are numbers and 12,34.00 isn't.
    if (comma >= 0 && dot >= 0) { if (!(comma > dot ? /^-?[1-9]\d{0,2}(\.\d{3})+,\d/ : /^-?[1-9]\d{0,2}(,\d{3})+\.\d/).test(value)) return null; value = comma > dot ? value.replace(/\./g, "").replace(",", ".") : value.replace(/,/g, ""); }
    else if (comma >= 0) value = !percent && /^-?[1-9]\d{0,2}(,\d{3})+$/.test(value) ? value.replace(/,/g, "") : value.replace(",", ".");
    if (!/^-?\d+(\.\d+)?(e[+-]?\d+)?$/i.test(value) || !Number.isFinite(Number(value))) return null;
    return percent ? Number(value) / 100 : Number(value);
  };

  // Clicks and impressions are whole, so in 1.000 the dot can only be for thousands. 5.0 is 5, as a spreadsheet can write it. 1.5 and 10% aren't counts.
  const wholeNumber = (text) => {
    const written = String(text ?? "").trim(), value = /%/.test(written) ? null : number(/^[1-9]\d{0,2}(\.\d{3})+$/.test(written) ? written.replace(/\./g, "") : written);
    return Number.isSafeInteger(value) && value >= 0 ? value : null;
  };
  // An average position is 1 or more, and 10% isn't one. No position is in the thousands, so in 3,125 the comma is for decimals.
  const spotOf = (text) => {
    const written = String(text ?? "").trim(), value = /%/.test(written) ? null : number(written.replace(/^(\d+),(\d{3})$/, "$1.$2"));
    return value >= 1 ? value : null;
  };
  // A number from a box on the page. An empty box isn't 0.
  const amount = (text, name, { whole = true, least = 0, most = Infinity } = {}) => {
    const written = String(text ?? "").trim(), value = Number(written);
    if (!written || !Number.isFinite(value)) refuse(`Fill in ${name} with a number.`);
    if (value < least || value > most) refuse(`${name} has to be ${most === Infinity ? `${least} or more` : `from ${least} to ${most}`}.`);
    if (whole && !Number.isInteger(value)) refuse(`${name} has to be a whole number.`);
    return value;
  };

  const blank = (text) => /^[-\u2013\u2014~]?$/.test(String(text ?? "").trim());

  const NAMES = {
    query: /^(top )?(quer(y|ies)|searche?s?|keywords?)$/, page: /^((top )?pages?|(landing )?page url|urls?|address)$/, date: /^(date|day|week|week start)$/, device: /^devices?$/, country: /^(country|countries)$/,
    clicks: /(^|\s)clicks$/, impressions: /(^|\s)impressions$/, ctr: /(^|\s)(ctr|site ctr|url ctr)$/, position: /(^|\s)((average |avg\.? )?position)$/,
  };
  const NUMBERS = ["clicks", "impressions", "ctr", "position"], PARTS = ["query", "page", "date", "device", "country"];

  // The dates in a heading, as {first, last, vague}, or null. order says how 3/4/26 is read. A bare year is vague: the month next to it can be in a language
  // that isn't read here, so it only counts when the two years differ. A period of several years means that the order was wrong.
  const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], MONTH = `(${MONTHS.join("|")})[a-z]*\\.?`;
  const DATES = new RegExp(`(\\d{4})[-/.](\\d{1,2})[-/.](\\d{1,2})|(\\d{1,2})[-/.](\\d{1,2})[-/.](\\d{4}|\\d{1,2})|\\b${MONTH} (\\d{1,2}),? (\\d{4})|(\\d{1,2}) ${MONTH},? (\\d{4})|\\b${MONTH} (\\d{4})|\\b(20\\d\\d)\\b`, "g");
  const datesIn = (label, order) => {
    const found = [...label.matchAll(DATES)].map((one) => {
      const parts = one[1] ? [one[1], one[2], one[3]] : one[4] ? (([year, month, day]) => [year.length === 2 ? `20${year}` : year, month, day])(order === "year" ? [one[4], one[5], one[6]] : order === "month" ? [one[6], one[4], one[5]] : [one[6], one[5], one[4]]) : one[7] ? [one[9], MONTHS.indexOf(one[7]) + 1, one[8]] : one[10] ? [one[12], MONTHS.indexOf(one[11]) + 1, one[10]] : one[13] ? [one[14], MONTHS.indexOf(one[13]) + 1, 1] : [one[15], 1, 1];
      const text = parts.map((part) => String(part).padStart(2, "0")).join("-");
      return isDay(text) ? at(text) : null;
    });
    const vague = [...label.matchAll(DATES)].some((one) => one[15]);
    return found.length && !found.includes(null) && found.every((one, n) => !n || one >= found[n - 1]) && (vague || found.at(-1) - found[0] < 800 * DAY) ? { first: found[0], last: found.at(-1), vague } : null;
  };
  // Which of two period names is the later one: {later: 0 or 1, unsure}, or null when they don't say.
  const EARLIER = /\b(previous|prev|prior|preceding|before|earlier|old|comparison|compared?|baseline|last year|years? ago|same period)\b/, LATER = /\b(current|this|now|latest|later|recent|new|after)\b/;
  const laterOf = (labels) => {
    if (labels[0] === labels[1]) return null;
    for (const [words, is] of [[EARLIER, 1], [LATER, 0]]) { const has = labels.map((one) => words.test(one)); if (has[0] !== has[1]) return { later: has[0] ? is : 1 - is, unsure: false }; }
    const year = (one) => iso(one.last).slice(0, 4);
    const read = ["month", "day", "year"].map((order) => labels.map((one) => datesIn(one, order))).filter(([a, b]) => a && b && !((a.vague || b.vague) && year(a) === year(b))).map(([a, b]) => a.last - b.last || a.first - b.first).filter(Boolean);
    if (!read.length) return null;
    // Dates that can be read both ways: Search Console writes the later period first.
    return read.every((one) => one > 0) ? { later: 0, unsure: false } : read.every((one) => one < 0) ? { later: 1, unsure: false } : { later: 0, unsure: true };
  };

  // What a table holds: {parts, periods, rows}. A row has clicks, impressions, position and, when the export compares two periods, before.
  const readTable = (cells) => {
    if (cells.length < 2) refuse("This file has no rows. Export it again from Search Console with some dates that have data.");
    const heads = cells[0].map((head) => head.trim().toLowerCase().replace(/_/g, " ").replace("data date", "date")), at = {};
    let guess = false, names = null, unsure = false;
    for (const [name, shape] of Object.entries(NAMES)) heads.forEach((head, place) => { if (shape.test(head)) (at[name] ??= []).push(place); });
    if (!at.clicks || !at.impressions) {
      // An export in another language has the same five columns in the same order, and only the CTR has a percent sign.
      // A comparison has two of each, side by side.
      const first = cells.slice(1, 6), rate = (row, column) => /%$/.test((row[column] || "").trim()) || blank(row[column]);
      const one = heads.length === 5 && first.every((row) => /%$/.test((row[3] || "").trim()) && number(row[1]) !== null && number(row[2]) !== null);
      const two = heads.length === 9 && first.every((row) => rate(row, 5) && rate(row, 6)) && first.some((row) => /%$/.test(row[5].trim())), plain = one || two;
      if (!plain) refuse(`This isn't a Search Console export: it needs columns for clicks and impressions, and it has ${heads.slice(0, 8).join(", ")}.`);
      // Search Console writes searches in small letters, and devices and countries with a capital.
      const value = cells[1][0], named = cells.slice(1).filter((row) => row[0] !== row[0].toLowerCase()).length > (cells.length - 1) / 2;
      const part = /^\d{4}-\d\d-\d\d/.test(value) ? "date" : /^https?:/.test(value) ? "page" : named ? "other" : "query";
      Object.assign(at, two ? { clicks: [1, 2], impressions: [3, 4], ctr: [5, 6], position: [7, 8] } : { clicks: [1], impressions: [2], ctr: [3], position: [4] }, { [part]: [0] });
      guess = part === "query";
      if (two) {
        // The words can't be read and dates and years can. Without them the order of Search Console is all there is.
        const read = [1, 3, 5, 7].map((place) => laterOf([heads[place], heads[place + 1]])).filter(Boolean), own = (one, other) => one.split(" ").filter((word) => /\d/.test(word) || !/\p{L}/u.test(word) || !other.split(" ").includes(word)).join(" ");
        if (read.length && (read.length < 4 || read.some((one) => one.later !== read[0].later))) refuse("The headings of this file don't name the same two periods for every number, so I can't tell which column is for the later one.");
        names = read.length ? [own(heads[1], heads[2]), own(heads[2], heads[1])] : ["", ""];
        unsure = !read.length || read[0].unsure;
        if (read[0]?.later) { names.reverse(); for (const name of NUMBERS) at[name].reverse(); }
      }
    }
    // A day's name or the number of a week next to the date isn't a second date.
    if (at.date?.length > 1) { const dated = at.date.filter((place) => cells.slice(1, 6).some((row) => isDay((row[place] || "").trim().slice(0, 10)))); if (dated.length === 1) at.date = dated; }
    // The bulk export has the sum of the positions, counted from 0.
    const summed = at.position?.length === 1 && /^sum (top )?position$/.test(heads[at.position[0]]);
    // Two columns for the same thing: taking the first would give the clicks to whichever one happens to be on the left.
    for (const [name, word] of Object.entries({ query: "the search", page: "the page", date: "the date", device: "the device", country: "the country" })) if (at[name]?.length > 1) refuse(`This file has ${at[name].length} columns for ${word}: ${at[name].map((place) => `column ${place + 1} (${cells[0][place].trim()})`).join(" and ")}. Which one do you want to keep? Take the other out and try again.`);
    if (at.clicks.length === 1 && at.position?.length > 1) refuse(`This file has ${at.position.length} columns for the position and only one for clicks: ${at.position.map((place) => `column ${place + 1} (${cells[0][place].trim()})`).join(" and ")}. Keep the one that goes with the clicks.`);
    const periods = at.clicks.length > 1 ? 2 : 1;
    if (at.clicks.length > 2) refuse("This file has more than two columns of clicks, so I can't tell which periods they are.");
    if (at.clicks.length !== at.impressions.length) refuse("This file has two periods for clicks or for impressions and only one for the other. Export both for the two periods.");
    if (periods === 2 && !names) {
      // The heading says which period a column is for, and its place doesn't. Every number has to name the same two periods.
      const label = (name, place) => heads[place].replace(NAMES[name], "").replace(/[\s:(-]+$/, "").trim(), two = at.clicks.map((place) => label("clicks", place)), found = laterOf(two);
      const say = (name) => refuse(`I can't tell which column of ${name} is for the later period. The headings have to name the same two periods for every number, such as Current clicks, Previous clicks, Current impressions, Previous impressions.`);
      if (!found) say("clicks");
      names = found.later ? [two[1], two[0]] : two;
      unsure = found.unsure;
      for (const name of ["clicks", "impressions", "position"]) {
        if (!at[name]) continue;
        const places = names.map((one) => at[name].filter((place) => label(name, place) === one));
        if (at[name].length !== 2 || places.some((one) => one.length !== 1)) say(name);
        at[name] = places.map((one) => one[0]);
      }
    }
    const parts = PARTS.filter((name) => at[name]);
    const take = (row, turn) => {
      const got = Object.fromEntries(NUMBERS.map((name) => [name, at[name] && at[name][turn] !== undefined ? (name === "clicks" || name === "impressions" ? wholeNumber : name === "position" ? spotOf : number)(row[at[name][turn]]) : null]));
      // In a comparison two empty cells or dashes mean that it wasn't shown in that period.
      if (periods === 2 && ["clicks", "impressions"].every((name) => blank(row[at[name][turn]]))) return { clicks: 0, impressions: 0, position: null, empty: true };
      if (summed) { const sum = blank(row[at.position[0]]) ? null : number(row[at.position[0]]); got.position = sum !== null && sum >= 0 && got.impressions ? sum / got.impressions + 1 : null; }
      return { clicks: got.clicks, impressions: got.impressions, position: got.impressions ? got.position : null };
    };
    // Why a row can't be used and the cell it's about, or nothing. Both periods get the same check.
    const wrong = (one, turn, row) => {
      const bad = ["clicks", "impressions"].find((name) => one[name] === null);
      if (bad) return ["a number that can't be read", `${cells[0][at[bad][turn]].trim()} is ${(row[at[bad][turn]] || "").trim() || "empty"}`];
      return one.impressions < one.clicks ? ["more clicks than impressions", `${one.clicks} clicks and ${one.impressions} impressions`] : null;
    };
    // A position that's there and can't be right is taken as unknown. The clicks of its row are still good.
    const unplaced = { rows: 0, first: null }, rows = [], left = new Map();
    for (const [n, row] of cells.slice(1).entries()) {
      const place = row.number ?? n + 2;
      const sides = Array.from({ length: periods }, (_one, turn) => take(row, turn));
      const called = Object.fromEntries(parts.map((part) => [part, (row[at[part][0]] || "").trim()]));
      if (called.date) called.date = called.date.slice(0, 10);
      const name = (row[at[parts[0]]?.[0]] || "").trim(), bad = called.date !== undefined && !isDay(called.date) ? ["a date that can't be read"] : sides.map((one, turn) => wrong(one, turn, row)).find(Boolean);
      // The headings are row 1, as in a spreadsheet.
      if (bad) { const [why, cell] = bad, old = left.get(why) || { why, rows: 0, first: cell ? `${name ? `${name}, ` : ""}row ${place}: ${cell}` : name }; old.rows += 1; left.set(why, old); continue; }
      const off = sides.findIndex((one, turn) => at.position && one.impressions && one.position === null && !blank(row[at.position[turn]]));
      if (off >= 0) { unplaced.rows += 1; unplaced.first ??= `${name ? `${name}, ` : ""}row ${place}: ${cells[0][at.position[off]].trim()} is ${row[at.position[off]].trim()}`; }
      rows.push({ ...called, ...sides[0], ...(periods === 2 ? { before: sides[1] } : {}) });
    }
    if (!rows.length) refuse(`None of the ${cells.length - 1} rows could be used. ${[...left.values()].map((one) => `${one.rows} with ${one.why}${one.first ? `, such as ${one.first}` : ""}`).join("; ")}. Dates have to look like 2026-11-30, and clicks and impressions are whole numbers.`);
    return { parts, periods, names, unsure, positions: Boolean(at.position && cells.slice(1).some((row) => at.position.some((one) => !blank(row[one])))), unplaced, rows, skipped: total([...left.values()], (one) => one.rows), left: [...left.values()], guess, cut: rows.length >= 1000 && rows.length % 1000 === 0 };
  };

  // Clicks and impressions can be on rows without a search or a page, such as the searches Google doesn't name. They aren't one search or one page together.
  const nameless = (row, parts) => parts.some((part) => blank(part === "page" ? String(row.page ?? "").split("#")[0] : row[part]));
  const unnamed = (rows, parts) => { const some = rows.filter((row) => nameless(row, parts)); return { rows: some.length, clicks: total(some, (row) => row.clicks), impressions: total(some, (row) => row.impressions || 0) }; };
  // One row for each search or page. A file with dates or devices in it has several.
  const sumBy = (rows, part) => {
    const groups = new Map();
    for (const row of rows) { const some = groups.get(row[part]); if (some) some.push(row); else groups.set(row[part], [row]); }
    if (groups.size === rows.length) return rows;
    // The position only comes from impressions that have one. placed says how many those are.
    const sum = (some) => {
      const known = some.filter((row) => row.position !== null && row.impressions), placed = total(known, (row) => row.impressions);
      return { clicks: total(some, (row) => row.clicks), impressions: total(some, (row) => row.impressions), position: placed ? total(known, sumOf) / placed + 1 : null, placed };
    };
    return [...groups.values()].map((some) => ({ ...some[0], ...sum(some), ...(some[0].before ? { before: sum(some.map((row) => row.before)) } : {}) }));
  };
  // The table for a part, such as the searches. Two files with the same part would hide each other, so it asks.
  const pick = (files, part) => {
    const having = files.filter((one) => one.table.parts.includes(part)), least = Math.min(...having.map((one) => one.table.parts.length)), sure = having.filter((one) => !one.table.guess);
    if (!having.length) refuse(`None of these files has a column for the ${part}.`);
    const some = (sure.length ? sure : having).filter((one) => one.table.parts.length === least || !sure.length);
    if (sure.length && some.length > 1) refuse(`More than one of these files has a column for the ${part}: ${some.map((one) => one.name).join(", ")}. Choose one at a time.`);
    const found = (some.length ? some : sure).sort((a, b) => b.table.rows.length - a.table.rows.length)[0].table;
    if (part === "date") return found;
    const rows = found.rows.filter((row) => !nameless(row, [part]));
    if (!rows.length) refuse(`The column for the ${part} is empty on every row of this file.`);
    return { ...found, rows: sumBy(rows, part), unnamed: unnamed(found.rows, [part]) };
  };

  // The files in a ZIP, as {name: text}. The Search Console download is one, with a CSV file for each tab.
  const unzip = async (buffer) => {
    const view = new DataView(buffer), out = {};
    let end = view.byteLength - 22;
    while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end -= 1;
    if (end < 0) refuse("This ZIP file can't be read. Open it on your computer and choose the CSV files in it.");
    let at = view.getUint32(end + 16, true);
    for (let count = view.getUint16(end + 10, true); count; count -= 1) {
      const [method, packed, size, nameLength] = [view.getUint16(at + 10, true), view.getUint32(at + 20, true), view.getUint32(at + 24, true), view.getUint16(at + 28, true)];
      const name = new TextDecoder().decode(new Uint8Array(buffer, at + 46, nameLength)), local = view.getUint32(at + 42, true);
      const start = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
      if (/\.csv$/i.test(name) && !/(^|\/)(\.|__MACOSX)/.test(name)) {
        if (size > 100e6) refuse(`${name} is over 100MB, which is too much for a browser.`);
        const bytes = new Uint8Array(buffer, start, packed);
        if (method !== 0 && method !== 8) refuse(`${name} is packed in a way this page can't open. Unpack it on your computer first.`);
        const short = name.split("/").pop();
        out[short in out ? name : short] = method === 0 ? new TextDecoder().decode(bytes) : await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).text();
      }
      at += 46 + nameLength + view.getUint16(at + 30, true) + view.getUint16(at + 32, true);
    }
    return out;
  };

  // ---- click rate by position. The same sums as toolkit/insights.py.

  const LAST = 20, LEAST = 10, AIM = 8;
  const sumOf = (row) => (row.position - 1) * row.impressions;
  const place = (row) => Math.floor(row.position + 0.5);
  // A position that's known for less than half of the impressions says too little about the rest.
  const usable = (rows, brand) => rows.filter((row) => row.impressions >= LEAST && row.position !== null && !(row.placed < row.impressions / 2) && !(brand && brand.test(row.query || "")));

  const cellsOf = (rows) => {
    const cells = new Map();
    for (const row of rows) {
      if (place(row) > LAST) continue;
      const cell = cells.get(place(row)) || [0, 0, 0];
      cells.set(place(row), [cell[0] + row.clicks, cell[1] + row.impressions, cell[2] + sumOf(row)]);
    }
    return new Map([...cells].sort((a, b) => a[0] - b[0]));
  };
  // A rate that rises further down is averaged with the one above it.
  const neverRising = (cells) => {
    const pools = [];
    for (const [position, [clicks, impressions]] of [...cells].sort((a, b) => a[0] - b[0])) {
      if (impressions <= 0) continue;
      pools.push([clicks, impressions, [position]]);
      while (pools.length > 1 && pools.at(-1)[0] * pools.at(-2)[1] > pools.at(-2)[0] * pools.at(-1)[1]) {
        const last = pools.pop(), before = pools.pop();
        pools.push([before[0] + last[0], before[1] + last[1], [...before[2], ...last[2]]]);
      }
    }
    return new Map(pools.flatMap(([clicks, impressions, positions]) => positions.map((position) => [position, clicks / impressions])));
  };
  const expectedRate = (cells, curve, at) => {
    const points = [...curve].map(([position, rate]) => [cells.get(position)[2] / cells.get(position)[1] + 1, rate]).sort((a, b) => a[0] - b[0]);
    if (at <= points[0][0]) return points[0][1];
    for (let next = 1; next < points.length; next += 1) {
      const [[left, high], [right, low]] = [points[next - 1], points[next]];
      if (at <= right) return high + (low - high) * (at - left) / (right - left);
    }
    return points.at(-1)[1];
  };
  const curve = (all, brand) => {
    const rows = usable(all, brand).filter((row) => place(row) <= LAST);
    if (!rows.length) refuse(`No search in this file has ${LEAST} impressions and a position of ${LAST} or better.`);
    const cells = cellsOf(rows), smooth = neverRising(cells);
    return [...cells].map(([position, [clicks, impressions]]) => ({ position, searches: rows.filter((row) => place(row) === position).length, impressions, clicks, ctr: clicks / impressions, curve: smooth.get(position) }));
  };

  // How many searches the rate at a position rests on. It's drawn between the positions on both sides of it, and smoothing can have averaged those with others.
  const behind = (rows, asked) => {
    const sides = [rows.filter((row) => row.position <= asked).at(-1), rows.find((row) => row.position >= asked)].filter(Boolean), used = rows.filter((row) => sides.some((side) => side.curve === row.curve));
    return { searches: total(used, (row) => row.searches), first: used[0].position, last: used.at(-1).position };
  };

  // What the others at its position would bring for each search. The search itself is left out of that.
  let worked = {};                                         // three of the lists need this one, and it's the slow part
  const against = (all, brand) => {
    if (worked.all !== all || String(worked.brand) !== String(brand)) worked = { all, brand, out: compare(all, brand) };
    return worked.out;
  };
  const compare = (all, brand) => {
    const rows = usable(all, brand).filter((row) => place(row) <= LAST), cells = cellsOf(rows), full = neverRising(cells), out = [];
    for (const row of rows) {
      let [rest, line] = [cells, full];
      if (row.impressions >= 100) {
        rest = new Map(cells);
        rest.set(place(row), cells.get(place(row)).map((whole, part) => whole - [row.clicks, row.impressions, sumOf(row)][part]));
        line = neverRising(rest);
        if (!line.has(place(row))) continue;
      }
      // at and rest say what the search is compared with, when it's left out itself.
      out.push({ ...row, ...(rest === cells ? {} : { at: place(row), rest: rest.get(place(row)).slice(0, 2) }), expected: row.impressions * expectedRate(rest, line, row.position), lower: row.impressions * expectedRate(rest, line, row.position + 1) });
    }
    return out;
  };

  // The upper tail of the normal distribution, by Acklam's rational approximation.
  const normalAt = (share) => {
    const a = [-39.69683028665376, 220.9460984245205, -275.9285104469687, 138.357751867269, -30.66479806614716, 2.506628277459239], b = [-54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972, -13.28068155288572];
    const c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783], d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996, 3.754408661907416];
    const by = (list, x) => list.reduce((sum, one) => sum * x + one, 0);
    if (share > 0.97575) return -normalAt(1 - share);
    if (share < 0.02425) { const q = Math.sqrt(-2 * Math.log(share)); return by(c, q) / (by(d, q) * q + 1); }
    const q = share - 0.5, r = q * q;
    return by(a, r) * q / (by(b, r) * r + 1);
  };

  const lowRate = (all, brand) => {
    const rows = against(all, brand), apart = rows.filter((row) => row.expected >= 20).map((row) => Math.abs(row.clicks / row.expected - 1));
    const usual = apart.length >= 8 ? Math.min(0.6, Math.max(0.25, 1.4826 * median(apart))) : 0.25, tested = rows.filter((row) => row.expected >= 5).length;
    const bar = Math.max(2, normalAt(1 - 0.05 / Math.max(1, tested)));
    return rows.filter((row) => row.expected >= 5 && row.lower - row.clicks > bar * Math.sqrt(row.lower) && row.clicks <= (1 - usual) * row.expected)
      .map((row) => ({ ...row, extra: row.expected - row.clicks })).sort((a, b) => b.extra - a.extra);
  };

  // No clicks at all. With 3 or more expected, chance alone gives none in only 1 of 20 cases.
  const noClicks = (all, brand) => {
    const expected = new Map(against(all, brand).map((row) => [row.query ?? row.page, row.expected]));
    return all.filter((row) => !row.clicks && row.impressions > 0 && !(brand && brand.test(row.query || "")))
      .map((row) => ({ ...row, expected: expected.get(row.query ?? row.page) ?? null, odd: (expected.get(row.query ?? row.page) ?? 0) >= 3 })).sort((a, b) => b.odd - a.odd || b.impressions - a.impressions);
  };

  const striking = (all, brand) => {
    const rows = usable(all, brand), near = rows.filter((row) => Math.abs(place(row) - AIM) <= 1), shown = total(near, (row) => row.impressions);
    if (near.length < 3 || shown < 500) refuse(`Your own click rate around position ${AIM} can't be told from this file: it takes 3 searches with 500 impressions at positions 7 to 9, and there are ${near.length} with ${shown}.`);
    const rate = total(near, (row) => row.clicks) / shown;
    return { rate, rows: rows.filter((row) => row.position > 10 && row.position <= 20 && row.impressions >= 100).map((row) => ({ ...row, extra: row.impressions * rate - row.clicks })).filter((row) => row.extra > 0).sort((a, b) => b.extra - a.extra) };
  };

  // One line for each search, with the largest estimate and why. Two estimates for one search are never added up.
  const shortlist = (all, brand) => {
    const found = new Map();
    const add = (row, why, extra) => {
      const old = found.get(row.query ?? row.page);
      if (!old) found.set(row.query ?? row.page, { ...row, why: [why], extra }); else { old.why.push(why); old.extra = Math.max(old.extra, extra); }
    };
    lowRate(all, brand).forEach((row) => add(row, "Fewer clicks than its position should bring", row.extra));
    noClicks(all, brand).filter((row) => row.odd).forEach((row) => add(row, "No clicks at all", row.expected));
    try { striking(all, brand).rows.forEach((row) => add(row, "Just off page one", row.extra)); } catch { /* too few searches near position 8 to say */ }
    return [...found.values()].sort((a, b) => b.extra - a.extra);
  };

  // ---- two periods

  // Pairs two files by query or page. A row that is only in one of them may have dropped off a list that stops at 1,000 rows.
  const pair = (now, before, name) => {
    const old = new Map(), out = [];
    for (const row of before) old.set(row[name], row);
    for (const row of now) { out.push({ ...row, before: old.get(row[name]) || { clicks: 0, impressions: 0, position: null } }); old.delete(row[name]); }
    for (const row of old.values()) out.push({ [name]: row[name], clicks: 0, impressions: 0, position: null, before: row });
    return out;
  };
  // The two periods to compare. A file that has two itself uses those, also when there's an earlier file next to it.
  // The brand comes out of both of them after they're paired, so a search that was only there before goes too. all is how many there were with it.
  const comparison = (main, earlier, part, brand = null) => {
    const without = (rows, unnamed = null) => ({ unnamed, all: rows.length, rows: brand ? rows.filter((row) => !brand.test(row.query || "")) : rows });
    if (main.periods === 2) return { from: "own", ...without(main.rows), names: main.names, unsure: main.unsure };
    if (!earlier.length) return { from: "none" };
    try { const before = pick(earlier, part); return { from: "earlier", ...without(pair(main.rows, before.rows, part), before.unnamed) }; } catch (error) { return { from: "none", why: error.message }; }
  };
  const moved = (rows) => {
    const each = rows.map((row) => ({ ...row, change: row.clicks - row.before.clicks, state: !row.before.impressions ? "only in the later one" : !row.impressions ? "only in the earlier one" : "in both" })).sort((a, b) => a.change - b.change);
    const sums = (pick) => ({ clicks: total(rows, (row) => pick(row).clicks), impressions: total(rows, (row) => pick(row).impressions) });
    return { now: sums((row) => row), before: sums((row) => row.before), lost: each.filter((row) => row.change < 0), gained: each.filter((row) => row.change > 0).reverse(), states: ["in both", "only in the later one", "only in the earlier one"].map((state) => ({ state, rows: each.filter((row) => row.state === state).length, change: total(each.filter((row) => row.state === state), (row) => row.change) })) };
  };

  // ---- words

  const toRegex = (text) => {
    if (/\(\?(?!i\)|:|P<)|\\[1-9]/.test(text.replace(/\\[^1-9]/g, ""))) refuse("Search Console's own filter can't use lookarounds or backreferences, so this one wouldn't work there either.");
    try { return new RegExp(text.replace(/^\(\?i\)/, "").replace(/\(\?P</g, "(?<"), /\\p\{/.test(text) ? "iu" : "i"); } catch { return refuse("This regular expression has a mistake in it, such as a bracket that isn't closed."); }
  };
  // The brand as somebody types it: spaces round the | and an empty part would match nothing, or everything.
  const brandOf = (text) => {
    const parts = text.split("|").map((part) => part.trim()).filter(Boolean);
    if (!parts.length) return null;
    const test = toRegex(parts.join("|"));
    if (test.test("")) refuse("This pattern matches every search. Type the brand's name, with | between spellings.");
    return test;
  };
  // A pattern for Search Console from a list of words. RE2 has no lookarounds, and the filter takes 4,096 characters.
  // A word ends where there's no letter, accent, number or underscore of any language. That's the same whatever is in the list, so one more word never
  // takes a match away. \W would be shorter, but it only knows English letters and finds tent in élétent.
  const writeRegex = (words, whole) => {
    const list = [...new Set(words.map((word) => word.trim().toLowerCase()).filter(Boolean))];
    if (!list.length) refuse("Type a word or two first.");
    const inside = list.map((word) => word.replace(/[\\^$.*+?()[\]{}|]/g, "\\$&").replace(/ +/g, " +")).join("|"), edge = "[^\\p{L}\\p{M}\\p{N}_]";
    const text = whole ? `(^|${edge})(${inside})(${edge}|$)` : `(${inside})`;
    if (text.length > 4096) refuse(`That's ${text.length} characters, and the filter in Search Console takes 4,096. Use fewer words.`);
    return text;
  };
  const brandShare = (rows, brand) => {
    const side = (keep) => { const some = rows.filter((row) => brand.test(row.query) === keep); return { searches: some.length, clicks: total(some, (row) => row.clicks), impressions: total(some, (row) => row.impressions) }; };
    return { brand: side(true), other: side(false) };
  };
  const PLAIN = new Set("a an and are as at be by can do does for from how i in is it me my near of on or that the this to vs what when where which who why will with you your best top".split(" "));
  const wordsOf = (query) => (query.toLowerCase().match(/[\p{L}\p{M}\p{N}]+/gu) || []);
  // Groups by the word that most searches share. Each search is in one group, so the groups add up. The same search on several rows is one search, and the
  // clicks of all its rows count.
  const group = (rows, least = 3) => {
    const seen = new Map(), same = (query) => query.trim().toLowerCase().replace(/\s+/g, " "), counted = new Set();
    for (const query of new Set(rows.map((row) => same(row.query)))) for (const word of new Set(wordsOf(query))) if (!PLAIN.has(word) && word.length > 1) seen.set(word, (seen.get(word) || 0) + 1);
    const groups = new Map();
    for (const row of rows) {
      const word = [...new Set(wordsOf(row.query))].filter((one) => (seen.get(one) || 0) >= least).sort((a, b) => seen.get(b) - seen.get(a) || (a < b ? -1 : 1))[0] || "(no shared word)";
      const old = groups.get(word) || { group: word, searches: 0, clicks: 0, impressions: 0, examples: [] };
      old.clicks += row.clicks || 0; old.impressions += row.impressions || 0;
      if (!counted.has(same(row.query))) { counted.add(same(row.query)); old.searches += 1; if (old.examples.length < 3) old.examples.push(row.query); }
      groups.set(word, old);
    }
    return [...groups.values()].sort((a, b) => b.clicks - a.clicks || b.searches - a.searches);
  };
  // Whole clicks for a page: the total is rounded, and the change is that total minus what there is now. Rounded by themselves, 3 clicks and a change of -2.5
  // gave "-3, so 1 in total". The small number is for 3.4999999999999996, which is 3.5 in a computer.
  const estimate = (clicks, change) => { const sum = Math.round(clicks + change + 1e-9); return { total: sum, change: sum - clicks }; };
  const scenario = ({ impressions, clicks, low, high }) => {
    if (!(impressions > 0) || !(clicks >= 0) || clicks > impressions) refuse("Impressions have to be more than 0, and clicks can't be more than impressions.");
    if (!(low >= 0) || !(high >= low) || high > 1) refuse("The low click rate has to be 0% or more and the high one the same or more, up to 100%.");
    return { now: clicks / impressions, low: impressions * low - clicks, high: impressions * high - clicks };
  };

  // ---- days. The same test as toolkit/stats.py: whole days are swapped between the periods, Mondays with Mondays.

  const weekday = (day) => (new Date(at(day)).getUTCDay() + 6) % 7;
  const chance = (seed) => () => { seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const ways = (n, k) => { let out = 1; for (let one = 1; one <= k; one += 1) out = out * (n - k + one) / one; return out; };
  const significance = (now, before, name = "clicks", turns = 5000) => {
    const byDay = (rows) => { const out = Array.from({ length: 7 }, () => []); rows.forEach((row) => out[weekday(row.date)].push(row[name])); return out; };
    const [a, b] = [byDay(now), byDay(before)], days = [0, 1, 2, 3, 4, 5, 6].filter((day) => a[day].length && b[day].length);
    if (!days.length) refuse("The two periods share no weekday, so they can't be compared.");
    const weight = total(days, (day) => a[day].length), mean = (list) => total(list) / list.length;
    const side = (one) => total(days, (day) => a[day].length * mean(one[day])) / weight, seen = side(a) - side(b), draw = chance(7);
    const smallest = Math.min(1, (days.every((day) => a[day].length === b[day].length) ? 2 : 1) / days.reduce((out, day) => out * ways(a[day].length + b[day].length, a[day].length), 1));
    let hits = 0;
    for (let turn = 0; turn < turns; turn += 1) {
      let gap = 0;
      for (const day of days) {
        const pool = [...a[day], ...b[day]], size = a[day].length;
        for (let last = pool.length - 1; last > 0; last -= 1) { const other = Math.floor(draw() * (last + 1)); [pool[last], pool[other]] = [pool[other], pool[last]]; }
        gap += size * (mean(pool.slice(0, size)) - mean(pool.slice(size)));
      }
      if (Math.abs(gap / weight) >= Math.abs(seen) - 1e-12) hits += 1;
    }
    const p = (hits + 1) / (turns + 1);
    return { now: side(a), before: side(b), change: seen, p, weekdays: days, verdict: smallest >= 0.05 ? "too few days to tell" : p < 0.05 ? "more than normal day-to-day variation" : "no clear change" };
  };

  // Which days were compared, for next to the box somebody typed a number of days in.
  const daysNote = (got, asked) => {
    const fits = 7 * Math.floor(asked / 7), file = got.paired ? ` This file has ${got.held} days in each period.` : ` This file has ${got.held} days.`;
    return `Using ${got.length} days in each period${got.length === asked ? "" : ` and not ${asked}`}${got.length !== asked && got.length === fits ? ", because only whole weeks are compared" : ""}.${got.length < fits || got.length === asked ? file : ""}`;
  };

  // A weekly or monthly file has a date on each row too, and its rows aren't days.
  const onlyDays = (table) => {
    const times = [...new Set(table.rows.map((row) => at(row.date)))].sort((a, b) => a - b);
    if (times.length > 2 && times.every((one, n) => !n || one - times[n - 1] >= 7 * DAY)) refuse("This file has a row for each week or month, and this needs one for each day. Chart.csv or Dates.csv from the download has the days.");
  };

  // One row for each day with data, in order. Empty cells are zero for a search, and for a day they mean that nothing was recorded.
  const daily = (table, which = "this period") => {
    if (!table.parts.includes("date")) refuse("This needs a file with dates, such as Chart.csv or Dates.csv from the download.");
    onlyDays(table);
    if (table.rows.every((one) => one.empty)) refuse(`None of the days in ${which} have data. ${which === "this period" ? "Export the file again a few days later." : "Choose other dates to compare with."}`);
    const days = new Map();
    for (const row of table.rows.filter((one) => !one.empty)) { const old = days.get(row.date) || { date: row.date, clicks: 0, impressions: 0, sum: 0, placed: 0 }; old.clicks += row.clicks; old.impressions += row.impressions; if (Number.isFinite(row.position)) { old.sum += sumOf(row); old.placed += row.impressions; } days.set(row.date, old); }
    return [...days.values()].map(({ sum, placed, ...row }) => ({ ...row, position: placed ? sum / placed + 1 : null })).sort((a, b) => (a.date < b.date ? -1 : 1));
  };
  // Every date from the first row to the last, also the ones without data, so a chart leaves room for them.
  const calendar = (days) => {
    const [first, last] = [at(days[0].date), at(days.at(-1).date)], many = (last - first) / DAY + 1;
    if (many > 10000) refuse(`The dates in this file go from ${days[0].date} to ${days.at(-1).date}, so one of them can't be right.`);
    return Array.from({ length: many }, (_one, n) => iso(first + n * DAY));
  };
  // The mean of each date and the six before it, as a list next to dates. A date without data isn't a 0, so with one of them in the seven there's no mean.
  const weekly = (days, dates = calendar(days)) => {
    const clicks = new Map(days.map((row) => [row.date, row.clicks]));
    return dates.map((date) => { const seven = Array.from({ length: 7 }, (_one, n) => clicks.get(iso(at(date) - n * DAY))); return seven.includes(undefined) ? null : total(seven) / 7; });
  };
  // The latest days against as many before them. The two parts of the change add up to it. The days are chosen once, here, and
  // rows has them as [before, now], so everything that's said about the two periods has to come from the same days.
  // How far apart the two periods of one file are, as {apart, by}. The file has no dates for the earlier one, and headings can have them.
  // Otherwise it's the length of the period, unless that isn't whole weeks: then the first or last days can be missing, and the distance is
  // the one that sets the quiet days of both periods on the same weekdays, when that's clear. span is the days from the first row to the
  // last one with data in the earlier period.
  const distance = (table, days, was, span) => {
    const names = table.names || [], [first, last] = [at(table.rows.reduce((least, row) => (row.date < least ? row.date : least), table.rows[0].date)), at(days.at(-1).date)];
    // Two periods don't overlap (March is 3 days longer than February), so dates that are closer than the period is long mean something else, such as Since 2 March and Until 1 March.
    const dated = ["month", "day", "year"].map((order) => names.map((one) => datesIn(one, order))).filter(([a, b]) => a && b && !a.vague && !b.vague && a.first - b.first >= (span - 3) * DAY && a.first <= first && (a.last > a.first ? a.last >= last && b.last > b.first : b.last === b.first && last - a.first < 31 * DAY)).map(([a, b]) => (a.first - b.first) / DAY);
    if (dated.length && dated.every((one) => one === dated[0])) return { apart: dated[0], by: "headings" };
    // A year before: the earlier heading says so, or the two are the same but for the year.
    const number = names.map((one) => Number((/\b20\d\d\b/.exec(one) || [])[0])), bare = names.map((one) => one.replace(/\b20\d\d\b/g, ""));
    const year = names.length === 2 && (/\b(last|previous|prior) year( same period| to date)?$|\b(a|one|1) year (ago|before|earlier)\b/.test(names[1]) || (number[0] - number[1] === 1 && bare[0] === bare[1]));
    const said = names.map((one) => Number((/(\d+) days\b/.exec(one) || [])[1]));
    if (!year && said.length === 2 && said[0] === said[1] && said[0] >= span && said[0] < span + 7) return { apart: said[0], by: "headings" };
    // 27 days is nearly always 28 with the first or last one missing. Taken as 27, each Monday would be set against a Tuesday.
    const usual = year ? 365 : [6, 13, 27].includes(span) ? span + 1 : span, others = year ? [364, 366] : span % 7 ? [span, span + 1, span + 2, span + 3].filter((one) => one !== usual) : [];
    if (!others.length || days.length < 14 || was.length < 14) return { apart: usual, by: year ? "year" : "length" };
    // What's left of the ups and downs when each weekday and each period has its own level.
    const later = days.map((row) => [weekday(row.date), Math.log1p(row.clicks)]), before = was.map((row) => [at(row.date) / DAY, Math.log1p(row.clicks)]), mean = (some) => total(some, (one) => one) / some.length;
    const rest = (apart) => {
      const rows = [...later.map(([day, value]) => [day, 1, value]), ...before.map(([day, value]) => [weekday(iso((day - apart) * DAY)), 0, value])], level = [0, 0], usualDay = new Array(7).fill(0);
      for (let turn = 0; turn < 20; turn += 1) {
        for (const side of [0, 1]) level[side] = mean(rows.filter((row) => row[1] === side).map((row) => row[2] - usualDay[row[0]]));
        for (let day = 0; day < 7; day += 1) { const some = rows.filter((row) => row[0] === day); if (some.length) usualDay[day] = mean(some.map((row) => row[2] - level[row[1]])); }
      }
      return total(rows, (row) => (row[2] - level[row[1]] - usualDay[row[0]]) ** 2) + 1e-6;
    };
    const now = rest(usual), best = others.map((one) => [rest(one), one]).sort((a, b) => a[0] - b[0])[0];
    return (later.length + before.length) / 2 * Math.log(now / best[0]) > 6 ? { apart: best[1], by: year ? "year" : "pattern" } : { apart: usual, by: year ? "year" : "length" };
  };

  const drop = (table, asked = 28) => {
    if (!(asked >= 7)) refuse("Each period needs 7 days or more. Choose a larger number of days.");
    if (!Number.isInteger(asked)) refuse("Days in each period has to be a whole number.");
    const paired = table.periods === 2, reach = (rows) => (rows.length ? (at(rows.at(-1).date) - at(rows[0].date)) / DAY + 1 : 0);
    // 27 days is nearly always 28 with the first or last one missing. Taken as 27, each Monday would be set against a Tuesday.
    const whole = (days) => ([6, 13, 27].includes(days) ? days + 1 : days);
    let days = daily(table), earlier = days, apart = 0, span = 0, by = null;
    if (paired) {
      // Both periods are on one row and only the later date is known. When the earlier period comes just before then the two dates
      // on a row are as far apart as that period is long. A day only counts when both periods have data for it.
      const was = daily({ parts: ["date"], rows: table.rows.map((row) => ({ date: row.date, ...row.before })) }, "the earlier period"), both = new Set(was.map((row) => row.date)), have = new Set(days.map((row) => row.date));
      const first = table.rows.reduce((least, row) => (row.date < least ? row.date : least), table.rows[0].date);
      span = (at(was.at(-1).date) - at(first)) / DAY + 1;
      ({ apart, by } = distance(table, days, was, span));
      days = days.filter((row) => both.has(row.date));
      earlier = was.filter((row) => have.has(row.date)).map((row) => ({ ...row, date: iso(at(row.date) - apart * DAY) }));
    }
    const held = paired ? whole(reach(days)) : reach(days), length = Math.min(7 * Math.floor(asked / 7), 7 * Math.floor(held / (paired ? 7 : 14)));
    if (!(length >= 7)) refuse(`This needs 7 days or more in each period${paired ? "" : ", so 14 days in the file"}. Export more days.`);
    const last = at(days.at(-1).date), gap = paired ? apart : length;
    const upTo = (rows, end) => rows.filter((row) => at(row.date) > end - length * DAY && at(row.date) <= end), [before, now] = [upTo(earlier, last - gap * DAY), upTo(days, last)];
    if (now.length < 7 || before.length < 7) refuse(`This needs 7 days or more with data in each period, and there are ${now.length} and ${before.length}. Export more days.`);
    // The averages are the ones the test compares: each weekday counts the same in both periods, so a missing Sunday can't look like a rise.
    const test = significance(now, before), seen = significance(now, before, "impressions"), clicks = [test.before, test.now], shown = [seen.before, seen.now];
    const rate = shown[0] ? clicks[0] / shown[0] : shown[1] ? clicks[1] / shown[1] : 0, fromImpressions = (shown[1] - shown[0]) * rate;
    // Days since the start of the comparison that the file names and that aren't in it, because a period has no data for them.
    const used = new Set(now.map((row) => row.date)), left = paired ? new Set(table.rows.map((row) => row.date).filter((date) => date >= now[0].date && !used.has(date))).size : 0;
    return { ...test, impressionsTest: seen, clicks, shown, days: [before.length, now.length], from: before[0].date, to: now.at(-1).date, start: now[0].date, fromImpressions, fromRate: clicks[1] - clicks[0] - fromImpressions, length, paired, held, gap, left, span, taken: apart, by, rows: [before, now] };
  };

  const competing = (table) => {
    if (!table.parts.includes("query") || !table.parts.includes("page")) refuse("This needs a file with the query and the page on the same row. The Search Console download has them in separate files, so export them with the toolkit, the API or a spreadsheet add-on.");
    const queries = new Map();
    for (const row of table.rows) { if (nameless(row, ["query", "page"])) continue; const pages = queries.get(row.query) || new Map(), name = row.page.split("#")[0], old = pages.get(name) || { page: name, clicks: 0, impressions: 0, sum: 0, placed: 0 }; old.clicks += row.clicks; old.impressions += row.impressions; if (row.position !== null) { old.sum += sumOf(row); old.placed += row.impressions; } pages.set(name, old); queries.set(row.query, pages); }
    const out = [];
    for (const [query, pages] of queries) {
      const shown = total([...pages.values()], (one) => one.impressions), some = [...pages.values()].filter((one) => one.impressions >= 0.1 * shown).sort((a, b) => b.impressions - a.impressions);
      if (shown >= 100 && some.length > 1) out.push({ query, impressions: shown, clicks: total([...pages.values()], (one) => one.clicks), pages: some.map((one) => ({ page: one.page, clicks: one.clicks, share: one.impressions / shown, position: one.placed ? one.sum / one.placed + 1 : null })) });
    }
    return out.sort((a, b) => b.impressions - a.impressions);
  };

  // Four-week blocks back from the last day, the best three in a row against the last three. The rules are the ones of fading_pages. A block counts when half
  // of its days have data. Three blocks with a gap between them aren't 12 weeks, so they're never taken together.
  const WORDS = ["No", "One", "Two", "Three", "Four", "Five"], HALF = 14;
  const decay = (table) => {
    if (!table.parts.includes("page") || !table.parts.includes("date")) refuse("This needs a file with the page and the date on the same row. The Search Console download has them in separate files, so export them with the toolkit, the API or a spreadsheet add-on.");
    onlyDays(table);
    const times = table.rows.map((row) => at(row.date)), last = Math.max(...new Set(times)), blocks = Math.floor((last - Math.min(...new Set(times))) / DAY / 28 + 1 / 28);
    const have = Array.from({ length: Math.max(blocks, 0) }, () => new Set()), pages = new Map(), block = (time) => blocks - 1 - Math.floor((last - time) / DAY / 28), dayOf = (n, move = 0) => iso(last - ((blocks - n) * 28 - 1 - move) * DAY);
    table.rows.forEach((row, index) => { const n = block(times[index]); if (n < 0) return; have[n].add(times[index]); if (nameless(row, ["page"])) return; const name = row.page.split("#")[0]; if (!pages.has(name)) pages.set(name, new Array(blocks).fill(0)); pages.get(name)[n] += row.clicks; });
    const used = have.map((days, n) => [days.size, n]).filter(([size]) => size >= HALF).map(([, n]) => n);
    const thin = have.map((days, n) => ({ from: dayOf(n), to: dayOf(n + 1, -1), days: days.size })).filter((one) => one.days < HALF), named = (some) => some.map((one) => `${one.from} to ${one.to} has data on ${one.days} of its 28 days`).join(", and ");
    const latest = [blocks - 3, blocks - 2, blocks - 1], runs = used.filter((n) => used.includes(n + 1) && used.includes(n + 2)).map((n) => [n, n + 1, n + 2]), late = thin.filter((one) => blocks >= 6 && one.to >= dayOf(latest[0]));
    if (late.length) refuse(`The latest three four-week blocks are ${dayOf(latest[0])} to ${iso(last)}, and they can't be used: ${named(late)}. So there's no verdict. A block needs ${HALF} days with data.`);
    if (used.length < 6) refuse(`${WORDS[used.length]} complete four-week block${used.length === 1 ? "" : "s"} available. Six required.${thin.length ? ` ${named(thin)}, and a block needs ${HALF}.` : ""} Fifteen months is better, because then a seasonal page isn't mistaken for a fading one.`);
    if (!runs.some((one) => one[2] < latest[0])) refuse(`There are no three four-week blocks in a row before the latest three to compare them with: ${named(thin)}. So there's no verdict.`);
    const mean = (cells, which) => total(which, (n) => cells[n]) / total(which, (n) => have[n].size), out = [];
    for (const [page, cells] of pages) {
      const peak = runs.reduce((best, one) => (mean(cells, one) > mean(cells, best) ? one : best));
      const counts = [peak, latest].map((which) => total(which, (n) => cells[n])), since = used.slice(used.indexOf(peak[1])), [before, now] = [mean(cells, peak), mean(cells, latest)];
      if (counts[0] < 30 || since.length < 4 || now > before * 0.7 || Math.max(...since.slice(-3).map((n) => mean(cells, [n]))) >= Math.min(...peak.map((n) => mean(cells, [n]))) || counts[0] - counts[1] < 3.5 * Math.sqrt(counts[0] + counts[1])) continue;
      const year = latest.map((n) => n - 13), ago = year.every((n) => used.includes(n)) ? mean(cells, year) : null;
      out.push({ page, peak: [dayOf(peak[0]), dayOf(peak[2] + 1, -1)], before, now, change: now / before - 1, ago, seasonal: Boolean(ago) && now / ago - 1 > -0.15 });
    }
    return { rows: out.sort((a, b) => a.seasonal - b.seasonal || (a.now - a.before) - (b.now - b.before)), latest: [dayOf(latest[0]), iso(last)], days: total(latest, (n) => have[n].size), thin, unnamed: unnamed(table.rows, ["page"]), year: latest.every((n) => used.includes(n - 13)) };
  };

  // Months against their own year. Steady growth gives every year the same shape too, so the trend over both years is taken out before they're compared.
  // The years are the 12 calendar months up to the last whole one and the 12 before them, so a month is always set against the same month. state says what
  // was found and reason says it in words. seasonal is true or false, and null when the file can't tell.
  const seasons = (table) => {
    const months = new Map(), nth = (month) => +month.slice(0, 4) * 12 + +month.slice(5, 7) - 1, name = (n) => `${Math.floor(n / 12)}-${String(n % 12 + 1).padStart(2, "0")}`, long = (n) => new Date(Date.UTC(Math.floor(n / 12), n % 12 + 1, 0)).getUTCDate();
    for (const row of daily(table)) { const n = nth(row.date), old = months.get(n) || { days: 0, clicks: 0 }; old.days += 1; old.clicks += row.clicks; months.set(n, old); }
    const whole = [...months.keys()].filter((n) => months.get(n).days >= long(n) - 2).sort((a, b) => a - b), last = whole.at(-1), has = new Set(whole);
    if (!(last - whole[0] >= 23)) refuse(`A season needs two full years to compare, and this file has ${whole.length} whole month${whole.length === 1 ? "" : "s"}. Search Console only keeps 16, so it takes an older export or the bulk export to BigQuery.`);
    const yearTo = (end) => Array.from({ length: 12 }, (_one, n) => end - 11 + n), runs = [yearTo(last - 12), yearTo(last)], called = (year) => `${name(year[0])} to ${name(year[11])}`;
    const missing = runs.flat().filter((n) => !has.has(n)).map((n) => ({ month: name(n), days: months.get(n)?.days || 0, of: long(n) }));
    if (missing.length) return { years: runs.map(called), rows: [], agree: null, size: null, seasonal: null, state: "missing month", missing,
      reason: `${missing.slice(0, 3).map((one) => `${new Date(at(`${one.month}-01`)).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" })} has data on ${one.days} of its ${one.of} days`).join(", and ")}${missing.length > 3 ? `, and ${missing.length - 3} more months aren't complete` : ""}. The two years can't be compared without ${missing.length === 1 ? "it" : "them"}.` };
    while (yearTo(runs[0][0] - 1).every((n) => has.has(n))) runs.unshift(yearTo(runs[0][0] - 1));
    const means = runs.map((year) => year.map((n) => months.get(n).clicks / months.get(n).days)), usual = means.map((year) => total(year) / 12);
    const rows = Array.from({ length: 12 }, (_one, n) => ({ month: String(n + 1).padStart(2, "0"), levels: runs.map((year, which) => (usual[which] ? means[which][year.findIndex((one) => one % 12 === n)] / usual[which] : null)) }));
    const ranks = (values) => values.map((value) => total(values, (other) => (other < value ? 1 : other === value ? 0.5 : 0)));
    const same = (x, y) => { const [mx, my] = [total(x) / 12, total(y) / 12]; const up = x.reduce((sum, one, n) => sum + (one - mx) * (y[n] - my), 0); return up / Math.sqrt(total(x, (one) => (one - mx) ** 2) * total(y, (one) => (one - my) ** 2) || 1); };
    // A line and a one-off step also give two years something in common. When the level of the years differs, each year loses its own trend.
    const pair = means.slice(-2), level = usual.slice(-2), steady = Math.min(...level) > 0.9 * Math.max(...level), swing = (year) => Math.max(...year) - Math.min(...year);
    const left = pair.map((year, which) => { const slope = steady ? 0 : year.reduce((sum, value, n) => sum + (n - 5.5) * (value - level[which]), 0) / 143; return year.map((value, n) => (level[which] ? Math.round(1000 * (value - level[which] - slope * (n - 5.5)) / level[which]) : 0)); });
    const agree = same(ranks(left[1]), ranks(left[0])), size = swing(left[0].map((value, n) => (value + left[1][n]) / 2)) / 1000, small = left.every((year) => swing(year) < 200), two = runs.slice(-2).map(called);
    const [state, seasonal, reason] = !level[0] || !level[1] ? ["no clicks", null, `No clicks ${!level[0] && !level[1] ? "in either year" : `from ${two[level[0] ? 1 : 0]}`}. A seasonal comparison needs clicks in both years.`]
      : pair.every((year, which) => swing(year) < 0.005 * level[which]) ? ["flat", null, "Clicks were flat in both years. No seasonal variation detected."]
      : small || (agree >= 0.6 && size < 0.2) ? ["little variation", false, "The months differ too little to show a season. It takes a gap of 20% between them, after a steady rise or fall is taken out."]
      : agree >= 0.6 ? ["repeats", true, "Similar monthly patterns in both years"] : ["differs", false, "Monthly patterns differed across the two years"];
    return { years: runs.map(called), rows, agree, size, seasonal, state, missing, reason };
  };

  // The lines of a map that can be used, and the numbers of the ones that can't.
  const movesOf = (text) => {
    const read = parseCsv(text), all = read.map((row) => row.map((one) => one.trim())), full = (one) => /^https?:\/\/[^/]/i.test(one || ""), list = [], left = [];
    all.forEach((row, n) => { if (full(row[0]) && full(row[1])) list.push([row[0], row[1]]); else if (n || row.some((one) => /[/.]/.test(one)) || row.length < 2) left.push(read[n].number); });        // a first row such as old,new is a heading
    if (!list.length) refuse(left.length ? `Row ${left[0]} needs two full URLs starting with https:// or http://, the old address and the new one.` : "The list of moves has no addresses in it.");
    return { list, left };
  };

  // Old addresses to new ones. Several old pages can go to one new page. Clicks are per day, because the periods can differ in length.
  const migration = (before, after, moves, days) => {
    for (const [table, word] of [[before, "before"], [after, "after"]]) if (!table.parts.includes("page")) refuse(`The file from ${word} the move has no pages in it. Use Pages.csv from the download.`);
    if (!(days[0] > 0) || !(days[1] > 0)) refuse("Give the number of days in each file.");
    // http or https, capitals in the host, a usual port and a slash at the end make no difference. An escaped slash, ?, & or another sign with a meaning isn't the same as the sign itself, and decodeURI leaves those alone. The name shown is the one from the list or the file.
    const shown = new Map(), key = (address) => { const name = address.split("#")[0].replace(/^https?:\/\/([^/?]*)/i, (_all, host) => host.toLowerCase().replace(/:(80|443)$/, "")).replace(/^([^?]*?)\/*(\?.+)?\??$/, (_all, path, query) => path + (query || "")).replace(/(%[0-9a-f]{2})+/gi, (code) => { try { return code.toUpperCase().split(/(%25)/).map((part) => (part === "%25" ? part : decodeURI(part))).join(""); } catch { return code.toUpperCase(); } }); if (!shown.has(name)) shown.set(name, address.split("#")[0]); return name; };
    const sums = (table) => { const out = new Map(); for (const row of table.rows) { if (nameless(row, ["page"])) continue; const name = key(row.page), old = out.get(name) || { clicks: 0, impressions: 0 }; out.set(name, { clicks: old.clicks + row.clicks, impressions: old.impressions + row.impressions }); } return out; };
    const [old, fresh] = [sums(before), sums(after)], targets = new Map(), given = new Map(); let same = 0;
    for (const [first, second] of moves) { if (!first || !second) continue; const [from, to] = [key(first), key(second)]; if (given.has(from) && given.get(from) !== to) refuse(`${first} goes to two addresses in your list, so I can't tell where its clicks went.`); if (from !== to) given.set(from, to); else same += 1; }
    // A page that moved twice goes to its last address, so its clicks count once.
    for (const from of given.keys()) { let to = given.get(from); const seen = new Set([from]); while (given.has(to)) { if (seen.has(to)) refuse(`${shown.get(from)} goes round in a circle in your list.`); seen.add(to); to = given.get(to); } targets.set(to, [...(targets.get(to) || []), from]); }
    if (!given.size && same) refuse("The old and new addresses in your list are the same apart from http, https or the slash at the end. Search Console counts are added up for those, so there is nothing to compare.");
    if (!given.size) refuse("The list of moves needs two columns, the old address and the new one.");
    const get = (map, name) => map.get(name) || { clicks: 0, impressions: 0 }, rows = [];
    for (const [to, froms] of targets) {
      const earlier = [...new Set([...froms, to])], was = total(earlier, (one) => get(old, one).clicks) / days[0], now = get(fresh, to).clicks / days[1], left = total(froms.filter((one) => one !== to), (one) => get(fresh, one).clicks) / days[1];
      rows.push({ to: shown.get(to), from: froms.map((one) => shown.get(one)), known: earlier.some((one) => old.has(one)), was, now, left, moved: was ? now / was : null, kept: was ? (now + left) / was : null, seen: get(fresh, to).impressions > 0 });
    }
    const missing = [...old].filter(([page, one]) => one.clicks && !given.has(page) && !targets.has(page) && !fresh.has(page)).map(([page, one]) => ({ page: shown.get(page), was: one.clicks / days[0] })).sort((a, b) => b.was - a.was);
    const [was, now, left] = ["was", "now", "left"].map((name) => total(rows, (row) => row[name]));
    return { rows: rows.sort((a, b) => (a.now - a.was) - (b.now - b.was)), was, now, left, moved: was ? now / was : null, kept: was ? (now + left) / was : null, missing, same };
  };

  // A cell that starts with one of these would run as a formula in a spreadsheet.
  const toCsv = (heads, rows) => "\ufeff" + [heads, ...rows].map((row) => row.map((value) => {
    const text = value === null || value === undefined ? "" : String(value);
    return '"' + (typeof value !== "number" && /^[=+\-@\t\r]/.test(text) ? "'" + text : text).replace(/"/g, '""') + '"';
  }).join(",")).join("\r\n");

  return { parseCsv, number, amount, readTable, unzip, sumBy, unnamed, pick, brandOf, curve, neverRising, expectedRate, behind, against, lowRate, noClicks, striking, shortlist, pair, comparison, moved, toRegex, writeRegex, brandShare, group, scenario, estimate, significance, daily, calendar, weekly, drop, daysNote, competing, decay, seasons, movesOf, migration, toCsv, normalAt, iso };
})();
if (typeof module !== "undefined") module.exports = Measure;
