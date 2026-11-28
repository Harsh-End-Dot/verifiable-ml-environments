# Hodoscope run reduction standard

This standard governs how one run of the muon hodoscope is reduced. The record dictionary describes the files and their columns; the report layout describes the reports. Sections are in alphabetical order.

## Bands

A counted hit belongs to band `low` when its energy is below the first band edge, to band `mip` when its energy is at or above the first edge and below the second, and to band `shower` when its energy is at or above the second edge. The edges are given in keV; one keV is 1000000 micro-keV.

## Calibration

Gain epochs are given per run and layer. An epoch is in force from its `effective_from` instant, which it includes, until the next epoch of the same layer in the same run begins. Every layer has an epoch beginning at instant 0 in every run.

## Checksum

The run checksum folds the counted hits taken in reference order: by instant, then by hit number, the integer written after `H-` in the hit id. It starts at 0. For the k-th hit in that order, counting k from 1, it becomes the previous checksum times 1000003, plus the hit's energy times k, plus the hit number, all modulo 4294967296.

## Clock

Instants are whole seconds on the reference clock, counted from the start of the run. Each panel stamps its hits and its PPS pulses with its own clock. A panel's clock offset is its clock reading minus the reference clock reading at the same moment. It is a whole number of seconds from -19 to 19 and is fixed for the run.

A hit's instant is its stamp minus its panel's clock offset, except for a hit whose stamp the record dictionary marks as taken on the reference clock: that stamp is the hit's instant as it stands.

## Counting

A hit whose instant lies in a veto window of its panel's crate is vetoed, whatever its flag. A hit that is not vetoed and carries the flag `noisy` is a noisy hit. Every other hit is a counted hit. Only counted hits carry energy into totals, bands, the ranking and the checksum.

## Crate tally

A crate tally row gives, for one run, crate and reference second, the number of hits of the crate's panels with instants in that second that the crate read out. Hits flagged `resync` are not read out through the crate and never enter a tally. Readout can lose hits to dead time, so a tally can be lower than the number of the crate's hits in that second; it is never higher. A second in which the crate read out no hit has no tally row.

## Energy

A hit's energy, in micro-keV, is its adc reading minus its panel's pedestal, taken as zero when that difference is negative, multiplied by the gain in force for its panel's layer at the hit's instant and by the scale the rules file gives for that layer. The product is rounded to a whole number of micro-keV, halves rounding up.

## PPS pulses

A PPS pulse row gives, for one run and one panel, the stamp the panel's clock put on a pulse and the reference second at which the same pulse was emitted. Panels that receive no pulses have no PPS rows.

## Ranking

Panels rank by counted energy, the larger first. Panels of equal counted energy rank by panel id in text order. Every panel with at least one hit in the run takes part, including panels whose counted energy is zero. The ranking that is reported holds the first `top_n` panels of this order, or all of them when fewer take part.

## Run scope

Every row of an events file belongs to the same run. The companion files hold rows of several runs; the reduction of a run uses only the companion rows that carry its run id.

## Vetoes

A veto window belongs to one run and one crate. It covers every instant from its start to its end, both ends included.
