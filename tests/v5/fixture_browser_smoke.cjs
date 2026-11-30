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
  const { url, pairCode } = JSON.parse(launch);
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
    socket.addEventListener("message", event => {
      const message = JSON.parse(event.data);
      if (message.method === "Network.requestWillBeSent") {
        const requested = new URL(message.params.request.url);
        if (/^https?:$/.test(requested.protocol) && requested.origin !== origin) external.push(requested.origin);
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
    await click("#code");
    await command("Input.insertText", { text: pairCode });
    await click('#pair button');
    const ready = () => evaluate('!document.querySelector("#status").hidden && !document.querySelector("#advance").disabled');
    await until(ready);
    const first = await evaluate('document.querySelector("#job").textContent');
    assert.equal(await evaluate('document.querySelector("#completedJobs").textContent'), "0");
    await click("#advance");
    try {
      await until(() => evaluate('document.querySelector("#completedJobs").textContent === "1"'));
    } catch {
      throw new Error("First job did not finish in the browser. " +
        await evaluate('document.querySelector("#notice").textContent'));
    }
    await command("Page.reload");
    await until(ready);
    const second = await evaluate('document.querySelector("#job").textContent');
    assert.notEqual(first, second);
    assert.equal(await evaluate('document.querySelector("#completedJobs").textContent'), "1");
    await click("#advance");
    await until(() => evaluate('document.querySelector("#stage").textContent === "Staged for approval"'));
    assert.equal(await evaluate('document.querySelector("#completedJobs").textContent'), "2");
    assert.equal(await evaluate('document.querySelector("#revision").textContent'), revision);
    assert.equal(await evaluate('document.querySelector("#advance").disabled'), true);
    assert.equal(await evaluate("document.cookie.includes('kge_pilot')"), false);
    const dom = await evaluate("document.documentElement.outerHTML");
    assert.ok(!dom.includes(pairCode));
    assert.deepEqual(external, []);
    console.log(JSON.stringify({ completed: 2, externalRequests: 0, revision,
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
