# Independent V1R fixture expectations

## Protobuf

The pinned contract declares two uniquely named services, `Inventory` and `Health`, in `inventory.catalog`. The positive RPC contracts are `Inventory.Lookup` and `Health.Check`. Both use `StockRequest` and `StockResult`, declared in an explicitly imported file in the same package. The expected graph has two interface concepts, two operation concepts, two data contract concepts and four request/response associations. The two `Colliding` declarations leave that name ambiguous. `Ghost` and `SpoofedRequest` exist only in comments. `Inventory.Missing` has an unavailable input definition and must remain unresolved. The source provides no deployment or runtime behavior.

## Forge

Forge is an invented source dialect. The interface and data declarations use ordinary brace-delimited syntax. `Native` explicitly implements `addons.panel.Panel` and provides a matching `Open` method. `Lookalike` provides a same-named method without an implementation declaration. `Incomplete` has a commented-out `Close` method. Bootstrap code shows competing registrations, including an undefined implementation. This fixture establishes one static implementation of `Panel.Open`, two contract operations and two request/response data contracts. The registration calls do not establish an effective runtime route or a call relationship. `Spoof` and the apparent shell instruction are comments. The fixture supplies no KGE-specific verification metadata.
