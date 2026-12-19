Restricted-band and general-limit text that `spec/regulatory.md` leaves out, quoted as published. Added by `brd-10` step 4 (SPR-03).

Nothing here is interpreted: which rule applies to this radar is the user's to state (spec-01 "Out of scope", `brd-11`).
The quotes are what a "if this rule applies" row of `analysis/spurs/` needs and `spec/regulatory.md` does not give.

Source: Cornell LII mirror of the eCFR, `https://www.law.cornell.edu/cfr/text/47/15.205`, `.../15.209`, `.../15.247`,
`.../15.249`, fetched 2026-12-19. The mirror's amendment history for 15.205 ends at 91 FR 3069 (Jan. 26, 2026), so the
text is current to that date for 15.205; for 15.247 it ends at 85 FR 18149 (Apr. 1, 2020) and for 15.249 at 77 FR 4914 (Feb. 1, 2012).
The eCFR is the official text and was not read: confirm against it (https://www.ecfr.gov/current/title-47/section-15.205 and the
other three sections) before relying on any figure.

## What `spec/regulatory.md` omits

Its excerpt of 15.247(d) stops after the 30 dB sentence ("full text at the source") and leaves out the last two sentences of
(d). They decide the row for the 2nd harmonic (11.6 GHz), which is inside a restricted band (below).

## FCC 47 CFR 15.247(d), the sentences after the 20 dB / 30 dB rule

- "Attenuation below the general limits specified in § 15.209(a) is not required. In addition, radiated emissions which fall in
  the restricted bands, as defined in § 15.205(a), must also comply with the radiated emission limits specified in § 15.209(a)
  (see § 15.205(c))."

## FCC 47 CFR 15.205 "Restricted bands of operation."

- (a) "Except as shown in paragraph (d) of this section, only spurious emissions are permitted in any of the frequency bands
  listed below:" The table's GHz column includes "10.6-12.7", "13.25-13.4", "14.47-14.5", "15.35-16.2" and "17.7-21.4"
  (and "4.5-5.15", "5.35-5.46", "7.25-7.75", "8.025-8.5", "9.0-9.2", "9.3-9.5").
  So 11.6 GHz (2 x 5.8 GHz) is inside 10.6-12.7 GHz; 17.4 GHz (3 x 5.8 GHz) is in none of them (it lies between 15.35-16.2 and 17.7-21.4 GHz).
- (b) "Except as provided in paragraphs (d) and (e) of this section, the field strength of emissions appearing within these frequency
  bands shall not exceed the limits shown in § 15.209. At frequencies equal to or less than 1000 MHz, compliance with the limits in
  § 15.209 shall be demonstrated using measurement instrumentation employing a CISPR quasi-peak detector. Above 1000 MHz, compliance
  with the emission limits in § 15.209 shall be demonstrated based on the average value of the measured emissions. The provisions in
  § 15.35 apply to these measurements."
- (c) "Except as provided in paragraphs (d) and (e) of this section, regardless of the field strength limits specified elsewhere in
  this subpart, the provisions of this section apply to emissions from any intentional radiator."

## FCC 47 CFR 15.209 "Radiated emission limits; general requirements."

- (a) The table: "Above 960 | 500 | 3" (field strength in microvolts/meter at a measurement distance of 3 meters).
- (d) "The emission limits shown in the above table are based on measurements employing a CISPR quasi-peak detector except for the
  frequency bands 9-90 kHz, 110-490 kHz and above 1000 MHz. Radiated emission limits in these three bands are based on measurements
  employing an average detector."

The arithmetic (this repository, not the text): 500 microvolts/meter at 3 m, free space, is an EIRP of (E d)^2 / 30 =
(500e-6 x 3)^2 / 30 W = -41.25 dBm, the same figure as the harmonic limit of 15.249(a). Average detector above 1000 MHz.

## FCC 47 CFR 15.247(b)(3), (b)(4) and (c)(1)(ii), the fundamental

- (b)(3) "For systems using digital modulation in the 902-928 MHz, 2400-2483.5 MHz, and 5725-5850 MHz bands: 1 Watt." (in `spec/regulatory.md`)
- (b)(4) "The conducted output power limit specified in paragraph (b) of this section is based on the use of antennas with directional
  gains that do not exceed 6 dBi. Except as shown in paragraph (c) of this section, if transmitting antennas of directional gain
  greater than 6 dBi are used, the conducted output power from the intentional radiator shall be reduced below the stated values in
  paragraphs (b)(1), (b)(2), and (b)(3) of this section, as appropriate, by the amount in dB that the directional gain of the
  antenna exceeds 6 dBi."
- (c)(1)(ii) "Systems operating in the 5725-5850 MHz band that are used exclusively for fixed, point-to-point operations may employ
  transmitting antennas with directional gain greater than 6 dBi without any corresponding reduction in transmitter conducted output power."
  (c)(1)(iii) says fixed point-to-point "excludes the use of point-to-multipoint systems, omnidirectional applications, and multiple
  co-located intentional radiators transmitting the same information."

## FCC 47 CFR 15.249(a) (confirmed against the mirror)

- Table, 5725-5875 MHz: "Field strength of fundamental (millivolts/meter)" 50; "Field strength of harmonics (microvolts/meter)" 500; at 3 m (15.249(c)).
