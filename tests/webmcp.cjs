// node tests/webmcp.cjs _site/search.json
const fs = require("node:fs"), vm = require("node:vm"), assert = require("node:assert/strict");
const code = fs.readFileSync(__dirname + "/../site/find.js", "utf8");
const index = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const base = "https://heliacon.github.io/web-data-toolkit/";
function browser(mode) {
  const calls = [], el = { setAttribute() {}, addEventListener() {}, querySelector() { return el; },
    select() {}, showModal() {}, replaceChildren() {}, append() {}, value: "" };
  let tool;
  const document = { currentScript: { src: base + "find.js" }, body: el, createElement: () => ({ ...el }),
    querySelector: (s) => s === ".search" ? el : null };
  if (mode !== "absent") document.modelContext = { async registerTool(spec) {
    if (mode === "blocked") throw Error("policy");
    tool = spec;
  } };
  vm.runInNewContext(code, { document, window: { HTMLDialogElement: true }, addEventListener() {}, URL,
    async fetch(url) {
      calls.push(url);
      return { ok: mode !== "retry" || calls.length > 1, json: async () => index };
    } });
  return { tool, calls, el };
}
(async () => {
  for (const mode of ["absent", "blocked"]) {
    const { tool, calls, el } = browser(mode);
    assert.equal(tool, undefined);
    assert.equal(calls.length, 0);
    await el.onclick();
    assert.deepEqual(calls, [base + "search.json"]);
  }
  const { tool, calls } = browser("retry");
  assert.equal(tool.name, "search_web_data_toolkit");
  assert.equal(tool.annotations.readOnlyHint, true);
  const search = (query) => tool.execute({ query });
  for (const query of [null, " ", "?", "a".repeat(161)]) assert.ok((await search(query)).error);
  assert.equal(calls.length, 0);
  assert.ok((await search("regex tool")).error);
  const [regex, traffic] = await Promise.all([search("regex tool"), search("why did my traffic drop")]);
  assert.equal(regex.results[0].url, base + "tools/seo-calculators/#regex-for-search-console");
  assert.equal(traffic.results[0].url, base + "playbooks/traffic-change/");
  assert.equal((await search("zero clicks")).results[0].url, base + "tools/search-console-csv-analyser/");
  assert.equal((await search("unfindablexyzz")).results.length, 0);
  assert.equal((await search("clicks")).results.length, 5);
  assert.deepEqual(calls, [base + "search.json", base + "search.json"]);
  console.log("WebMCP search checks passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
