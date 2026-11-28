# Registry pull settlement standard

This standard settles the artifact pulls that the registry's mirrors serve to tenants. One extract holds five workload files of pulls and the files they are settled against; each workload is settled on its own. Terms of the mirror fleet (true instant, byte unit, stale policy, pool) are defined in `mirror_fleet.md`. The report layout is in `schema.md`. Sections appear in alphabetical order.

## Band

The rate card (`rules.json`, key `bands`) divides the UTC day into tariff bands. Each band has a name (`band`), a start `from` and an end `to`, both written `HH:MM:SS` of the UTC day with `24:00:00` standing for the end of the day, and a `multiplier` written as a decimal. The bands follow one another without gap or overlap, the first starting at `00:00:00` and the last ending at `24:00:00`. A band contains every time of day after its start up to and including its end, so a pull whose time of day falls exactly on the boundary between two bands belongs to the band that ends there, and a pull at exactly `00:00:00` belongs to the band that ends at `24:00:00`. A pull's band is decided by the time of day of its true instant.

## Billing order

Within a workload, pulls are settled one after another in billing order: by true instant ascending, and among pulls with the same true instant by pull number ascending. The pull number is the integer after `PL-` in the pull id, compared as an integer.

## Byte size

A pull's size in bytes follows the byte unit of the mirror that served it.

## Cache class

Each pull is billed in class `HIT` or class `MISS`. A pull whose `cache_status` is `HIT` or `MISS` is billed in that class. A pull whose `cache_status` is `STALE` is billed in the class that the stale policy of its mirror names.

## Charge

The charge of a pull, in integer micro-units, is its size in bytes divided by 1048576, times the rate its plan sets for its cache class, times the multiplier of its band, times the factor of its egress tier, computed exactly and then rounded once to the nearest integer, a value exactly halfway rounding up. The rates in the rate card (`plans`, a rate in micro-units per mebibyte for each class of each plan) are integers.

## Checksum

The checksum of a workload starts at 0. Taking the pulls in billing order, with position 1 for the first, each pull replaces the checksum with (checksum times 1315423911, plus the pull's charge times its position, plus its pull number) modulo 4294967296.

## Cost estimate

The estimated credits of a workload are `cpu_unit_cost` times the workload's pull count plus `memory_mb_cost` times `memory_mb`, with the costs taken from `cost_model.json` as decimals and `memory_mb` from `hardware_profile.json`, rounded once to 6 decimal places, a value exactly halfway rounding up.

## Data-quality counts

For each workload: the tenant aliases are the pulls whose `tenant` field differs from its canonical tenant id; the kibibyte pulls are the pulls served by a mirror whose byte unit is `KiB`; the stale pulls billed as miss are the `STALE` pulls billed in class `MISS`; the boundary pulls are the pulls whose true instant has a time of day equal to the start of a band.

## Egress tier

The rate card key `egress_tiers` lists tiers in ascending order of `from_mib`, the first at 0, each with a `factor` written as a decimal. For each tenant and each UTC day of true instants, a running byte total starts at 0 at the start of the day and grows by each of that tenant's pulls of that day in billing order. A pull's egress tier is the last tier whose `from_mib` times 1048576 is at most the running total before the pull is added; tier indexes count from 0.

## Plan and region

`tenants.csv` holds tenant records, columns `tenant`, `region`, `plan`, `effective_from`, in no particular order. A record takes effect at its `effective_from` instant (UTC, `YYYY-MM-DDTHH:MM:SSZ`) and stays in force until the tenant's next record takes effect. A pull is settled under the record of its tenant in force at the pull's true instant, which includes a record whose `effective_from` equals that instant. That record gives the pull's region and plan.

## Review list

A tenant is on the review list when its charges in the band named by `review_band` in `thresholds.json`, summed over all five workloads, are at least the share `review_share` (a decimal) of its charges summed over all five workloads, and the latter sum is above zero.

## Scenario metrics

For each workload: the total charge is the sum of its pulls' charges; the mean charge is the total charge divided by the pull count, rounded once to 3 decimal places with a value exactly halfway rounding up, and `0.000` for a workload without pulls; the top tenant is the first tenant of the top-tenant list, or none when the list is empty; the peak band is the band with the greatest charge, the earliest band in rate-card order among equal charges.

## Tenant identity

Tenant ids in `tenants.csv` are canonical: lowercase, without surrounding spaces. The `tenant` field of a pull names its tenant after removing surrounding spaces and lowercasing.

## Top tenants

The top-tenant list of a workload holds the tenants with the greatest total charge in that workload, at most `top_n` of them (`rules.json`), ordered by total charge descending and tenant id ascending.

## Workloads

The five workloads are named `visible`, `peak`, `steady`, `burst` and `latency`, held in the files `events.csv`, `workload_peak.csv`, `workload_steady.csv`, `workload_burst.csv` and `workload_latency.csv`. Each workload file has the columns `pull_id`, `mirror_id`, `stamped_at`, `tenant`, `package`, `bytes`, `cache_status`, one line per pull, in no particular order. `stamped_at` is the serving mirror's stamp, `YYYY-MM-DDTHH:MM:SSZ`. `cache_status` is `HIT`, `MISS` or `STALE`. Every pull of a workload is settled. The rate card `rules.json` names its companion files under key `files`, relative to its own folder.
