// Exercise actual browser controls on one disposable literal-loopback launcher.
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { createHash } = require("node:crypto");
const fs = require("node:fs/promises");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");

async function until(check) {
  for (let attempt = 0; attempt < 72; attempt++) {
    try {
      const result = await check();
      if (result) return result;
    } catch {
      // The disposable browser may still be starting or loading the page.
    }
    await delay(100);
  }
  throw new Error("The disposable browser did not reach the expected state");
}

async function main(executable, root, revision) {
  let launch = "";
  for await (const chunk of process.stdin) launch += chunk;
  const { url, pairCode, planDigest } = JSON.parse(launch);
  const origin = new URL(url).origin;
  const fixtureRoot = await fs.realpath(root);
  const profile = path.join(fixtureRoot, "browser-job");
  await fs.mkdir(profile);
  const browser = spawn(executable, [
    "--headless=new", "--disable-gpu", "--disable-background-networking", "--disable-crash-reporter",
    "--no-first-run", "--remote-debugging-port=0", "--user-data-dir=" + profile, "about:blank",
  ], { windowsHide: true, stdio: "ignore" });
  const exited = new Promise(resolve => { browser.once("close", resolve); browser.once("error", resolve); });
  let socket, sequence = 0;
  try {
    const port = await until(async () => (await fs.readFile(path.join(profile, "DevToolsActivePort"), "utf8")).split(/\r?\n/)[0]);
    const target = await until(async () => (await (await fetch("http://127.0.0.1:" + port + "/json/list")).json())
      .find(item => item.type === "page"));
    socket = new WebSocket(target.webSocketDebuggerUrl);
    await until(() => socket.readyState === WebSocket.OPEN);
    const external = [];
    let advances = 0;
    socket.addEventListener("message", event => {
      const message = JSON.parse(event.data);
      if (message.method === "Network.requestWillBeSent") {
        const requested = new URL(message.params.request.url);
        if (/^https?:$/.test(requested.protocol) && requested.origin !== origin) external.push(requested.origin);
        if (requested.origin === origin && requested.pathname.endsWith("/advance")) advances++;
      }
    });
    function command(method, params) {
      return new Promise((resolve, reject) => {
        const id = ++sequence;
        const timer = setTimeout(() => reject(new Error("Browser command timed out")), 4000);
        function receive(event) {
          const reply = JSON.parse(event.data);
          if (reply.id !== id) return;
          clearTimeout(timer);
          socket.removeEventListener("message", receive);
          if (reply.error || reply.result?.exceptionDetails) reject(new Error("Browser command failed"));
          else resolve(reply.result);
        }
        socket.addEventListener("message", receive);
        socket.send(JSON.stringify({ id, method, params }));
      });
    }
    async function evaluate(expression) {
      return (await command("Runtime.evaluate", { expression, returnByValue: true })).result.value;
    }
    const focus = () => evaluate('document.activeElement.id');
    const text = id => evaluate(`document.getElementById(${JSON.stringify(id)}).textContent`);
    async function key(name, number, value) {
      const fields = {key: name, code: name, windowsVirtualKeyCode: number};
      await command("Input.dispatchKeyEvent", {type: value ? "keyDown" : "rawKeyDown", ...fields, text: value});
      await command("Input.dispatchKeyEvent", {type: "keyUp", ...fields});
    }
    async function tabTo(id) {
      for (let step = 0; step < 10; step++) {
        if (await focus() === id) return;
        await key("Tab", 9);
      }
      throw new Error("The browser could not reach the expected control by keyboard");
    }
    async function click(selector) {
      const [x, y] = await evaluate(`(() => {
        const control = document.querySelector(${JSON.stringify(selector)});
        control.scrollIntoView({block:"center"});
        const box = control.getBoundingClientRect();
        return [box.x + box.width / 2, box.y + box.height / 2];
      })()`);
      for (const type of ["mousePressed", "mouseReleased"]) {
        await command("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 });
      }
    }
    await command("Network.enable");
    await command("Page.navigate", { url });
    await until(() => evaluate('document.querySelector("#notice").textContent.includes("Pair with")'));
    assert.equal(await evaluate('document.querySelector("#reviewed").hidden'), true);
    await tabTo("code");
    await command("Input.insertText", { text: pairCode });
    await key("Enter", 13, "\r");
    const ready = () => evaluate('!document.querySelector("#status").hidden && !document.querySelector("#advance").disabled');
    await until(ready);
    async function reviewed() {
      assert.equal(await focus(), "run-heading");
      assert.equal(await text("objective"), "Find the cited POST /eligibility operation.");
      assert.equal(await text("pin"), "c0bb782d8b075e07cd624063bbf63a06c8cfb419");
      assert.equal(await text("plan"), planDigest);
    }
    async function holdResponse(fault) {
      // The production launcher handles the request and durably completes the job.
      // Only delivery of the acknowledgment to the browser is changed.
      await evaluate(`(() => {
        window.fixtureAdvanceResponse = null;
        const original = window.fetch.bind(window);
        window.fetch = async (route, options) => {
          const response = await original(route, options);
          if (!route.endsWith("/advance")) return response;
          window.fixtureAdvanceResponse = response.status;
          await new Promise(resolve => { window.releaseFixtureResponse = resolve; });
          window.fetch = original;
          if (${JSON.stringify(fault)} === "lost") throw new TypeError("isolated response loss");
          return new Response("{", {status: 200});
        };
      })()`);
    }
    async function reconcile(expectedCount, job, expectedRequests) {
      await until(() => evaluate("window.fixtureAdvanceResponse === 200"));
      assert.equal(await focus(), "run-heading");
      assert.match(await text("notice"), new RegExp("^Starting " + job));
      assert.equal(await text("completedJobs"), String(expectedCount - 1));
      assert.equal(await evaluate('document.querySelector("#advance").disabled'), true);
      await evaluate("window.releaseFixtureResponse()");
      await until(() => evaluate('document.querySelector("#notice").textContent.includes("Job outcome unconfirmed.")'));
      assert.match(await text("notice"), /Last confirmed: .*\. Refresh status\./);
      assert.equal(await text("completedJobs"), String(expectedCount - 1));
      assert.equal(await focus(), "run-heading");
      assert.equal(await evaluate('document.querySelector("#advance").hidden'), true);
      assert.equal(await evaluate('document.querySelector("#refresh").disabled'), false);
      assert.equal(advances, expectedRequests);
      await click("#refresh");
      await until(() => evaluate(`document.querySelector("#completedJobs").textContent === "${expectedCount}"`));
      assert.equal(advances, expectedRequests);
    }
    await reviewed();
    const first = await text("job");
    assert.equal(await text("completedJobs"), "0");
    await evaluate(`(() => {
      const original = window.fetch.bind(window);
      window.fetch = (route, options) => {
        if (!route.endsWith("/advance")) return original(route, options);
        window.fetch = original;
        return Promise.resolve(new Response('{"error":"ACTION_STALE"}', {status: 409}));
      };
    })()`);
    await tabTo("advance");
    await key("Enter", 13, "\r");
    await until(() => evaluate('document.querySelector("#notice").textContent.includes("no longer current")'));
    assert.doesNotMatch(await text("notice"), /outcome unconfirmed/i);
    assert.equal(await text("completedJobs"), "0");
    assert.equal(advances, 0);
    await click("#refresh");
    await until(ready);
    await reviewed();
    assert.equal(await text("job"), first);
    await holdResponse("lost");
    await tabTo("advance");
    await key("Enter", 13, "\r");
    await reconcile(1, first, 1);
    await command("Page.reload");
    await until(ready);
    await reviewed();
    const second = await text("job");
    assert.notEqual(first, second);
    assert.equal(await text("completedJobs"), "1");
    assert.equal(advances, 1);
    await holdResponse("unreadable");
    await click("#advance");
    await reconcile(2, second, 2);
    await until(() => evaluate('document.querySelector("#stage").textContent === "Staged for approval"'));
    assert.equal(await text("revision"), revision);
    assert.equal(await focus(), "run-heading");
    assert.match(await text("notice"), /Independent CLI review is the next step/);
    assert.match(await text("cli-next"), /knowledge review <proposal>/);
    assert.equal(await evaluate('document.querySelector("#notice").getAttribute("role")'), "status");
    assert.equal(await evaluate('document.querySelector("#cli-next").hidden'), false);
    assert.equal(await evaluate('document.querySelector("#advance").disabled'), true);
    assert.equal(await evaluate("document.cookie.includes('kge_pilot')"), false);
    const dom = await evaluate("document.documentElement.outerHTML");
    assert.ok(!dom.includes(pairCode));
    assert.deepEqual(external, []);
    console.log(JSON.stringify({ completed: 2, externalRequests: 0, revision, advanceRequests: advances,
      typedDenialDistinct: true, reconciledResponses: ["lost", "unreadable"], focus: "run-heading",
      independentCliReview: true,
      visibleDomSha256: createHash("sha256").update(dom).digest("hex") }));
  } finally {
    if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ id: ++sequence, method: "Browser.close" }));
    await Promise.race([exited, delay(3000, undefined, { ref: false })]);
    socket?.close();
    if (browser.exitCode === null) browser.kill();
    await Promise.race([exited, delay(1000, undefined, { ref: false })]);
    assert.equal(await fs.realpath(profile), path.join(fixtureRoot, "browser-job"));
    await fs.rm(profile, { recursive: true, maxRetries: 12, retryDelay: 200 });
  }
}
main(...process.argv.slice(2)).catch(error => { console.error(error); process.exitCode = 1; });
