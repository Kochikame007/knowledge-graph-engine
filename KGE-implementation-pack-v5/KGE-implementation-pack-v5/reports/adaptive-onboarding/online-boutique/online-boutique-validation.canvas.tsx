import { Button, Divider, Grid, H1, H2, Row, Stack, Stat, Table, Text, useState } from "cursor/canvas";

const views = ["Results", "Workflow", "Context", "Next experiment"] as const;
type View = (typeof views)[number];

export default function OnlineBoutiqueValidation() {
  const [view, setView] = useState<View>("Results");

  return (
    <Stack gap={18}>
      <H1>Online Boutique validation</H1>
      <Text tone="secondary">KGE V5 · Pinned public checkout · Windows x64</Text>
      <Text>KGE published evidence-backed build and CI records. The application topology was absent from the canonical graph.</Text>
      <Row gap={8}>
        {views.map((name) => <Button key={name} variant={view === name ? "primary" : "secondary"} onClick={() => setView(name)}>{name}</Button>)}
      </Row>
      <Divider />
      {view === "Results" && (
        <Stack gap={14}>
          <Grid columns={3} gap={12}>
            <Stat value="7 / 12" label="Source directories proposed as module candidates" />
            <Stat value="7 / 7" label="Sampled build, dependency and CI facts confirmed" />
            <Stat value="0 / 15" label="RPC declarations represented" tone="warning" />
          </Grid>
          <H2>Source compared with published knowledge</H2>
          <Table headers={["Measure", "Independent source", "Published graph"]} rows={[
            ["Component directories", "12", "0 Module records"],
            ["RPC services and methods", "9 services, 15 methods", "0 operations"],
            ["Release Deployment objects", "12", "0 workload nodes"],
            ["Sampled checkout calls", "4", "0 call edges"],
            ["Evidence digests", "7 direct matches, 2 after permission redaction", "9 evidence records"],
          ]} />
          <Text tone="secondary">Source: the pinned Git tree, published canonical graph and independent-score.json.</Text>
        </Stack>
      )}
      {view === "Workflow" && (
        <Stack gap={14}>
          <H2>Operator and engine decisions</H2>
          <Table headers={["Stage", "Observed result"]} rows={[
            ["Empty workspace", "URL and objective only. KGE asked for mode."],
            ["Operator input", "Deterministic mode, approved exact pin, local checkout and binding."],
            ["KGE discovery", "362 inventoried files and 7 Gradle, Go and npm manifest candidates."],
            ["Readiness", "Blocked until approval and local binding. One INITIAL job when ready."],
            ["Publication", "Rejected before approval. Published after separate reviewer approval."],
          ]} />
          <Grid columns={3} gap={12}>
            <Stat value="8.781 s" label="Generation and staging" />
            <Stat value="17.758 s" label="Total across 28 observed CLI calls" />
            <Stat value="0" label="Model calls and tokens" />
          </Grid>
        </Stack>
      )}
      {view === "Context" && (
        <Stack gap={14}>
          <H2>Objective retrieval</H2>
          <Table headers={["Question", "Result"]} rows={[
            ["Generate application knowledge", "Blocked: objective unsupported"],
            ["Trace checkout to payment and shipping", "Blocked: objective unsupported"],
            ["List build and dependency facts", "CI clarification. One selected result returned 8 evidence records."],
            ["List services and workloads", "Ambiguous CI choices. No workload evidence."],
            ["Find @grpc/grpc-js declaration", "Blocked despite a published dependency."],
          ]} />
          <Text>Priorities are evidence-backed module approval, bounded gRPC and workload extraction, and exact objective matching for published packages.</Text>
        </Stack>
      )}
      {view === "Next experiment" && (
        <Stack gap={12}>
          <H2>Apache Fineract and Mifos</H2>
          <Text>Pin a compatible public pair. Start URL-only, ingest either order and verify selected client, loan and authentication paths independently.</Text>
          <Text>Withhold provider links until separately approved. Then attach a fictional app code, two Journeys and separate Discoveries. Compare graph digests, stable IDs, evidence, reuse and scoped refresh.</Text>
        </Stack>
      )}
      <Divider />
      <Text tone="secondary">Source pin c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712</Text>
    </Stack>
  );
}
