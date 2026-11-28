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

async function smoke(browserPath, documentPath, scenario) {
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

    const title = scenario === "online-boutique" ? "microservices-demo" : "switch";
    await eventually(() => evaluate(`document.querySelector("#title")?.textContent === ${JSON.stringify(title)}`),
      "the initialized explorer");
    if (scenario === "online-boutique") {
      const result = await evaluate(`(() => {
        const findPanel = name => [...document.querySelectorAll("#panels section")].find(
          panel => panel.querySelector("h3")?.textContent === name);
        const graph = () => document.querySelector("#topology");
        const contains = findPanel("Contents");
        const graphNodes = [...graph().querySelectorAll(".graph-node")].map(item => item.firstElementChild.textContent);
        const edges = graph().querySelectorAll("path[marker-end]").length;
        const proof = [...graph().querySelectorAll("summary")].find(
          item => item.textContent === "Relationships and source evidence");
        proof.click();
        const hasOwnershipProof = proof.parentElement.innerText.includes("kubernetes-manifests/adservice.yaml");
        const branch = [...contains.querySelectorAll("summary")].find(item => item.textContent === "Expand adservice");
        branch.click();
        const expandedModule = branch.parentElement.open &&
          !!branch.parentElement.querySelector('button[aria-label="adservice, Module"]');
        branch.click();
        const collapsed = !branch.parentElement.open;
        const engineering = findPanel("Engineering records");
        const before = engineering.querySelectorAll("li").length;
        engineering.querySelector("button").click();
        const additionalRows = engineering.querySelectorAll("li").length > before;
        const limitIsScoped = engineering.innerText.includes("continues beyond this snapshot") &&
          !contains.innerText.includes("Contents continues");
        const mode = document.querySelector("#graph-mode");
        mode.value = "upstream";
        mode.dispatchEvent(new Event("change"));
        const noUpstream = graph().innerText.includes("No matching relationships in this snapshot");
        document.querySelector("#graph-mode").value = "structure";
        document.querySelector("#graph-mode").dispatchEvent(new Event("change"));
        graph().querySelector('.graph-node[aria-label="adservice, Application"]').click();
        const canonicalId = document.querySelector("#identifier").textContent;
        const serviceEvidence = findPanel("Evidence and coverage").innerText.includes("src/adservice/Dockerfile");
        const moduleButton = findPanel("Contents")?.querySelector('button[aria-label="adservice, Module"]');
        if (moduleButton) moduleButton.click();
        const moduleEvidence = document.querySelector("#identifier").textContent.startsWith("module:") &&
          findPanel("Evidence and coverage").innerText.includes("src/adservice/Dockerfile");
        const moduleKnowledgeGap = findPanel("Engineering records").innerText.includes("No scoped engineering records") &&
          findPanel("Contents").innerText.includes("No visible child records");
        return {graphNodes, edges, hasOwnershipProof, expandedModule, collapsed, additionalRows,
          limitIsScoped, noUpstream, application: canonicalId.startsWith("app:"), serviceEvidence, moduleEvidence,
          moduleKnowledgeGap};
      })()`);
      assert.deepEqual(result, {graphNodes: ["microservices-demo", "adservice", "adservice"], edges: 2,
        hasOwnershipProof: true, expandedModule: true, collapsed: true, additionalRows: true,
        limitIsScoped: true, noUpstream: true, application: true, serviceEvidence: true, moduleEvidence: true,
        moduleKnowledgeGap: true});
      console.log(JSON.stringify(result));
      return;
    }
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
      const mode = value => {
        const select = document.querySelector("#graph-mode");
        select.value = value;
        select.dispatchEvent(new Event("change"));
      };
      mode("downstream");
      const graphSummary = !!document.querySelector("#topology path[stroke-dasharray]");
      const summary = document.querySelector("#panels").innerText.includes("supporting assertion");
      press("Show exact links");
      const precise = document.querySelector(".toggle").getAttribute("aria-pressed") === "true"
        && !document.querySelector("#panels").innerText.includes("supporting assertion");
      const focus = document.activeElement.textContent;
      const graphExact = !!document.querySelector("#topology path[marker-end]") &&
        !document.querySelector("#topology path[stroke-dasharray]");
      press("POST /eligibility");
      mode("upstream");
      const graphUpstream = !!document.querySelector("#topology path[marker-end]");
      const search = document.querySelector("#find-view");
      search.value = "AccountsController";
      search.dispatchEvent(new Event("input", { bubbles: true }));
      const controllerGroup = [...document.querySelectorAll("#view-results button")]
        .some(button => button.textContent === "AccountsController");
      const kind = document.querySelector("#kind-filter");
      kind.value = "APIOperation";
      kind.dispatchEvent(new Event("change"));
      const kindFilter = document.querySelector("#view-results").innerText.includes("No matching exported views");
      const result = {
        summary, precise, focus, graphSummary, graphExact, graphUpstream,
        title: document.querySelector("#title").textContent,
        evidence: document.querySelector("#panels").innerText.includes("EligibilityController.java"),
        coverage: document.querySelector("#panels").innerText.includes("recognized")
          && document.querySelector("#panels").innerText.includes("unresolved units"),
        inbound: document.querySelector("#panels").innerText.includes("Incoming connections"),
        controllerGroup, kindFilter,
        trace: document.querySelector("#panels").innerText.includes("Synthetic traversal trace")
      };
      const before = document.querySelector("#identifier").textContent;
      document.querySelector("#topology .graph-node:not(:disabled)").click();
      result.upstreamNavigation = before !== document.querySelector("#identifier").textContent;
      return result;
    })()`);
    assert.deepEqual(result, {
      summary: true, precise: true, focus: "Show summaries", title: "POST /eligibility",
      evidence: true, coverage: true, inbound: true, controllerGroup: true, trace: true,
      graphSummary: true, graphExact: true, graphUpstream: true, upstreamNavigation: true, kindFilter: true,
    });
    console.log(JSON.stringify(result));
  } finally {
    socket?.close();
    browser.kill();
  }
}

smoke(process.argv[2], process.argv[3], process.argv[4]).catch(error => {
  console.error(error);
  process.exitCode = 1;
});
