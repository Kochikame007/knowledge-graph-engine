import { Button, Divider, Grid, H1, H2, Row, Stack, Stat, Table, Text, useState } from "cursor/canvas";

const tabs = ["Findings", "Observed navigation", "Acceptance plan"] as const;
type Tab = (typeof tabs)[number];

export default function ExplorerInvestigation() {
  const [tab, setTab] = useState<Tab>("Findings");

  return <Stack gap={16}>
    <H1>Online Boutique explorer investigation</H1>
    <Text>The published revision has no canonical service hierarchy to navigate. The current explorer also cannot continue past a connection page or draw a node-link view.</Text>
    <Row gap={8}>
      {tabs.map(name => <Button key={name} variant={name === tab ? "primary" : "secondary"}
        onClick={() => setTab(name)}>{name}</Button>)}
    </Row>
    <Divider />
    {tab === "Findings" && <Stack gap={14}>
      <Grid columns={3} gap={12}>
        <Stat value="7 / 12" label="Discovered component directory candidates" />
        <Stat value="36" label="Canonical engineering and repository entities" />
        <Stat value="20 / 34" label="Direct repository connections exported" />
      </Grid>
      <H2>Root causes and evidence</H2>
      <Table headers={["Layer", "Observed result"]} rows={[
        ["Discovery", "Seven manifest candidates. Registry approval covered one repository."],
        ["Canonical entities and ownership", "No published applications, modules or containment edges."],
        ["Semantic dependencies", "No service call edges. The source contains sampled checkout RPC calls."],
        ["Compiler", "Recompilation reproduced the canonical revision byte for byte."],
        ["Hierarchy projection", "Zero direct children and no child continuation."],
        ["Export", "22 views within the global limit. The connections cursor was discarded."],
        ["Rendering", "Repository ID rendered as title. Navigation uses lists and exported-view search."],
      ]} />
      <Text tone="secondary">Source: published-graph.json, workflow.json, independent-score.json and the executable explorer investigation.</Text>
    </Stack>}
    {tab === "Observed navigation" && <Stack gap={12}>
      <H2>Actual export in Chrome</H2>
      <Table headers={["Interaction", "Observed"]} rows={[
        ["Open repository", "Hash title, empty Contents, 67 engineering records."],
        ["Inspect limit", "20 visible outgoing links. No continuation control."],
        ["Search for checkoutservice", "Zero exported matches."],
        ["Search for package.json", "Two build views. One opened with source evidence."],
        ["Synthetic control", "Nested links, exact proof, reverse navigation and focus passed."],
      ]} />
      <Text tone="secondary">Source: Chrome headless browser observations and the existing fixture smoke test.</Text>
    </Stack>}
    {tab === "Acceptance plan" && <Stack gap={12}>
      <H2>Proposed correction</H2>
      <Text>Review source-backed module candidates, then publish supported canonical structure and edges through the current approval path.</Text>
      <Text>Expose independently bounded children, connections, evidence and engineering pages. Keep continuation scoped to actor, authorization and revision.</Text>
      <Text>Build the interactive node-link view from these pages. Preserve accessible list navigation and describe exactly what a snapshot contains.</Text>
      <H2>Release evidence still needed</H2>
      <Text>Demonstrate the pinned Online Boutique service path, scoped continuation, access filtering, and standalone and organizational view parity in an actual browser.</Text>
    </Stack>}
    <Divider />
    <Text tone="secondary">Pinned source c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712</Text>
  </Stack>;
}
