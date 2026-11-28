# Mirror fleet record dictionary

This dictionary describes the mirror fleet of the package registry: the mirror register, the clock probes, the front-door tally and the clock register export. The settlement standard (`settlement_standard.md`) refers to the terms defined here.

## Byte unit

Column `byte_unit` of the mirror register. A mirror whose byte unit is `B` writes the `bytes` field of its pulls in bytes. A mirror whose byte unit is `KiB` writes the `bytes` field in kibibytes, so the pull's size in bytes is that field times 1024. The byte unit of a mirror never changes.

## Clock offset

Every mirror stamps each pull with its own clock, in whole seconds of UTC as that clock reads them. Mirror clocks are disciplined to run at a fixed offset from the fleet reference clock. A mirror's clock offset is the mirror clock's reading minus the reference clock's reading at the same moment, in whole seconds; it is an integer from -19 to 19 inclusive. A positive offset means the mirror clock runs ahead of the reference clock.

## Clock probes

File `clock_probes.csv`, one line per probe, columns `probe_id`, `mirror_id`, `reference_at`, `mirror_reading`. A probe reads a mirror's clock at one moment: `reference_at` is that moment on the reference clock and `mirror_reading` is what the mirror clock read at that moment. Both are UTC instants written `YYYY-MM-DDTHH:MM:SSZ`. Only mirrors whose `probed` column is `yes` are probed. Lines appear in no particular order.

## Clock register export

File `mirror_clock_register_final.json`: an export from the fleet clock register, an object with keys `register`, `status` and `offsets_s`, where `offsets_s` maps mirror ids to integers.

## Front-door tally

File `frontdoor_tally.csv`, columns `workload`, `pool`, `second`, `forwarded`. Every pull a mirror serves passes through the front door of the mirror's pool, which forwards it within the reference-clock second that is the pull's true instant. The front door keeps one counter per workload file, pool and reference second: `workload` is the file name of the workload the pull belongs to, `pool` is the pool, `second` is the reference second written `YYYY-MM-DDTHH:MM:SSZ`, and `forwarded` is the counter's final value, a positive integer. A second whose counter ended at zero has no line. A counter can miss a forwarded pull, so `forwarded` may be lower than the number of pulls the pool served in that second; it never counts a pull that was not served, so it is never higher. Lines appear in no particular order.

## Mirror register

File `mirror_register.csv`, one line per mirror, columns `mirror_id`, `pool`, `site`, `probed`, `stale_policy`, `byte_unit`, `nominal_offset_s`.

- `mirror_id`: the mirror's id, as written in the `mirror_id` column of every workload file and of the probes.
- `pool`: the front-door pool the mirror belongs to.
- `site`: the site code of the mirror's data centre.
- `probed`: `yes` or `no`, whether the mirror is probed.
- `stale_policy`: see Stale policy.
- `byte_unit`: see Byte unit.
- `nominal_offset_s`: the clock offset entered for the mirror when it was commissioned.

## Stale policy

Column `stale_policy` of the mirror register, `refetch` or `revalidate`. A mirror whose policy is `refetch` answers a stale cache entry by fetching the artifact from the upstream registry again, so a `STALE` pull it serves is billed in class `MISS`. A mirror whose policy is `revalidate` answers it by confirming the cached copy with the upstream registry, so a `STALE` pull it serves is billed in class `HIT`.

## True instant

The true instant of a pull is its `stamped_at` value minus the clock offset of the mirror that stamped it, in whole seconds. It is the pull's instant on the reference clock.
