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

    await eventually(() => evaluate('document.querySelector("#title")?.textContent === "microservices-demo"'),
      "the initialized explorer");
    const result = await evaluate(`(() => {
      const panel = heading => [...document.querySelectorAll("#panels section")].find(
        node => node.querySelector("h3")?.textContent === heading);
      const graph = () => document.querySelector("#topology");
      const root = {
        title: document.querySelector("#title").textContent,
        visibleApplicationEntries: panel("Contents").querySelectorAll('[aria-label$=", Application"]').length,
        nodeCount: graph().querySelectorAll(".graph-node").length,
        edgeCount: graph().querySelectorAll("path[marker-end]").length,
        requestsAnotherExport: document.body.innerText.includes("authorized export") ||
          document.body.innerText.includes("authorized engine query")
      };
      const branch = [...panel("Contents").querySelectorAll("summary")][0];
      branch.click();
      const expanded = branch.parentElement.open && !!branch.parentElement.querySelector('[aria-label$=", Module"]');
      branch.click();
      const collapsed = !branch.parentElement.open;
      const search = document.querySelector("#find-view");
      search.value = "checkoutservice";
      search.dispatchEvent(new Event("input"));
      const resultButtons = [...document.querySelectorAll("#view-results button")];
      const searchHitCount = resultButtons.length;
      const application = branch.parentElement.parentElement.querySelector('[aria-label$=", Application"]');
      const applicationName = application.textContent;
      application.click();
      const appId = document.querySelector("#identifier").textContent;
      const evidence = panel("Evidence and coverage");
      const applicationEvidence = evidence.textContent.includes("Dockerfile");
      const directions = {};
      for (const direction of ["upstream", "downstream"]) {
        const select = document.querySelector("#graph-mode");
        select.value = direction;
        select.dispatchEvent(new Event("change"));
        directions[direction] = {
          nodeCount: graph().querySelectorAll(".graph-node").length,
          edgeCount: graph().querySelectorAll("path[marker-end]").length,
          emptyMessage: graph().innerText.includes("No matching relationships in this snapshot.")
        };
      }
      panel("Contents").querySelector('[aria-label$=", Module"]').click();
      const moduleId = document.querySelector("#identifier").textContent;
      const noModuleChildren = panel("Contents").innerText.includes("No visible child records");
      const engineering = panel("Engineering records").innerText;
      return { root, expanded, collapsed, searchHitCount, applicationName, appId, applicationEvidence, directions,
        moduleId, noModuleChildren, engineering };
    })()`);
    assert.ok(result.root.nodeCount > 1 && result.root.edgeCount > 0);
    assert.ok(result.expanded && result.collapsed && result.searchHitCount > 0);
    assert.ok(result.appId.startsWith("app:") && result.moduleId.startsWith("module:"));
    assert.ok(result.applicationEvidence && result.noModuleChildren);
    return result;
  } finally {
    socket?.close();
    browser.kill();
  }
}

const [browser, directory] = process.argv.slice(2);
async function main() {
  const results = {};
  for (const mode of ["deterministic", "declarative"]) {
    results[mode] = await smoke(browser, path.join(directory, mode, "explorer.html"));
  }
  await fs.writeFile(path.join(directory, "browser-results.json"), JSON.stringify(results, null, 2) + "\n");
}
main().catch(error => { console.error(error); process.exitCode = 1; });
