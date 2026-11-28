import { Divider, Grid, H1, H2, Stack, Stat, Table, Text } from "cursor/canvas";

export default function ArchitectureCompliance() {
  return (
    <Stack gap={20}>
      <H1>V5 architecture compliance</H1>
      <Text>Phase 1 evidence at 2b8ee3a. Product-owner review is the next gate.</Text>
      <Grid columns={3} gap={16}>
        <Stat label="Windows regression tests passed" value="108" tone="success" />
        <Stat label="Warehouse facts matched" value="10 / 10" tone="success" />
        <Stat label="Full public ingestion runs in Phase 1" value="0" />
      </Grid>
      <Divider />
      <H2>Findings and verification</H2>
      <Table
        headers={["Capability", "Status", "Evidence or decision needed"]}
        rows={[
          ["Structured and adaptive intake", "PARTIALLY IMPLEMENTED", "JSON works. Markdown input failed the context contract."],
          ["Source and publication authority", "IMPLEMENTED AND VERIFIED", "Pinned source, independent receipts and digest-bound approval passed regression."],
          ["Intake data screening", "PARTIALLY IMPLEMENTED", "An inert marker reached a fake context adapter."],
          ["Standalone technical scope", "PARTIALLY IMPLEMENTED", "Repository setup demanded an app code."],
          ["Planner reuse and scope selection", "PARTIALLY IMPLEMENTED", "Known scopes are scheduled. User objectives do not form a job plan."],
          ["Cross-repository composition", "IMPLEMENTED AND VERIFIED", "Both publication orders preserved graph and evidence."],
          ["Organizational reassignment and removal", "PARTIALLY IMPLEMENTED", "App-code reassignment failed and an empty list did not remove membership."],
          ["Objective-driven retrieval", "NOT IMPLEMENTED", "The resolver requires a Discovery and seed IDs."],
          ["Complete public validation", "IMPLEMENTED BUT NOT VERIFIED", "Metadata was checked. The ingestion sequence awaits Phase 3."],
          ["Workplace authorization and acceptance", "BLOCKED", "Approved enterprise scope and owner review are pending."],
        ]}
      />
      <Divider />
      <H2>Decision sequence</H2>
      <Text>First protect and adapt onboarding input. Then approve optional organizational links and technical identity continuity. Follow with adaptive planning, objective retrieval and the gated public repository validation.</Text>
      <Text tone="secondary" size="small">Source and run details are recorded in ARCHITECTURE-COMPLIANCE.md and phase-1-results.json.</Text>
    </Stack>
  );
}
