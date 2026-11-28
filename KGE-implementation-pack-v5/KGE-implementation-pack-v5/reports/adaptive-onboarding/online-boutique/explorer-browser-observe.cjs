/* Observe the existing exported HTML in headless Chrome. */
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");
const { pathToFileURL } = require("node:url");

async function eventually(action) {
  for (let attempt = 0; attempt < 50; attempt++) {
    try {
      const value = await action();
      if (value) return value;
    } catch {}
    await delay(100);
  }
  throw new Error("Chrome did not expose the local document");
}

async function inspect(browser, filename) {
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), "kge-boutique-browser-"));
  const url = pathToFileURL(path.resolve(filename)).href;
  const chrome = spawn(browser, ["--headless=new", "--disable-background-networking", "--no-first-run",
    "--remote-debugging-port=0", "--user-data-dir=" + profile, url], { windowsHide: true, stdio: "ignore" });
  let socket;
  try {
    const port = await eventually(async () => (await fs.readFile(path.join(profile, "DevToolsActivePort"), "utf8")).split("\n")[0]);
    const target = await eventually(async () => (await fetch("http://127.0.0.1:" + port + "/json/list")
      .then(response => response.json())).find(item => item.type === "page" && item.url === url));
    socket = new WebSocket(target.webSocketDebuggerUrl);
    await eventually(() => socket.readyState === WebSocket.OPEN);
    const expression = '(() => {' +
      'const panel = document.querySelector("#panels");' +
      'const title = () => document.querySelector("#title").textContent;' +
      'const headings = () => [...panel.querySelectorAll("h3")].map(el => el.textContent);' +
      'const section = name => [...panel.querySelectorAll("section")].find(el => el.querySelector("h3").textContent === name);' +
      'const root = { title: title(), headers: headings(), contents: section("Contents").innerText,' +
      ' engineeringRows: section("Engineering records").querySelectorAll("li").length,' +
      ' outgoingRows: section("Outgoing connections").querySelectorAll("li").length,' +
      ' hasGlobalLimitNotice: document.querySelector("#roots").innerText.includes("Some views reached the export limit"),' +
      ' hasNodeLinkSurface: Boolean(document.querySelector("svg,canvas,[role=graph]")),' +
      ' hasLoadMoreButton: [...document.querySelectorAll("button")].some(el => /load more|continuation|next page/i.test(el.textContent)) };' +
      'const search = document.querySelector("#find-view");' +
      'const find = term => { search.value = term; search.dispatchEvent(new Event("input", {bubbles:true})); return [...document.querySelectorAll("#view-results button")]; };' +
      'const checkoutHits = find("checkoutservice").length;' +
      'const buildHits = find("package.json"); const buildChoices = buildHits.length; buildHits[0]?.click();' +
      'const selectedBuild = {title: title(), headers: headings(), hasSourceLocator: /src\\/(paymentservice|currencyservice)\\/package.json/.test(panel.innerText) };' +
      'document.querySelector("#roots button").click();' +
      'return {root, checkoutHits, buildChoices, selectedBuild, restoredRoot: title() === root.title};' +
      '})()';
    const result = await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error("Browser probe timed out")), 10000);
      socket.addEventListener("message", event => {
        const reply = JSON.parse(event.data);
        if (reply.id !== 1) return;
        clearTimeout(timer);
        if (reply.error || reply.result.exceptionDetails) reject(new Error(JSON.stringify(reply)));
        else resolve(reply.result.result.value);
      });
      socket.send(JSON.stringify({id: 1, method: "Runtime.evaluate", params: {expression, returnByValue: true}}));
    });
    assert.match(result.root.title, /^repo:[a-f0-9]{64}$/);
    assert.match(result.root.contents, /No visible child records.*reached the export limit/s);
    assert.equal(result.root.hasGlobalLimitNotice, false);
    assert.equal(result.root.engineeringRows, 67);
    assert.equal(result.root.outgoingRows, 20);
    assert.equal(result.root.hasNodeLinkSurface, false);
    assert.equal(result.root.hasLoadMoreButton, false);
    assert.equal(result.checkoutHits, 0);
    assert.equal(result.buildChoices, 2);
    assert(result.selectedBuild.hasSourceLocator && result.restoredRoot);
    console.log(JSON.stringify(result));
  } finally {
    socket?.close();
    chrome.kill();
  }
}

inspect(process.argv[2], process.argv[3]).catch(error => { console.error(error); process.exitCode = 1; });
