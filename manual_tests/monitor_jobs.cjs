// Exercise the real inline monitor script without a browser or a live bot.
const vm = require("node:vm");
const assert = require("node:assert/strict");
const html = require("node:fs").readFileSync(require("node:path").join(__dirname, "../musik/monitor.html"), "utf8");
const script = html.split("<script>")[1].split("</script>")[0];
const error = {style: {}};
let saved = JSON.stringify(["absent", "past"]);
const ctx = {
    sessionStorage: {getItem: () => saved, setItem: (_, value) => { saved = value; }},
    document: {getElementById: id => id === "monitorErr" ? error : null},
    fetch: async () => ({status: 503, json: async () => ({error: "Jobspeicher defekt"})})
};
vm.runInNewContext(script.slice(0, script.lastIndexOf("    tick();")) +
    "globalThis.ui = {rememberJob, myJobsHtml, tick};})();", ctx);

async function check() {
    const {rememberJob, myJobsHtml, tick} = ctx.ui;
    await tick();
    assert.match(error.textContent, /Jobspeicher defekt.*nicht aktuell/);
    const active = Array.from({length: 101}, (_, i) => ({id: "job" + i,
        status: i ? "queued" : "running", terminal: false}));
    active.forEach(j => rememberJob(j.id));
    const rows = myJobsHtml([...active, {id: "past", status: "done", terminal: true}]);
    assert.match(rows, /job0 · läuft/);
    assert.match(rows, /job100 · wartet/);
    assert.match(rows, /past · abgeschlossen/);
    const next = myJobsHtml(active);
    assert.match(next, /past · abgeschlossen, Historie abgelaufen/);
    assert.match(next, /absent · Auftrag unbekannt/);
    for (let i = 0; i < 10; i++) rememberJob("missing" + i);
    myJobsHtml(active);
    assert.equal(JSON.parse(saved).length, 109);
}
check().catch(err => { console.error(err); process.exitCode = 1; });
