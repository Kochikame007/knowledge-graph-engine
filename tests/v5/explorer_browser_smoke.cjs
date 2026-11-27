// Exercise the offline export in a local Chromium-compatible browser.

const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");
const { pathToFileURL } = require("node:url");

async function eventually(check, description) {
  for (let attempt = 0; attempt < 60; attempt++) {
    try {
      const result = await check();
      if (result) return result;
    } catch {
      // The browser may still be loading the local document.
    }
    await delay(150);
  }
  throw new Error("Timed out waiting for " + description);
}

async function smoke(browserPath, documentPath) {
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), "kge-v5-browser-"));
  const url = pathToFileURL(path.resolve(documentPath)).href;
  const browser = spawn(browserPath, [
    "--headless=new", "--disable-gpu", "--disable-background-networking",
    "--disable-crash-reporter", "--no-first-run", "--remote-debugging-port=0",
    "--user-data-dir=" + profile, url,
  ], { windowsHide: true, stdio: "ignore" });
  let socket;
  try {
    const port = await eventually(async () =>
      (await fs.readFile(path.join(profile, "DevToolsActivePort"), "utf8")).split("\n")[0],
    "the browser debugging port");
    const target = await eventually(async () => {
      const targets = await fetch("http://127.0.0.1:" + port + "/json/list").then(response => response.json());
      return targets.find(item => item.type === "page" && item.url === url);
    }, "the local explorer document");
    socket = new WebSocket(target.webSocketDebuggerUrl);
    await eventually(() => socket.readyState === WebSocket.OPEN, "browser connection");
    let serial = 0;

    function evaluate(expression) {
      return new Promise((resolve, reject) => {
        const id = ++serial;
        const timer = setTimeout(() => reject(new Error("Browser response timed out")), 5000);
        const receive = event => {
          const message = JSON.parse(event.data);
          if (message.id !== id) return;
          clearTimeout(timer);
          socket.removeEventListener("message", receive);
          if (message.error || message.result?.exceptionDetails) {
            reject(new Error(JSON.stringify(message.error || message.result.exceptionDetails)));
          } else {
            resolve(message.result.result.value);
          }
        };
        socket.addEventListener("message", receive);
        socket.send(JSON.stringify({ id, method: "Runtime.evaluate", params: { expression, returnByValue: true } }));
      });
    }

    await eventually(() => evaluate('document.querySelector("#title")?.textContent === "switch"'),
      "the initialized explorer");
    const result = await evaluate(`(() => {
      const press = (name, accessible = false) => {
        const button = [...document.querySelectorAll("#panels button")].find(item =>
          (accessible ? item.getAttribute("aria-label") : item.textContent) === name);
        if (!button) throw new Error("Missing control " + name);
        button.click();
      };
      press("switch");
      press("001");
      press("consumer, Application", true);
      const summary = document.querySelector("#panels").innerText.includes("supporting assertion");
      press("Show exact links");
      const precise = document.querySelector(".toggle").getAttribute("aria-pressed") === "true"
        && !document.querySelector("#panels").innerText.includes("supporting assertion");
      const focus = document.activeElement.textContent;
      press("POST /eligibility");
      const search = document.querySelector("#find-view");
      search.value = "AccountsController";
      search.dispatchEvent(new Event("input", { bubbles: true }));
      const controllerGroup = [...document.querySelectorAll("#view-results button")]
        .some(button => button.textContent === "AccountsController");
      return {
        summary, precise, focus,
        title: document.querySelector("#title").textContent,
        evidence: document.querySelector("#panels").innerText.includes("EligibilityController.java"),
        coverage: document.querySelector("#panels").innerText.includes("recognized")
          && document.querySelector("#panels").innerText.includes("unresolved units"),
        inbound: document.querySelector("#panels").innerText.includes("Incoming connections"),
        controllerGroup,
        trace: document.querySelector("#panels").innerText.includes("Synthetic traversal trace")
      };
    })()`);
    assert.deepEqual(result, {
      summary: true, precise: true, focus: "Show summaries", title: "POST /eligibility",
      evidence: true, coverage: true, inbound: true, controllerGroup: true, trace: true,
    });
    console.log(JSON.stringify(result));
  } finally {
    socket?.close();
    browser.kill();
  }
}

smoke(process.argv[2], process.argv[3]).catch(error => {
  console.error(error);
  process.exitCode = 1;
});
