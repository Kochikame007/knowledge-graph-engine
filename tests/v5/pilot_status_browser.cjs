// Inspect only the disposable local status and authorized explorer files.
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const fs = require("node:fs/promises");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");
const { pathToFileURL } = require("node:url");

async function until(check) {
  for (let attempt = 0; attempt < 80; attempt++) {
    try {
      const result = await check();
      if (result) return result;
    } catch {
      // The isolated browser may still be starting or navigating.
    }
    await delay(125);
  }
  throw new Error("The local browser did not become ready");
}

async function smoke(executable, profile, stale, active, historical, explorer, revision) {
  const fixtureRoot = await fs.realpath(path.dirname(stale));
  assert.equal(path.resolve(profile), path.join(fixtureRoot, "browser"));
  await fs.mkdir(profile);
  const browser = spawn(executable, [
    "--headless=new", "--disable-gpu", "--disable-background-networking", "--disable-crash-reporter",
    "--no-first-run", "--remote-debugging-port=0", "--user-data-dir=" + profile, "about:blank",
  ], { windowsHide: true, stdio: "ignore" });
  const exited = new Promise(resolve => { browser.once("close", resolve); browser.once("error", resolve); });
  let socket;
  let serial = 0;
  try {
    const port = await until(async () => (await fs.readFile(path.join(profile, "DevToolsActivePort"), "utf8")).split(/\r?\n/)[0]);
    const endpoint = "http://127.0.0.1:" + port + "/json/list";
    const target = await until(async () => (await (await fetch(endpoint)).json()).find(item => item.type === "page"));
    socket = new WebSocket(target.webSocketDebuggerUrl);
    await until(() => socket.readyState === WebSocket.OPEN);
    function command(method, params) {
      return new Promise((resolve, reject) => {
        const id = ++serial;
        const timer = setTimeout(() => reject(new Error("Browser response timed out")), 5000);
        function receive(event) {
          const reply = JSON.parse(event.data);
          if (reply.id !== id) return;
          socket.removeEventListener("message", receive);
          clearTimeout(timer);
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
    async function open(file) {
      const url = pathToFileURL(file).href;
      await command("Page.navigate", { url });
      await until(() => evaluate(`location.href === ${JSON.stringify(url)} && document.readyState === "complete"`));
    }
    for (const [file, expected] of [[stale, "The active published revision changed after review."],
                                    [active, "Active · " + revision], [historical, "Historical · " + revision]]) {
      await open(file);
      assert.ok((await evaluate("document.body.innerText")).includes(expected));
      assert.equal(await evaluate('document.querySelectorAll("script,form,a").length'), 0);
    }
    await open(explorer);
    assert.equal(await evaluate('document.querySelector("#title").textContent'), "POST /eligibility");
    assert.ok((await evaluate('document.querySelector("#roots").innerText')).includes(revision));
    console.log("Headless browser verified stale, active, historical and cited reader views.");
  } finally {
    if (socket?.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ id: ++serial, method: "Browser.close" }));
    }
    await Promise.race([exited, delay(3000, undefined, { ref: false })]);
    socket?.close();
    if (browser.exitCode === null) browser.kill();
    await Promise.race([exited, delay(1000, undefined, { ref: false })]);
    assert.equal(await fs.realpath(profile), path.join(fixtureRoot, "browser"));
    await fs.rm(profile, { recursive: true, maxRetries: 12, retryDelay: 200 });
  }
}

smoke(...process.argv.slice(2)).catch(error => {
  console.error(error);
  process.exitCode = 1;
});
