// Navigate and activate the production controls under five separately paired origins.
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const fs = require("node:fs/promises");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");

async function until(check, label) {
  for (let attempt = 0; attempt < 260; attempt++) {
    const result = await check();
    if (result) return result;
    await delay(100);
  }
  throw new Error("Timed out waiting for " + label);
}

async function main(executable, root, prior, mode) {
  let input = "";
  for await (const chunk of process.stdin) input += chunk;
  const launchers = JSON.parse(input);
  const freshness = mode === "freshness";
  const packaged = mode === "package" || freshness;
  const workspace = mode === "workspace" || packaged;
  const origins = new Set(Object.values(launchers).map(item => new URL(item.url).origin));
  const fixture = await fs.realpath(root);
  const profile = path.join(fixture, "native-edge");
  const downloads = path.join(fixture, "native-downloads");
  await fs.mkdir(profile);
  await fs.mkdir(downloads);
  const browser = spawn(executable, [
    "--headless=new", "--disable-gpu", "--disable-background-networking", "--disable-crash-reporter",
    "--no-first-run", "--remote-debugging-port=0", "--user-data-dir=" + profile, "about:blank",
  ], { windowsHide: true, stdio: "ignore" });
  const exited = new Promise(resolve => { browser.once("close", resolve); browser.once("error", resolve); });
  let socket, sequence = 0;
  const detachedSources = [];
  try {
    const port = await until(async () => {
      try { return (await fs.readFile(path.join(profile, "DevToolsActivePort"), "utf8")).split(/\r?\n/)[0]; }
      catch { return null; }
    }, "Edge debugger");
    const target = await until(async () => (await (await fetch("http://127.0.0.1:" + port + "/json/list")).json())
      .find(item => item.type === "page"), "Edge page");
    socket = new WebSocket(target.webSocketDebuggerUrl);
    await until(() => socket.readyState === WebSocket.OPEN, "debugger connection");
    const external = [];
    const failures = [];
    let advances = 0;
    let creations = 0, scopeReviews = 0, runId = null;
    const ordered = [];
    socket.addEventListener("message", event => {
      const message = JSON.parse(event.data);
      if (message.method === "Runtime.exceptionThrown") failures.push(message.params.exceptionDetails.text);
      if (message.method === "Network.responseReceived" && message.params.type === "Document") {
        failures.push("document HTTP " + message.params.response.status);
      }
      if (message.method !== "Network.requestWillBeSent") return;
      const requested = new URL(message.params.request.url);
      if (/^https?:$/.test(requested.protocol) && !origins.has(requested.origin)) external.push(requested.origin);
      if (origins.has(requested.origin) && requested.pathname.endsWith("/advance")) advances++;
      if (origins.has(requested.origin) && requested.pathname.endsWith("/create-run")) creations++;
      if (origins.has(requested.origin) && requested.pathname.endsWith("/review-scope")) scopeReviews++;
    });
    function command(method, params) {
      return new Promise((resolve, reject) => {
        const id = ++sequence;
        const expires = setTimeout(() => reject(new Error("Browser command timed out")), 5000);
        function receive(event) {
          const reply = JSON.parse(event.data);
          if (reply.id !== id) return;
          clearTimeout(expires);
          socket.removeEventListener("message", receive);
          if (reply.error || reply.result?.exceptionDetails) reject(new Error("Browser command failed " + method));
          else resolve(reply.result);
        }
        socket.addEventListener("message", receive);
        socket.send(JSON.stringify({id, method, params}));
      });
    }
    const evaluate = async expression => (await command("Runtime.evaluate", {expression, returnByValue: true})).result.value;
    const read = id => evaluate(`document.getElementById(${JSON.stringify(id)})?.innerText`);
    const workflowFacts = () => evaluate(`Object.fromEntries([...document.querySelectorAll("#facts dt")]
      .filter(term => ["Reviewed plan", "Native review request", "Knowledge proposal", "Review digest",
        "Reviewed base revision", "Publication ID"].includes(term.innerText))
      .map(term => [term.innerText, term.nextElementSibling.innerText]))`);
    async function key(name, code) {
      const fields = {key:name, code:name, windowsVirtualKeyCode:code};
      await command("Input.dispatchKeyEvent", {type:name === "Enter" ? "keyDown" : "rawKeyDown", ...fields,
        text:name === "Enter" ? "\r" : undefined});
      await command("Input.dispatchKeyEvent", {type:"keyUp", ...fields});
    }
    async function tabTo(selector) {
      for (let index = 0; index < 16; index++) {
        if (await evaluate(`document.activeElement.matches(${JSON.stringify(selector)})`)) return;
        await key("Tab", 9);
      }
      throw new Error("Keyboard could not reach " + selector);
    }
    async function click(selector) {
      const [x, y] = await evaluate(`(() => {
        const button = document.querySelector(${JSON.stringify(selector)});
        button.scrollIntoView({block:"center"});
        const box = button.getBoundingClientRect();
        return [box.x + box.width / 2, box.y + box.height / 2];
      })()`);
      for (const type of ["mousePressed", "mouseReleased"]) {
        await command("Input.dispatchMouseEvent", {type, x, y, button: "left", clickCount: 1});
      }
    }
    const paired = new Set();
    async function enter(role, stage, intakeStage = false) {
      const {url, pairCode} = launchers[role];
      const navigation = await command("Page.navigate", {url});
      assert.equal(navigation.errorText, undefined, failures.join(", "));
      if (!paired.has(role)) {
        try { await until(async () => (await read("notice"))?.includes("Pair with"), role + " pairing"); }
        catch (error) { throw new Error(error.message + " (" + failures.join(", ") + ")"); }
        await click("#code");
        await command("Input.insertText", {text: pairCode});
        await click('#pair button');
        paired.add(role);
      }
      const heading = intakeStage ? "intake-heading" : "stage";
      try { await until(async () => await read(heading) === stage &&
          await evaluate("document.activeElement.id") === heading, role + " stage and focus " + stage); }
      catch (error) { throw new Error(error.message + " (" + failures.join(", ") + ")"); }
      if (workspace && runId && !intakeStage) assert.match(await read("facts"), new RegExp(runId));
      assert.equal(await evaluate("document.cookie.includes('kge_pilot')"), false);
      assert.equal(await evaluate(`document.documentElement.outerHTML.includes(${JSON.stringify(pairCode)})`), false);
    }
    async function act(label, stage, keyboard = false) {
      await until(async () => await read("action") === label, label);
      const displayed = workspace && stage ? await workflowFacts() : null;
      if (keyboard) {
        for (let index = 0; index < 6 && await evaluate("document.activeElement.id") !== "action"; index++) {
          await key("Tab", 9);
        }
        assert.equal(await evaluate("document.activeElement.id"), "action");
        await key("Enter", 13);
      } else await click("#action");
      if (stage) await until(async () => await read("stage") === stage, stage);
      if (workspace && stage) ordered.push({runId, action: label, stage, role: await read("role"),
        displayed: {...displayed, ...await workflowFacts()}});
    }
    await command("Network.enable");
    await command("Runtime.enable");
    await command("Page.enable");
    if (workspace) {
      for (const role of ["publisher", "native-reviewer", "knowledge-reviewer", "reader"]) {
        await enter(role, "Awaiting a run", true);
        assert.equal(await evaluate("document.getElementById('intake-form').hidden"), true);
      }
      await enter("operator", "Start a run", true);
      if (packaged) {
        assert.equal(await read("intake-active-revision"), "");
        assert.equal(await read("intake-prior"), "");
      } else {
        assert.match(await read("intake-active-revision"), new RegExp(prior));
        assert.match(await read("intake-prior"), new RegExp(prior));
      }
      const revisionsCleared = () => evaluate(
        '["intake-active-revision", "intake-prior"].every(id => {' +
        ' const label = document.getElementById(id); return label.hidden && label.textContent === ""; })');
      const intakeHost = path.join(fixture, "host.json");
      const authorizedIntake = await fs.readFile(intakeHost, "utf8");
      for (const [grant, scopeAvailable] of [["read_publication_history", true], ["read_local_source", false]]) {
        const reduced = JSON.parse(authorizedIntake);
        reduced.principals.operator.grants[grant] = false;
        try {
          await fs.writeFile(intakeHost, JSON.stringify(reduced), "utf8");
          await click("#refresh-intake");
          await until(async () => await revisionsCleared() &&
            await evaluate('document.getElementById("intake-form").hidden') === !scopeAvailable,
          "revision labels cleared after removing " + grant);
          assert.equal(await evaluate('document.getElementById("intake-form").hidden'), !scopeAvailable);
          if (scopeAvailable) assert.match(await read("selected-pins"), /repo:catalog-ui/);
        } finally {
          await fs.writeFile(intakeHost, authorizedIntake, "utf8");
        }
        await click("#refresh-intake");
        await until(async () => packaged ? !await evaluate('document.getElementById("intake-form").hidden') :
          (await read("intake-prior")).includes(prior), "authorized intake restored");
      }
      await evaluate(`(() => {
        const original = window.fetch.bind(window);
        window.fetch = (route, options) => {
          if (!route.endsWith("/status")) return original(route, options);
          window.fetch = original;
          return Promise.resolve(new Response(JSON.stringify({error:"SESSION_REQUIRED"}), {status:401}));
        };
      })()`);
      await click("#refresh-intake");
      const roleRecovery = await evaluate('document.querySelector("#pair").dataset.demoRole');
      const recoveryText = roleRecovery ? "restart operator" : "new local launcher";
      await until(async () => (await read("notice")).includes(recoveryText), "expired intake status");
      assert.equal(await revisionsCleared(), true);
      assert.equal(await evaluate('document.getElementById("intake-form").hidden'), true);
      assert.equal(creations, 0);
      await click("#refresh-intake");
      await until(async () => packaged ? !await evaluate('document.getElementById("intake-form").hidden') :
        (await read("intake-prior")).includes(prior), "authorized intake after expiry control");
      ordered.push({stage: "Start a run", role: await read("role"), sessionCount: 0});
      assert.equal(await fs.readdir(path.join(fixture, "state", "sessions")).then(rows => rows.length).catch(() => 0), 0);
      await tabTo("#source-pair");
      assert.equal(await evaluate('document.activeElement.value'), "volume-pair");
      await tabTo("#objective");
      await command("Input.insertText", {text: "Trace one volume lookup."});
      await tabTo("#intake-form button");
      await key("Enter", 13);
      await until(async () => await evaluate("document.activeElement.id") === "scope-heading", "scope review focus");
      assert.match(await read("reviewed-scope"), /Mapping approval\s+Approved/);
      assert.match(await read("reviewed-scope"), /Trace one volume lookup/);
      ordered.push({stage: "Scope reviewed", role: await read("role"), catalog: "volume-pair"});
      await evaluate(`(() => {
        const original = window.fetch.bind(window);
        window.fetch = async (route, options) => {
          const response = await original(route, options);
          if (!route.endsWith("/create-run")) return response;
          window.fetch = original;
          if (response.ok) throw new Error("Fixture lost creation acknowledgment");
          return response;
        };
      })()`);
      await tabTo("#create-run");
      await key("Enter", 13);
      await until(async () => /creation is unconfirmed/i.test(await read("notice")), "unconfirmed creation");
      assert.equal(await evaluate('document.getElementById("scope-review").hidden'), true);
      await command("Page.reload");
      await until(async () => await read("stage") === "Run created", "durably created run after reload");
      runId = /session:[a-f0-9]{64}/.exec(await read("facts"))[0];
      ordered.push({runId, stage: "Run created", role: await read("role")});
      const sessions = (await fs.readdir(path.join(fixture, "state", "sessions"))).filter(name => name.endsWith(".json"));
      assert.deepEqual(sessions, [runId.slice("session:".length) + ".json"]);
      assert.equal(creations, 1);
    } else {
      await enter("publisher", "Intake saved");
      assert.equal(await evaluate("document.getElementById('action').hidden"), true);
      await enter("operator", "Intake saved");
    }
    await evaluate(`(() => {
      const original = window.fetch.bind(window);
      window.fetch = async (route, options) => {
        if (!route.endsWith("/advance")) return original(route, options);
        window.fetch = original;
        return new Response(JSON.stringify({error:"ACCESS_DENIED"}), {status:403});
      };
    })()`);
    await act("Check readiness");
    await until(async () => (await read("notice")).startsWith("Action denied."), "typed denied action");
    assert.equal(await read("stage"), workspace ? "Run created" : "Intake saved");
    assert.equal(advances, 0);
    await act("Check readiness", "Ready for plan review", true);
    assert.match(await read("facts"), /Trace one volume lookup/);
    assert.match(await read("facts"), /Reviewed plan/);
    await act("Prepare native candidate", "Conditional candidate awaiting native review");
    await enter("native-reviewer", "Conditional candidate awaiting native review");
    assert.match(await read("condition"), /http:\/\/localhost:8080/);
    await act("Approve native selection", "Native selection approved");
    await enter("operator", "Native selection approved");
    assert.match(await read("notice"), /operator can continue eligible jobs/);
    assert.match(await read("target"), /Advance repository repo:[\w-]+ at pin [0-9a-f]{40} under reviewed plan [0-9a-f]{64}/);
    await evaluate(`(() => {
      const original = window.fetch.bind(window);
      let failureSent = false;
      window.fetch = async (route, options) => {
        if (route.endsWith("/advance")) {
          failureSent = true;
          return new Response(JSON.stringify({error:"JOB_FAILED"}), {status:409});
        }
        const response = await original(route, options);
        if (!failureSent || !route.endsWith("/status")) return response;
        window.fetch = original;
        const data = await response.json();
        data.action = null;
        data.stage = "Job failed";
        data.availability = "FAILED";
        return new Response(JSON.stringify(data), {status:200});
      };
    })()`);
    await act("Advance this repository job");
    await until(async () => await read("stage") === "Job failed", "recorded failed job");
    assert.match(await read("notice"), /inspect the saved run with guide status/);
    assert.equal(await evaluate("document.getElementById('action').hidden"), true);
    assert.equal(advances, 3);
    await click("#refresh");
    await until(async () => await read("stage") === "Native selection approved", "restored synthetic operator state");
    await evaluate(`(() => {
      const original = window.fetch.bind(window);
      window.fetch = async (route, options) => {
        const response = await original(route, options);
        if (!route.endsWith("/advance")) return response;
        window.fetch = original;
        if (response.ok) throw new Error("Test dropped acknowledgment");
        return response;
      };
    })()`);
    await act("Advance this repository job");
    await until(async () => (await read("notice")).includes("Action outcome unconfirmed"), "unconfirmed job");
    assert.match(await read("facts"), /0 of 2/);
    assert.equal(await evaluate('document.getElementById("action").hidden'), true);
    await click("#refresh");
    await until(async () => (await read("facts")).includes("1 of 2"), "persisted first completion");
    if (workspace) ordered.push({runId, action: "Advance this repository job", stage: await read("stage"),
      role: await read("role"), completedJobs: 1});
    await act("Advance this repository job", "Staged for approval");
    if (packaged) {
      await assert.rejects(fs.stat(path.join(fixture, "state", "publication", "active.json")), {code:"ENOENT"});
    } else {
      assert.match(await read("facts"), new RegExp(prior));
    }
    await enter("publisher", "Candidate staged. Review and approval are pending.");
    assert.equal(await evaluate("document.getElementById('action').hidden"), true);
    await enter("knowledge-reviewer", "Candidate staged. Review and approval are pending.");
    await act("Review staged proposal");
    if (workspace) {
      await until(async () => await read("action") === "Approve knowledge proposal", "durable knowledge review");
      ordered.push({runId, action: "Review staged proposal", stage: await read("stage"), role: await read("role")});
    }
    await act("Approve knowledge proposal", "Candidate approved. Publication is pending.");
    await enter("publisher", "Candidate approved. Publication is pending.");
    await act("Activate approved proposal", "Published");
    if (packaged && !freshness) {
      for (const side of ["frontend", "backend"]) {
        const checkout = path.join(fixture, side);
        assert.equal(await fs.realpath(checkout), checkout);
        const held = path.join(fixture, side + "-held-for-reader-check");
        await fs.rename(checkout, held);
        detachedSources.push([held, checkout]);
      }
    }
    await enter("reader", "Published");
    const pathRows = () => evaluate("Array.from(document.querySelectorAll('#path > li > p:first-child'), row => row.innerText)");
    const forward = await pathRows();
    assert.match(forward[0], /Invokes · GET \/volumes\/\{[^}]+\}/);
    assert.match(forward[1], /Resolves under condition/);
    async function evidenceBeforeEndpoints() {
      await evaluate("document.querySelector('#evidence summary').focus()");
      await key("Tab", 9);
      assert.equal(await evaluate("document.activeElement.id"), "caller-endpoint");
      await key("Tab", 9);
      assert.equal(await evaluate("document.activeElement.id"), "handler-endpoint");
    }
    await evidenceBeforeEndpoints();
    await click("#reverse");
    assert.deepEqual(await pathRows(), [...forward].reverse());
    assert.equal(await evaluate("document.activeElement.id"), "trace-heading");
    assert.equal(await evaluate("document.querySelector('#path > li:nth-child(2) #evidence') !== null"), true);
    await click("summary");
    assert.equal(await evaluate("document.querySelectorAll('#citations li').length"), 3);
    await evidenceBeforeEndpoints();
    await click("#handler-endpoint");
    assert.equal(await evaluate("document.activeElement.id"), "endpoint-heading");
    await key("Tab", 9);
    assert.equal(await evaluate("document.activeElement.id"), "trace-back");
    await key("Enter", 13);
    assert.equal(await evaluate("document.activeElement.id"), "handler-endpoint");
    assert.equal(await evaluate("document.querySelector('#evidence').open"), true);
    const revision = /rev:[a-f0-9]{64}/.exec(await read("facts"))[0];
    assert.notEqual(revision, prior);
    let history, publicationId, citations;
    if (workspace) {
      history = await evaluate("Array.from(document.querySelectorAll('#history-entries li'), item => item.innerText)");
      assert.equal(history.length, 9, history.join("\n"));
      const labels = ["Run created · Operator", "Scope ready · Operator", "Native candidate prepared · Operator",
        "Native selection approved · Native reviewer", "Repository job completed · Operator",
        "Repository job completed · Operator", "Knowledge proposal reviewed · Knowledge reviewer",
        "Knowledge proposal approved · Knowledge reviewer", "Publication activated · Publisher"];
      labels.forEach((label, index) => assert.ok(history[index].startsWith(label), history[index]));
      assert.ok(history.at(-1).includes(revision));
      publicationId = (await workflowFacts())["Publication ID"];
      const publication = JSON.parse(await fs.readFile(path.join(fixture, "state", "publication", "active.json"),
        "utf8"));
      assert.equal(publication.publicationId, publicationId);
      assert.equal(publication.revision, revision);
      citations = await evaluate("Array.from(document.querySelectorAll('#citations li'), item => item.textContent)");
      ordered.push({runId, stage: "Cited publication opened", revision, publicationId, role: await read("role")});
      await command("Page.reload");
      await until(async () => await read("stage") === "Published", "reloaded same-run reader view");
      assert.match(await read("facts"), new RegExp(runId));
      assert.deepEqual(await evaluate("Array.from(document.querySelectorAll('#history-entries li'), item => item.innerText)"),
        history);
      const hostFile = path.join(fixture, "host.json");
      const original = await fs.readFile(hostFile, "utf8");
      const denied = JSON.parse(original);
      denied.principals.reader.grants.query_evidence = false;
      try {
        await fs.writeFile(hostFile, JSON.stringify(denied));
        await click("#refresh");
        await until(async () => (await read("notice")).includes("Authorized browser view unavailable"),
          "reader evidence denial");
        assert.deepEqual(await pathRows(), []);
        assert.equal(await evaluate("document.querySelector('#reader-controls').hidden"), true);
      } finally {
        await fs.writeFile(hostFile, original);
      }
      await click("#refresh");
      await until(async () => (await pathRows()).length === 3, "authorized evidence restored");
    }
    await command("Browser.setDownloadBehavior", {behavior:"allow", downloadPath:downloads});
    await click("#download");
    const finding = await until(async () => {
      try { return await fs.readFile(path.join(downloads, "published-finding.txt"), "utf8"); }
      catch { return null; }
    }, "downloaded finding");
    assert.ok(finding.includes(revision) && finding.includes("Resolves under condition"));
    assert.match(finding, /Publication pub:[0-9a-f]{64}/);
    assert.equal((finding.match(/SHA-256/g) || []).length, 3);
    await evaluate(`(() => {
      const original = window.fetch.bind(window);
      window.fetch = async (route, options) => {
        const response = await original(route, options);
        if (!route.endsWith("/status")) return response;
        window.fetch = original;
        const data = await response.json();
        data.result.revision = "rev:" + "0".repeat(64);
        return new Response(JSON.stringify(data), {status:200});
      };
    })()`);
    await click("#refresh");
    await until(async () => (await read("notice")).includes("Authorized browser view unavailable"), "mismatched revision");
    assert.equal(await evaluate("document.querySelector('#reader-controls').hidden"), true);
    assert.deepEqual(await pathRows(), []);
    assert.equal(await evaluate("document.querySelectorAll('#citations li').length"), 0);
    await click("#refresh");
    await until(async () => (await pathRows()).length === 3, "restored authorized trace");
    await evaluate(`(() => {
      const original = window.fetch.bind(window);
      window.fetch = async (route, options) => {
        if (!route.endsWith("/status")) return original(route, options);
        window.fetch = original;
        return new Response(JSON.stringify({error:"SESSION_REQUIRED"}), {status:401});
      };
    })()`);
    await click("#refresh");
    await until(async () => await read("stage") === "Browser session expired", "expired session");
    const roleRecovery = await evaluate('document.querySelector("#pair").dataset.demoRole');
    assert.match(await read("notice"), roleRecovery ? /restart reader/ : /new local launcher and pair again/);
    assert.deepEqual(await pathRows(), []);
    let refreshed;
    if (freshness) {
      const baselineRun = runId;
      const baselineHead = () => fs.readFile(path.join(fixture, "state", "publication", "active.json"), "utf8")
        .then(JSON.parse);
      const priorPublication = await baselineHead();
      await enter("operator", "Published");
      assert.match(await read("freshness-state"), /^Current/);
      await act("Show approved refresh target");
      await until(async () => await read("intake-heading") === "Review refresh scope", "revealed refresh target");
      assert.match(await read("freshness-state"), /^Stale/);
      const hostFile = path.join(fixture, "host.json");
      const host = await fs.readFile(hostFile, "utf8");
      async function reviewTarget() {
        await evaluate('document.getElementById("objective").value = "Trace one volume lookup."');
        await click("#intake-form button");
        await until(async () => !await evaluate('document.getElementById("scope-review").hidden'), "refresh review");
        assert.match(await read("reviewed-scope"), new RegExp(priorPublication.publicationId));
        assert.match(await read("reviewed-scope"), /Changed target pin repo:catalog-ui/);
      }
      await reviewTarget();
      const revoked = JSON.parse(host);
      revoked.principals.operator.grants.read_freshness = false;
      await fs.writeFile(hostFile, JSON.stringify(revoked));
      await click("#create-run");
      await until(async () => !await evaluate('document.getElementById("refresh-intake").disabled'), "withheld refresh");
      await click("#refresh-intake");
      await until(async () => (await read("freshness-state")).startsWith("Freshness unknown"), "unknown freshness");
      assert.equal(await evaluate('document.getElementById("intake-form").hidden'), true);
      assert.equal((await fs.readdir(path.join(fixture, "state", "sessions"))).filter(x => x.endsWith(".json")).length, 1);
      assert.deepEqual(await baselineHead(), priorPublication);
      await fs.writeFile(hostFile, host);
      await click("#refresh-intake");
      await until(async () => (await read("freshness-state")).startsWith("Stale"), "approved newer scope");
      await reviewTarget();
      await click("#create-run");
      await until(async () => await read("stage") === "Run created", "durable refresh after confirmation");
      runId = /session:[a-f0-9]{64}/.exec(await read("facts"))[0];
      assert.notEqual(runId, baselineRun);
      await act("Check readiness", "Ready for plan review");
      await act("Prepare native candidate", "Conditional candidate awaiting native review");
      await enter("native-reviewer", "Conditional candidate awaiting native review");
      await act("Approve native selection", "Native selection approved");
      await enter("operator", "Native selection approved");
      await evaluate(`(() => {
        const original = window.fetch.bind(window);
        window.fetch = async (route, options) => {
          const response = await original(route, options);
          if (!route.endsWith("/advance")) return response;
          window.fetch = original;
          if (response.ok) throw new Error("Fixture dropped the refresh job acknowledgment");
          return response;
        };
      })()`);
      await act("Advance this repository job");
      await until(async () => (await read("notice")).includes("Action outcome unconfirmed"), "interrupted refresh response");
      assert.equal(await evaluate('document.getElementById("action").hidden'), true);
      assert.deepEqual(await baselineHead(), priorPublication);
      await click("#refresh");
      await until(async () => (await read("facts")).includes("1 of 2"), "refresh reconciles persisted completion");
      await act("Advance this repository job", "Staged for approval");
      await enter("publisher", "Candidate staged. Review and approval are pending.");
      assert.equal(await evaluate('document.getElementById("action").hidden'), true);
      assert.deepEqual(await baselineHead(), priorPublication);
      await enter("knowledge-reviewer", "Candidate staged. Review and approval are pending.");
      await act("Review staged proposal");
      await act("Approve knowledge proposal", "Candidate approved. Publication is pending.");
      assert.deepEqual(await baselineHead(), priorPublication);
      await enter("publisher", "Candidate approved. Publication is pending.");
      await act("Activate approved proposal", "Published");
      const currentPublication = await baselineHead();
      assert.equal(currentPublication.previousPublicationId, priorPublication.publicationId);
      for (const side of ["frontend", "backend", "refresh-frontend", "refresh-backend"]) {
        const checkout = path.join(fixture, side);
        assert.equal(await fs.realpath(checkout), checkout);
        const held = path.join(fixture, side + "-held-for-reader-check");
        await fs.rename(checkout, held);
        detachedSources.push([held, checkout]);
      }
      await enter("reader", "Published");
      await until(async () => (await read("freshness-state")).startsWith("Current"), "current published pins");
      assert.match(await read("impact-facts"), /Changed · Caller symbol · VolumeService.fetch → VolumeService.findVolume/);
      assert.match(await read("impact-facts"), /Stable · Handler symbol · getVolume → getVolume/);
      const publishedViews = () => evaluate("Array.from(document.querySelectorAll('#impact-views details'), d => " +
        "({heading:d.querySelector('summary').textContent,citations:Array.from(d.querySelectorAll('li'), c=>c.textContent)}))");
      const views = await publishedViews();
      assert.deepEqual(views.map(v => v.citations.length), [3, 3]);
      assert.ok(views[0].heading.includes(priorPublication.revision));
      assert.ok(views[1].heading.includes(currentPublication.revision));
      for (const [grantRevision, surviving] of [[currentPublication.revision, 1], [priorPublication.revision, 0]]) {
        const restricted = JSON.parse(host);
        restricted.principals.reader.grants.query_evidence = [[grantRevision]];
        await fs.writeFile(hostFile, JSON.stringify(restricted));
        await click("#refresh");
        await until(async () => (await publishedViews()).length === 1, "one publication withheld");
        assert.equal((await publishedViews())[0].heading, views[surviving].heading);
        assert.equal(await read("impact-facts"), "");
        await fs.writeFile(hostFile, host);
        await click("#refresh");
        await until(async () => (await publishedViews()).length === 2, "comparison restored");
      }
      await evaluate(`(() => {
        const original = window.fetch.bind(window);
        window.fetch = async (route, options) => {
          const response = await original(route, options);
          if (!route.endsWith("/status")) return response;
          window.fetch = original;
          const data = await response.json();
          data.freshness.baseline.publicationId = "pub:" + "0".repeat(64);
          return new Response(JSON.stringify(data), {status:200});
        };
      })()`);
      await click("#refresh");
      await until(async () => (await publishedViews()).length === 1, "misbound historical result withheld");
      assert.equal(await read("impact-facts"), "");
      await click("#refresh");
      await until(async () => (await publishedViews()).length === 2, "authorized published comparison restored");
      refreshed = {baselineRun, refreshRun: runId, baseline: priorPublication.publicationId,
        baselineRevision: priorPublication.revision, latest: currentPublication.publicationId,
        latestRevision: currentPublication.revision, views, impact: await read("impact-facts"), staleToCurrent: true,
        readerWithoutCheckouts: detachedSources.length === 4};
    }
    assert.deepEqual(external, []);
    console.log(JSON.stringify({actions: advances, externalRequests: external.length, revision,
      roles: paired.size, keptLastConfirmed: true, forwardAndReverse: true, citations: 3,
      ...(workspace ? {runId, publicationId, creations, scopeReviews, ordered, history, citationLocators: citations} : {}),
      ...(packaged ? {readerWithoutCheckouts: detachedSources.length >= 2} : {}),
      ...(freshness ? {refreshed} : {})}));
  } finally {
    for (const [held, checkout] of detachedSources) {
      assert.equal(await fs.realpath(held), held);
      await fs.rename(held, checkout);
    }
    if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({id: ++sequence, method: "Browser.close"}));
    await Promise.race([exited, delay(3000, undefined, {ref:false})]);
    socket?.close();
    if (browser.exitCode === null) browser.kill();
    await Promise.race([exited, delay(1000, undefined, {ref:false})]);
    for (const directory of [profile, downloads]) {
      assert.equal(await fs.realpath(directory), directory);
      await fs.rm(directory, {recursive:true, maxRetries:12, retryDelay:200});
    }
  }
}
main(...process.argv.slice(2)).catch(error => { console.error(error); process.exitCode = 1; });
