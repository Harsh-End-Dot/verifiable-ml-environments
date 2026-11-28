# Fraud alert evaluation standard

This standard governs how one period of scoring-fleet exports is evaluated. Its sections are in alphabetical order. The record dictionary gives the columns of every file, and the fleet annex governs node clocks and true instants.

## Accounts

A score row names its account through `account_ref`. The reference is resolved at the scoring's true instant. Among the rows of `account_aliases.csv` for that reference whose effective instant is at or before the true instant, the row with the latest effective instant names the account; an alias row takes effect at its effective instant, which it includes. A reference with no such alias row names the account whose `account_id` equals the reference. A scoring whose reference names no account listed in `accounts.csv` is an orphan. The region and the segment of a scoring are those of the account it resolves to.

## Alerts

A score is an alert candidate when it is strictly greater than the threshold of the model version that scored it. A score equal to that threshold is not a candidate.

Every accepted scoring receives exactly one decision: `alert`, `suppressed` or `clear`. A scoring that is not a candidate is `clear`. A candidate is `suppressed` when its account is cooling down at the scoring's true instant, and `alert` otherwise.

## Cooling down

An account is cooling down while a cooling-down span opened by one of its alerts is running. The span an alert opens is defined with the `cooldown_s` column in the record dictionary. A suppressed candidate opens no span. Decisions are made in order of true instant, and scorings that share a true instant are taken in order of `event_id` compared as text.

## Duplicates

Score rows that share an `event_id` describe one scoring. The row with the highest `attempt` governs; every other row of that `event_id` is a duplicate row and takes no further part.

## Labels

The label journal records chargeback outcomes. An entry counts only when it is recorded strictly before the label cutoff in `period.json`; every other entry is a late entry. Counting entries are applied in order of `recorded_utc`, and entries that share a recorded instant are applied in order of `entry_id` compared as text. A `confirm` or `reinstate` entry sets the scoring's label to `fraud`, with that entry's `fraud_cents`. A `reverse` entry sets the label back to `legit`. A scoring that no counting entry names is `legit`, with `fraud_cents` 0. A counting entry whose `event_id` is not an accepted scoring is an unmatched entry.

## Metrics

The outcome of an accepted scoring is `tp` for an alert labelled `fraud`, `fp` for an alert labelled `legit`, `fn` for a scoring that is not an alert and is labelled `fraud`, and `tn` for a scoring that is not an alert and is labelled `legit`.

For any group of accepted scorings, `fraud_cents` is the sum of their `fraud_cents` and `caught_cents` is that sum over the group's `tp` scorings. Precision is `tp / (tp + fp)`, recall is `tp / (tp + fn)` and dollar recall is `caught_cents / fraud_cents`. Each is reported in parts per million: the ratio times 1000000, rounded to the nearest whole number, with an exact half rounded to the even neighbour. A ratio whose denominator is 0 is reported as null.

## Model versions

The model version that scores a scoring is the version of the scoring node's pool with the latest effective instant at or before the scoring's true instant. A version takes effect at its effective instant, which it includes. A scoring whose true instant is earlier than every effective instant of its pool has no model.

## Rejections

Only governing rows are checked. A governing row is rejected when it has one or more of these defects:

- `bad_score`: the trimmed score is not a whole number from 0 to 999 written in decimal digits only;
- `no_model`: the scoring has no model;
- `orphan_account`: the scoring is an orphan;
- `unknown_node`: the node is not listed in `nodes.csv`;
- `unknown_product`: the product code is not listed in `card_products.csv`.

A row whose node is unknown has no true instant, so it is not checked for `no_model` or `orphan_account`. A rejected row counts once among the rejected rows and once under each of its defects. Every governing row that is not rejected is an accepted scoring, and only accepted scorings are evaluated.

## Scope

Every region and every segment report is written. A region is in scope when at least one accepted scoring resolves to it. A segment is in scope when the number of accepted scorings that resolve to it is at least `segment_min_events` in `period.json`.

## Text values

Region and segment values are compared after trimming and lower-casing. Product codes are compared after trimming and upper-casing. Every other identifier is compared after trimming. Every instant is a UTC instant written `YYYY-MM-DDTHH:MM:SSZ`.
