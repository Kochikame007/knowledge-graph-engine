import { Grid, H1, H2, Stack, Stat, Text } from "cursor/canvas";

export default function PaymentImpactGate() {
  return <Stack gap={16}>
    <H1>Payment contract impact</H1>
    <Grid columns={2} gap={12}>
      <Stat label="Adaptive gate" value="Blocked" />
      <Stat label="Deterministic gate" value="Insufficient knowledge" />
    </Grid>
    <H2>Published evidence</H2>
    <Text>KGE retrieved the payment application and its module, build definition, and 13 declared library dependencies. The containment evidence cites four source paths.</Text>
    <H2>Missing impact paths</H2>
    <Text>Search found no payment interface, Charge operation or ChargeRequest schema. Typed traversal found no consumer path to checkout. The relationship between the applications is shared repository containment.</Text>
    <H2>Adaptive execution blocker</H2>
    <Text>The configured adapter contract requires an approved KGE-compatible HTTPS endpoint. Native Ollama HTTP and chat payloads require a gateway that preserves separate acquisition and verification roles.</Text>
    <Text tone="secondary">Source: KGE-GATE-01 authorized query trace and BENCH-02R host integration probe.</Text>
  </Stack>;
}
