Regulatory text for the 5.725 to 5.875 GHz band, quoted as published. spec-01 step 1.

Nothing here is interpreted: which rule applies to this radar, whether an FMCW sweep counts as "digital modulation",
what the duty cycle is, and what the compliance position is are the user's to state (spec-01 "Out of scope"). The
arithmetic that sets the configured sweep and power beside these numbers is in
`archive/analysis/30_requirements/capability/ism_band.csv` and `power_vs_quoted_limits.csv`.

How it was fetched (2026-12-08): the eCFR service refused scripted requests (HTTP 406), so the FCC text is from the
Cornell LII mirror of the eCFR, `https://www.law.cornell.edu/cfr/text/47/15.247` and `.../15.249`; its amendment history
for 15.247 ends at 85 FR 18149 (Apr. 1, 2020) and for 15.249 at 77 FR 4914 (Feb. 1, 2012). The ETSI text is from the
published PDF `https://www.etsi.org/deliver/etsi_en/300400_300499/300440/02.01.01_60/en_300440v020101p.pdf`
(V2.1.1, 2017-03). Newer versions of either may exist; the user should confirm the current text before relying on it.

## FCC 47 CFR 15.247 "Operation within the bands 902-928 MHz, 2400-2483.5 MHz, and 5725-5850 MHz."

- (a) "Operation under the provisions of this Section is limited to frequency hopping and digitally modulated intentional
  radiators that comply with the following provisions:"
- (a)(2) "Systems using digital modulation techniques may operate in the 902-928 MHz, 2400-2483.5 MHz, and 5725-5850 MHz
  bands. The minimum 6 dB bandwidth shall be at least 500 kHz."
- (b)(3) "For systems using digital modulation in the 902-928 MHz, 2400-2483.5 MHz, and 5725-5850 MHz bands: 1 Watt. As an
  alternative to a peak power measurement, compliance with the one Watt limit can be based on a measurement of the maximum
  conducted output power. [...]"
- (b)(4) "The conducted output power limit specified in paragraph (b) of this section is based on the use of antennas with
  directional gains that do not exceed 6 dBi. Except as shown in paragraph (c) of this section, if transmitting antennas of
  directional gain greater than 6 dBi are used, the conducted output power from the intentional radiator shall be reduced
  below the stated values in paragraphs (b)(1), (b)(2), and (b)(3) of this section, as appropriate, by the amount in dB that
  the directional gain of the antenna exceeds 6 dBi."
- (d) "In any 100 kHz bandwidth outside the frequency band in which the spread spectrum or digitally modulated intentional
  radiator is operating, the radio frequency power that is produced by the intentional radiator shall be at least 20 dB below
  that in the 100 kHz bandwidth within the band that contains the highest level of the desired power, [...]" (30 dB if RMS
  averaging is used; full text at the source).
- (e) "For digitally modulated systems, the power spectral density conducted from the intentional radiator to the antenna
  shall not be greater than 8 dBm in any 3 kHz band during any time interval of continuous transmission. [...]"

## FCC 47 CFR 15.249 "Operation within the bands 902-928 MHz, 2400-2483.5 MHz, 5725-5875 MHZ, and 24.0-24.25 GHz."

- (a) "Except as provided in paragraph (b) of this section, the field strength of emissions from intentional radiators
  operated within these frequency bands shall comply with the following:" and, in the table, for 5725-5875 MHz: field
  strength of fundamental 50 millivolts/meter; field strength of harmonics 500 microvolts/meter.
- (c) "Field strength limits are specified at a distance of 3 meters."
- (d) "Emissions radiated outside of the specified frequency bands, except for harmonics, shall be attenuated by at least 50 dB
  below the level of the fundamental or to the general radiated emission limits in § 15.209, whichever is the lesser
  attenuation."
- (e) "[...] the peak field strength of any emission shall not exceed the maximum permitted average limits specified above by
  more than 20 dB under any condition of modulation. [...]"

## ETSI EN 300 440 V2.1.1 (2017-03), Short Range Devices (SRD); radio equipment to be used in the 1 GHz to 40 GHz frequency range

- Clause 1, Table 1 ("Short Range Devices within the 1 GHz to 40 GHz permitted frequency bands"), the row "Transmit and
  Receive 5 725 MHz to 5 875 MHz, Non-specific short range devices". The scope (clause 1) lists three equipment types:
  "1) Non specific Short Range Devices [...] 2) Radio Frequency IDentification (RFID) devices. 3) Radiodetermination devices
  including detection, movement and alert applications." Table 1 notes: "it should not be assumed that all designated bands
  are available in all countries" (NOTE 1) and that "national administrations may impose certain conditions such as the type
  of modulation, frequency, channel/frequency separations, maximum transmitter radiated power, duty cycle [...]" (NOTE 3).
- Clause 4.2.2.4, Table 2 ("Maximum radiated peak power (e.i.r.p.)"), row "5 725 MHz to 5 875 MHz, 25 mW e.i.r.p., Non-specific
  short range devices". (The same table gives 25 mW e.i.r.p. for "Radio determination devices" in 2 400 to 2 483,5 MHz,
  9 200 to 9 975 MHz and 13,4 to 14,0 GHz, and 100 mW for 24,00 to 24,25 GHz.)
- Clause 4.2.2.3.2: "This method of measurement shall be used for: a) equipment with a -6 dB bandwidth greater than 20 MHz, and
  equipment with a duty cycle below 50 %; or for b) spread spectrum equipment with a channel bandwidth above 1 MHz."
- Clause 4.2.5 (duty cycle) applies "to all transmitting equipment except those which utilize Listen Before Talk [...] or Detect And Avoid [...]";
  the limits are in clause 4.2.5.4 of the source.

The allocation numbers the brief uses (5.725 to 5.875 GHz) are the ones in ETSI Table 1 and FCC 15.249(a); FCC 15.247 is
titled 5725-5850 MHz. The decision on which of these, if any, the radar follows is recorded as the user states it in
step 2.
