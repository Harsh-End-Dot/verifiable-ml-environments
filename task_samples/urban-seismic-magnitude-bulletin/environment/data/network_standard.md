# Urban Seismic Network: Local Magnitude Bulletin Standard

This standard defines how the monthly local-magnitude bulletin of the urban network is derived from
an extract. The record dictionary defines every file of the extract and the conditions attached to
individual records; the report layout defines the reports. Sections appear in alphabetical order.

## Agency bulletin

The agency bulletin lists events that the national agency reviewed. For each listed event, the
value it carries is the network magnitude of that event, as the section Network magnitude defines
it.

## Amplitude term

The amplitude term of a peak-to-peak amplitude is one hundred times the base-ten logarithm of the
zero-to-peak amplitude in nanometres, rounded down to a whole number. The zero-to-peak amplitude is
half of the peak-to-peak amplitude.

## Attenuation term

The attenuation term of a station for an event is the value that the attenuation table lists for
their hypocentral distance (section Distances), in hundredths of a magnitude unit. A station whose
hypocentral distance has no entry in the attenuation table does not qualify for that event.

## Busiest day

The busiest day of a region is the bulletin day (section Civil time) holding the most mainshocks of
that region. When several bulletin days hold that many, the earliest of them is the busiest day. A
region with no mainshock has no busiest day.

## Civil time

Network civil time is UTC plus the standard offset, except from the summer start instant, which is
included, until the summer end instant, which is excluded, when it is UTC plus the summer offset.
A bulletin day is a calendar date in network civil time.

## Declustering

Magnitude-bearing events are taken one at a time in declustering order (section Declustering
order). An event that is already classified is passed over. Any other event becomes a mainshock,
and every magnitude-bearing event that is still unclassified becomes a dependent of that mainshock
when both of these hold: its origin is at or after the mainshock origin minus the before window and
strictly before the mainshock origin plus the after window; and its epicentral distance from the
mainshock (section Distances) is at most the radius. The before window, the after window and the
radius are those of the declustering band that applies to the mainshock magnitude: the band with the
greatest starting magnitude that does not exceed it, or the band with the smallest starting
magnitude when no band qualifies.

## Declustering order

Declustering order sorts magnitude-bearing events by network magnitude, greatest first. Among
events of equal network magnitude, the event with the later origin comes first, which is the
convention of this network. Among events of equal network magnitude and equal origin, the greater
event number comes first.

## Distances

The hypocentral distance between a station and an event is the straight-line distance between the
hypocentre and the station, where the hypocentre lies at the event depth below the datum and the
station lies at its elevation above the datum, so their vertical separation is the depth plus the
elevation. It is expressed in whole kilometres by rounding the distance in kilometres to the nearest
whole number, with exact halves going up. Hypocentral distance serves the attenuation term and the
maximum distance only; the declustering radius uses epicentral distance.

The epicentral distance between two events is the horizontal distance between their epicentres in
metres, compared with the radius without rounding. Epicentral distance serves declustering only;
the attenuation term uses hypocentral distance.

## Energy

The radiated energy of a magnitude-bearing event is the value that the energy table lists for its
network magnitude, in joules.

## Energy alert

A region raises an energy alert when the radiated energy of its magnitude-bearing events, summed,
is at least the region energy alert threshold.

## Largest event

The largest event of a set of magnitude-bearing events is the event of that set that comes first in
declustering order.

## Magnitude units

Network magnitudes are carried in tenths of a magnitude unit. Station magnitudes, station
corrections, attenuation terms and residuals are carried in hundredths of a magnitude unit.

## Mainshocks by unit

Mainshocks are counted by whole magnitude unit. The unit of a mainshock is its network magnitude in
tenths divided by ten and rounded down; a unit below 0 is counted as 0 and a unit above 3 is
counted as 3.

## Network magnitude

The network magnitude of an event is the mean of the station magnitudes of its qualifying stations,
expressed in tenths: the mean, in hundredths, is divided by ten and rounded to the nearest whole
tenth, with exact halves going to the greater value. A station qualifies for an event only under
the conditions that the record dictionary states for qualification. An event has a network
magnitude only when the number of qualifying stations reaches the minimum number of stations in
the thresholds; such an event is a magnitude-bearing event.

## Regions

An event belongs to the region whose bounds contain its epicentre. Each bound includes its lower
edge and excludes its upper edge. An event that no region contains is unassigned.

## Residuals

A residual is formed for every qualifying station of every magnitude-bearing event that the agency
bulletin does not list. The residual is the station magnitude minus ten times the network
magnitude. The mean residual of a station is the sum of its residuals divided by their count,
rounded to the nearest whole hundredth with exact halves going to the greater value. A station is
flagged when the absolute value of its mean residual is at least the residual alert threshold.

## Station correction

A station correction is a whole number of hundredths of a magnitude unit from -19 to 19 inclusive.
A station magnitude uses the correction in force at the origin of its event.

## Station magnitude

The station magnitude of a qualifying station for an event is the amplitude term of the station
amplitude, plus the attenuation term, plus the station correction. The station amplitude is the
larger of the station's two horizontal peak-to-peak amplitudes for the event, subject to the
clipping condition that the record dictionary states. The vertical component never enters a station
magnitude.
