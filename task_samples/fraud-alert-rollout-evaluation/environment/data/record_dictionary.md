# Record dictionary

Every file is UTF-8 text. Comma-separated files have one header row and no quoting.

## account_aliases.csv

- `account_ref`: a reference that may appear in score rows.
- `account_id`: the account the reference names from the effective instant on.
- `effective_utc`: the instant the alias row takes effect.

## accounts.csv

- `account_id`: the account.
- `region`: one of central, east, north, south, west.
- `segment`: one of consumer, corporate, enterprise, smb.
- `opened_on`: the date the account was opened.

## card_products.csv

- `product_code`: the card product.
- `product_name`: its display name.
- `network`: the card network.

## clock_probes.csv

- `probe_id`: the probe.
- `node_id`: the probed node.
- `sent_utc`, `received_utc`, `node_reading`: as the fleet annex defines them.

## feature_fetch_tally.csv

- `pool_id`: the pool.
- `minute_utc`: the first second of the minute.
- `fetches`: the number of fetches the pool's nodes made in that minute.

## label_journal.jsonl

One JSON object per line with the keys `entry_id`, `event_id`, `action` (one of confirm, reverse, reinstate), `recorded_utc` and, on confirm and reinstate entries only, `fraud_cents`, a whole number of US cents.

## model_rollout.csv

- `pool_id`: the pool.
- `model_version`: the version name, unique within the extract.
- `effective_utc`: the instant the version takes effect for the pool.
- `threshold`: the version's alert threshold in score points, always a multiple of 5.
- `cooldown_s`: the length of the cooling-down span that an alert raised under this version opens, a whole number of minutes written in seconds. The span starts at the alert's true instant, which it includes, and ends `cooldown_s` seconds later, an instant it excludes. A version whose `cooldown_s` is 0 opens no span.

## node_clock_register_final.json

A JSON object with `as_of`, `authoritative`, `register` and `offsets_s`, the last mapping each node to an offset in seconds.

## nodes.csv

- `node_id`: the node.
- `pool_id`: its pool.
- `rack`: its rack.
- `commissioned_on`: its commissioning date.
- `nominal_offset_s`: the clock offset measured when the node was commissioned.

## period.json

A JSON object with `period_start` and `period_end` (the period's first instant and the instant after its last), `label_cutoff`, and `segment_min_events`, a whole number.

## score_events.csv

- `event_id`: the scoring.
- `node_id`: the node that scored it.
- `node_stamp`: the node's clock when it scored.
- `attempt`: the transmission attempt, a whole number from 1.
- `account_ref`: the account reference.
- `product_code`: the card product.
- `amount_cents`: the authorisation amount, a whole number of US cents.
- `score`: the fraud score in score points.
