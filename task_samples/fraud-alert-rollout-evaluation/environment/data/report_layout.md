# Report layout

The program writes thirteen reports into OUT_DIR. Every `.json` report is a JSON object written as Python's `json.dumps(value, indent=2, sort_keys=True)` writes it, followed by one newline. `normalized.jsonl` holds one JSON object per line, serialized with keys sorted and the separators `","` and `":"`, each line ending in a newline. Every count, amount and ppm value is a JSON integer; a ppm value with a zero denominator is `null`. Every instant is written `YYYY-MM-DDTHH:MM:SSZ`. Text values are written in their compared form.

After writing, the program prints one line per report to standard output, in the order the reports are listed below: the report's file name, one space, and the report's size in bytes as a decimal integer.

## normalized.jsonl

One line per accepted scoring, ordered by true instant and then by `event_id` compared as text. Keys: `account_id` (the resolved account), `amount_cents`, `decision`, `event_id`, `fraud_cents` (from the label), `label`, `model_version`, `node_id`, `outcome`, `pool_id`, `product_code`, `region`, `score` (an integer), `segment`, `true_utc` (the true instant).

## summary.json

Keys: `alerts`, `by_model_version`, `caught_cents`, `dollar_recall_ppm`, `events`, `fn`, `fp`, `fraud_cents`, `period_end`, `period_start`, `precision_ppm`, `recall_ppm`, `segments_in_scope`, `suppressed`, `tn`, `tp`.

`events` is the number of accepted scorings; `alerts` and `suppressed` count decisions; `tp`, `fp`, `fn` and `tn` count outcomes; the ppm values and the cents follow the metrics section of the standard; all of them cover every accepted scoring. `period_start` and `period_end` repeat `period.json`. `segments_in_scope` lists the in-scope segments in the order consumer, corporate, enterprise, smb. `by_model_version` maps `<pool_id>/<model_version>` for every version that scored at least one accepted scoring to an object with `alerts`, `events`, `fn`, `fp`, `suppressed`, `tn` and `tp` over that version's accepted scorings.

## data_quality.json

Keys: `duplicate_rows`, `late_label_entries`, `reconciliation`, `rejected_by_reason`, `rejected_rows`, `rows_read`, `unmatched_label_entries`.

`rows_read` is the number of data rows in `score_events.csv`. `rejected_by_reason` maps each defect name of the rejections section (all five, zero included) to its count. `reconciliation` is an object with `accepted_events`, `duplicate_rows`, `product_event_total` (the sum of `events` over the product report), `region_event_total` (the sum of `events` over the region reports), `rejected_rows`, `rows_read`, and `residual`, which is `rows_read` minus `accepted_events`, `rejected_rows` and `duplicate_rows`.

## product_summary.json

Key `products`: a list with one object per product of `card_products.csv`, ordered by `product_code` compared as text, each with `alerts`, `dollar_recall_ppm`, `events`, `fn`, `fp`, `precision_ppm`, `product_code`, `product_name`, `recall_ppm` and `tp` over the product's accepted scorings.

## region_central.json, region_east.json, region_north.json, region_south.json, region_west.json

An in-scope region's report holds `accounts` (the number of distinct resolved accounts among its accepted scorings), `alerts`, `caught_cents`, `dollar_recall_ppm`, `events`, `fn`, `fp`, `fraud_cents`, `in_scope` (true), `precision_ppm`, `recall_ppm`, `region`, `suppressed`, `tn` and `tp` over the region's accepted scorings. A region that is not in scope has a report holding only `in_scope` (false) and `region`.

## segment_consumer.json, segment_corporate.json, segment_enterprise.json, segment_smb.json

The same keys as a region report, with `segment` in place of `region`, over the segment's accepted scorings. A segment that is not in scope has a report holding only `in_scope` (false) and `segment`.
