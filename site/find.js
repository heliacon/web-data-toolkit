// The search box on every page and the filters on the reports page. Everything runs in your browser.
const base = document.currentScript.src.replace(/find\.js.*$/, "");

// American spellings find the British ones: "cannibalization", "analyze". Both sides go through this.
// So do the forms of the words for losing traffic, so that "traffic dropped" finds "traffic drop".
const FORMS = { drops: "drop", dropped: "drop", dropping: "drop", lose: "lost", loses: "lost", losing: "lost", falls: "fall", fell: "fall", falling: "fall", fallen: "fall" };
const words = (text) => (text.toLowerCase().replace(/\ba\/b\b/g, "ab").match(/[a-z0-9_]+/g) || []).map((word) => FORMS[word] || word.replace(/([a-z]{3})([iy])z(?=[aei]|$)/, "$1$2s"));
// The words that only make a question of it. "no", "not" and "without" aren't in here, because they change what's asked.
const ASKING = new Set("a an the of to is my our me we i in do does did how why what which when where and for vs or on it are was were be has have had can should with there this that but get gets getting".split(" "));
const terms = (text) => { const all = words(text), kept = all.filter((word) => (word.length > 1 || /\d/.test(word)) && !ASKING.has(word)); return kept.length ? kept : all; };
// A number has to be the whole word, or "2" would find every page with 2026 on it. So does "no", or it would find "now".
const fits = (found, word) => (/^(\d+|no)$/.test(word) ? found === word : found.startsWith(word));
// The phrases are what people type for a page that calls it something else, such as "low hanging fruit" for searches just off page one.
// In "no clicks: queries pages" the part before the colon has to be typed as it is, or "queries with clicks" would find the ones without. The rest can be there or not.
// Without a colon, any two of the words will do.
const none = (word) => (/^(0|zero|without)$/.test(word) ? "no" : word);
const called = (phrases, asked) => {
  const typed = asked.map(none);
  return typed.length > 0 && phrases.some((phrase) => {
    const [must, rest] = phrase.includes(":") ? phrase.split(":").map((part) => words(part).map(none)) : [[], words(phrase).map(none)], known = [...must, ...rest];
    return (must.length ? typed.some((_word, n) => must.every((found, i) => typed[n + i] && fits(found, typed[n + i]))) : typed.length > 1 || known.length === 1) && typed.every((word) => known.some((found) => fits(found, word)));
  });
};

// ---- search

const opener = document.querySelector(".search");
if (opener && window.HTMLDialogElement) {
  let pages = null;
  const box = document.createElement("dialog");
  box.className = "finding";
  box.setAttribute("aria-label", "Search this site");
  box.innerHTML = `<form method="dialog"><input type="search" aria-label="Search guides, reports and playbooks"
    placeholder="Search guides, reports and playbooks" autocomplete="off"><button>Close</button></form>
    <p role="status"></p><ul></ul>`;
  document.body.append(box);
  const [input, status, list] = ["input", "p", "ul"].map((name) => box.querySelector(name));

  const starts = (text, word) => words(text).some((found) => fits(found, word));

  // Every word has to be on the page. A word in the title counts most, then the headings, then the rest.
  const score = (page, asked) => {
    if (called(page.a || [], asked)) return 100;
    let total = asked.length === 1 && page.n === asked[0] ? 50 : 0;
    for (const word of asked) {
      const points = (starts(page.t, word) ? 12 : 0) + (page.h.some(([, head]) => starts(head, word)) ? 5 : 0)
        + (starts(page.d, word) ? 3 : 0) + ((/^(\d+|no)$/.test(word) ? ` ${page.w} `.includes(` ${word} `) : ` ${page.w}`.includes(` ${word}`)) ? 1 : 0);
      if (!points) return 0;
      total += points;
    }
    return total;
  };

  // The heading to open the page at: the one with most of the words, if that's half of them or more. "Did my title changes work" isn't about "How it's worked out".
  // It needs a word that the title doesn't have, or "paired test" would open the page about tests at "Close a test".
  const place = (page, asked) => {
    if (asked.every((word) => starts(page.t, word))) return null;
    const more = asked.filter((word) => !starts(page.t, word)), held = page.h.filter((head) => more.some((word) => starts(head[1], word))).map((head) => [asked.filter((word) => starts(head[1], word)).length, head]).sort((a, b) => b[0] - a[0])[0];
    return held && held[0] * 2 >= asked.length ? held[1] : null;
  };

  // The search box and WebMCP share the same public index. Never send the query to the server.
  let loading;
  const loadPages = async () => {
    if (pages) return pages;
    if (!loading) {
      loading = fetch(base + "search.json").then((response) => {
        if (!response.ok) throw new Error("Search index unavailable");
        return response.json();
      }).then((rows) => rows.map((page) => ({ ...page, w: words(page.w).join(" ") })));
    }
    try {
      pages = await loading;
      return pages;
    } finally {
      loading = null;
    }
  };
  const matches = (asked, limit) => pages.map((page) => [score(page, asked), page]).filter(([points]) => points)
    .sort((a, b) => b[0] - a[0]).slice(0, limit);
  const destination = (page, head) => page.u + (head && !page.u.includes("#") ? "#" + head[0] : "");

  const registerSearch = async () => {
    if (!document.modelContext?.registerTool) return;
    await document.modelContext.registerTool({
      name: "search_web_data_toolkit",
      description: "Find public Web Data Toolkit guides, reports, playbooks and browser tools. Returns links and descriptions. Cannot inspect uploaded files or Search Console accounts.",
      annotations: { readOnlyHint: true },
      inputSchema: {
        type: "object", additionalProperties: false, required: ["query"],
        properties: { query: { type: "string", minLength: 1, maxLength: 160, description: "A task or topic, such as comparing CTR by position" } }
      },
      async execute({ query } = {}) {
        if (typeof query !== "string" || query.length > 160 || !terms(query).length) {
          return { error: "Enter a topic using 1 to 160 characters." };
        }
        const asked = terms(query);
        try {
          await loadPages();
          const results = matches(asked, 5).map(([, page]) => {
            const head = place(page, asked);
            return { title: page.t, kind: page.k, description: head ? head[1] : page.d,
              url: new URL(destination(page, head), base).href };
          });
          return results.length ? { results } : { results, hint: "Try fewer words." };
        } catch {
          return { error: "Search is unavailable. Retry or use the site menu." };
        }
      }
    });
  };
  registerSearch().catch(() => { /* Browser policy may disable WebMCP. The search box still works. */ });

  const show = () => {
    const asked = terms(input.value);
    list.replaceChildren();
    if (!asked.length || !pages) { status.textContent = ""; return; }
    const found = matches(asked, 12);
    status.textContent = found.length ? `${found.length === 12 ? "The best 12" : found.length} ${found.length === 1 ? "page" : "pages"}` : "Nothing found. Try fewer words.";
    for (const [, page] of found) {
      const head = place(page, asked);
      const item = document.createElement("li"), link = document.createElement("a");
      const title = document.createElement("strong"), kind = document.createElement("small"), about = document.createElement("span");
      link.href = destination(page, head);
      title.textContent = page.t;
      kind.textContent = page.k;
      about.textContent = head ? head[1] : page.d;
      link.append(title, " ", kind, about);
      item.append(link);
      list.append(item);
    }
  };

  const open = async () => {
    box.showModal();
    input.select();
    if (pages) return;
    try {
      await loadPages();
      show();
    } catch {
      status.textContent = "The search list didn't load. The menu has every page.";
    }
  };

  opener.hidden = false;
  opener.onclick = open;
  input.oninput = show;
  // A search box takes the first Escape to clear itself, so close on that one.
  input.addEventListener("keydown", (event) => { if (event.key === "Escape") { event.preventDefault(); box.close(); } });
  box.onclick = (event) => { if (event.target === box) box.close(); };
  // "/" opens it. The arrow keys move through the results.
  addEventListener("keydown", (event) => {
    const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
    if (event.key === "/" && !typing && !event.metaKey && !event.ctrlKey && !box.open) { event.preventDefault(); open(); }
    if (!box.open || !["ArrowDown", "ArrowUp", "Enter"].includes(event.key)) return;
    const stops = [input, ...list.querySelectorAll("a")], at = stops.indexOf(document.activeElement);
    if (event.key === "Enter") {
      if (at === 0) { event.preventDefault(); if (stops[1]) stops[1].click(); }
      return;
    }
    event.preventDefault();
    stops[Math.min(stops.length - 1, Math.max(0, at + (event.key === "ArrowDown" ? 1 : -1)))].focus();
  });
  box.addEventListener("click", (event) => { if (event.target.closest("a")) box.close(); });
}

// ---- the report finder

const finder = document.querySelector(".finder");
if (finder) {
  const rows = [...finder.querySelectorAll("tbody tr")], body = rows[0].parentNode;
  const tools = document.querySelector(".finder-tools"), offers = [...tools.children];
  const filters = [["about", "About"], ["gives", "Gives you"], ["on", "I have"], ["needs", "Needs"]];
  const form = document.createElement("form");
  form.className = "filters";
  form.onsubmit = (event) => event.preventDefault();
  // On a phone the four choices are behind "Filters", so that the results stay in view.
  const more = document.createElement("details"), choices = document.createElement("div");
  const summary = document.createElement("summary");
  more.append(summary, choices);
  const wide = matchMedia("(min-width: 761px)");
  more.open = wide.matches;
  wide.addEventListener("change", () => { if (wide.matches) more.open = true; });      // a wide screen has no "Filters" to press
  const label = (text, control, into = choices) => {
    const wrap = document.createElement("label");
    wrap.append(text, control);
    into.append(wrap);
    return control;
  };
  const typed = label("Search reports", Object.assign(document.createElement("input"), { type: "search", autocomplete: "off" }), form);
  const chosen = filters.map(([key, name]) => {
    const select = document.createElement("select");
    // A report that runs on both suits either, so "both" isn't a choice.
    const values = key === "on" ? ["Local database", "BigQuery"] : [...new Set(rows.map((row) => row.dataset[key]))].sort();
    select.append(new Option("Any", ""), ...values.map((value) => new Option(value, value)));
    return [key, label(name, select)];
  });
  // What's chosen is next to the search box, so you can see it and take it off without opening "Filters".
  const count = document.createElement("p"), active = document.createElement("span"), found = document.createElement("div");
  found.className = "found";
  count.setAttribute("role", "status");
  const clear = Object.assign(document.createElement("button"), { type: "button", textContent: "Clear the filters", hidden: true });
  clear.onclick = () => { typed.value = ""; for (const [, select] of chosen) select.value = ""; apply(); typed.focus(); };
  found.append(count, active, clear);
  form.append(found, more);
  const jumps = [...document.querySelectorAll(".jump a")];
  const firstOf = (kind) => [...body.children].find((row) => !row.hidden && row.dataset.kind === kind);
  // It goes to the first one that's left, and the address keeps the search.
  for (const link of jumps) link.onclick = (event) => { const row = firstOf(link.dataset.kind); if (!row) return; event.preventDefault(); row.querySelector("a").focus({ preventScroll: true }); row.scrollIntoView({ block: "start" }); };
  const apply = () => {
    // A whole command or the path of an SQL file finds its report. The rows only have the short form.
    const asked = terms(typed.value.replace(/^\s*python3?\s+-m\s+toolkit\.run\s+(sqlfile\s+)?/, "").replace(/\bqueries\/\S*\//, "").replace(/\s--.*$/, ""));
    const first = [], filtered = chosen.some(([, select]) => select.value);
    let left = 0;
    for (const row of rows) {
      const text = words(`${row.textContent} ${row.dataset.title} ${row.dataset.about}`), named = called(row.dataset.also.split("|"), asked);
      const shown = (named || asked.every((word) => (word === "no" ? text.includes(word) : text.join(" ").includes(word))))
        && chosen.every(([key, select]) => !select.value || (key === "on" ? row.dataset.on.includes(select.value) : row.dataset[key] === select.value));
      row.hidden = !shown;
      left += shown;
      if (shown && named) first.push(row);
    }
    // The ones that go by this name come first and the rest keep their order.
    body.append(...first, ...rows.filter((row) => !first.includes(row)));
    let offered = 0;
    for (const offer of offers) offered += !(offer.hidden = filtered || !called(offer.dataset.also.split("|"), asked));
    tools.hidden = !offered;
    const used = chosen.filter(([, select]) => select.value);
    summary.textContent = used.length ? `Filters (${used.length})` : "Filters";
    active.replaceChildren(...used.map(([key, select]) => {
      const name = filters.find(([one]) => one === key)[1], off = Object.assign(document.createElement("button"), { type: "button", textContent: `${name}: ${select.value} ×` });
      off.setAttribute("aria-label", `Remove the filter ${name}: ${select.value}`);
      off.onclick = () => { select.value = ""; apply(); typed.focus(); };
      return off;
    }));
    for (const link of jumps) { const n = rows.filter((row) => !row.hidden && row.dataset.kind === link.dataset.kind).length; link.hidden = !n; link.querySelector("span").textContent = n; }
    if (jumps.length) jumps[0].parentNode.hidden = !left;
    clear.hidden = !typed.value && !filtered;
    clear.textContent = !filtered ? "Clear search" : typed.value ? "Clear search and filters" : "Clear the filters";
    count.textContent = left ? `${left} of ${rows.length} reports, playbooks and commands` : offered ? "No report does this, but a tool in your browser does:" : "No matching reports. Try a shorter phrase or use Search at the top for all guides and tools.";
    // The address keeps the search, so you can share it. What comes after # is never sent to a server.
    const state = new URLSearchParams([["q", typed.value.trim()], ...chosen.map(([key, select]) => [key, select.value])].filter(([, value]) => value));
    // Safari refuses more than 100 changes in 30 seconds, and the search works without the address.
    if (ready) try { history.replaceState(null, "", `${location.pathname}${location.search}${String(state) && "#" + state}`); } catch { /* the next change tries again */ }
  };
  let ready = false;
  const read = () => {
    const asked = new URLSearchParams(location.hash.slice(1));
    typed.value = asked.get("q") || "";
    for (const [key, select] of chosen) { select.value = asked.get(key) || ""; if (select.selectedIndex < 0) select.value = ""; }
    apply();
  };
  form.oninput = apply;
  finder.before(form, tools, ...document.querySelectorAll(".jump"));
  read();
  ready = true;
  // A link to a place on the page, such as "Skip to content", leaves the search as it is.
  addEventListener("hashchange", () => { const asked = new URLSearchParams(location.hash.slice(1)); if (!location.hash || ["q", ...filters.map(([key]) => key)].some((key) => asked.has(key))) read(); });
}

// ---- the tools in the menu

const menu = document.querySelector("details.tools");
if (menu) {
  addEventListener("pointerdown", (event) => { if (!menu.contains(event.target)) menu.open = false; });
  menu.addEventListener("keydown", (event) => { if (event.key === "Escape" && menu.open) { menu.open = false; menu.querySelector("summary").focus(); } });
  menu.addEventListener("focusout", (event) => { if (event.relatedTarget && !menu.contains(event.relatedTarget)) menu.open = false; });
}
