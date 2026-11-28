import { Grid, H1, H2, Stack, Stat, Table, Text } from "cursor/canvas";

const layers = [
  ["L1 · Repository and technology", "8", "29", "21"],
  ["L2 · Application and module structure", "36", "36", "0"],
  ["L3 · Interfaces and operations", "0", "39", "39"],
  ["L4 · Schemas and associations", "0", "62", "62"],
  ["L5 · Implementation bindings", "0", "9", "9"],
  ["L6 · Dependencies and calls", "28", "65", "37"],
  ["L7 · Infrastructure and delivery", "7", "131", "124"],
  ["L8 · Behavior and flows", "0", "5", "5"],
];

export default function OnlineBoutiqueBenchmark() {
  return <Stack gap={16}>
    <H1>Online Boutique blind acquisition</H1>
    <Grid columns={3} gap={12}>
      <Stat label="Reference facts established" value="79 / 376" />
      <Stat label="Matched component hierarchies" value="12 / 12" />
      <Stat label="V5 regression tests passed" value="191" />
    </Grid>
    <Text>Deterministic and declarative mode published byte-identical graphs. Combined and adaptive stopped at the model adapter gate.</Text>
    <H2>Knowledge depth</H2>
    <Table headers={["Layer", "Correct", "Expected", "Missing"]} rows={layers} />
    <Text tone="secondary">Both publications matched every comparable positive. The independent reference is a bounded static inventory.</Text>
    <H2>Execution modes</H2>
    <Table headers={["Mode", "Result", "Elapsed"]} rows={[
      ["Deterministic", "Approved publication", "153.71 s"],
      ["Combined", "Blocked · MODEL_ADAPTER_REQUIRED", "122.65 s"],
      ["Adaptive", "Blocked · MODEL_ADAPTER_REQUIRED", "107.45 s"],
      ["Declarative", "Approved publication · NO_APPROVED_CAPABILITY", "180.89 s"],
    ]} />
    <H2>Authorized navigation</H2>
    <Text>Chrome confirmed repository, application and module navigation, bounded expansion and source evidence. The published service-call topology is empty. All nine unseeded architectural questions returned objective_unsupported.</Text>
    <H2>Qualification priorities</H2>
    <Text>Improve objective resolution, qualify approved capabilities or live roles, then measure contracts, schemas, implementation bindings and calls with separate evidence gates.</Text>
  </Stack>;
}
