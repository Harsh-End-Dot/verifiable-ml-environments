# Scoring fleet annex

## Nodes and pools

Every scoring node belongs to one pool, as `nodes.csv` lists. Each pool runs its own model rollout. A node that `nodes.csv` does not list belongs to no pool.

## Node clocks

Every node stamps each score with its own clock. A node's clock offset is the whole number of seconds by which its clock reads ahead of fleet time, negative when it reads behind. A node's offset lies between -19 and 19 seconds inclusive and is fixed for the period.

The true instant of a scoring is its `node_stamp` minus the offset of the node that stamped it. Every rule that speaks of a scoring's instant means its true instant.

## Clock probes

The fleet probes nodes from time to time. A probe sends a time request at `sent_utc` and receives the node's answer at `received_utc`, both in fleet time. The node answered at a fleet instant from `sent_utc` to `received_utc` inclusive, and `node_reading` is what its clock read when it answered.

## Feature fetches

Every scoring fetches its account's features exactly once, at its true instant, whether or not its score row is later accepted for evaluation. Rows that share an `event_id` are one scoring and make one fetch. The feature store keeps a tally, `feature_fetch_tally.csv`, of the fetches made by each pool's nodes in each minute of fleet time. A minute runs from its first second, which `minute_utc` gives, up to the first second of the next minute, which it excludes. A minute in which a pool made no fetch has no row. Scorings from a node that belongs to no pool appear in no tally.

## Clock records

`nodes.csv` carries each node's commissioning offset, and `node_clock_register_final.json` is the export of the clock register kept by fleet operations, dated by its `as_of` instant.
