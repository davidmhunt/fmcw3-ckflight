# Tracked Firmware Extracts (`spec/firmware/`)

Frozen extracts from `davidmhunt/fmcw3-ckflight-fw` at commit `cb7f097eaf21b407d9dcd2f65e28b1143f1d12d5`
(see `docs/firmware-asbuilt.md` for full XCI / register provenance):

- `fir20.coe`: byte-for-byte copy of `fir20.coe` (added in `899d044`, 2025-10-05). 120-tap low-pass
  (-3 dB near 1 MHz, ~46 dB down beyond 2 MHz at 40 MHz input rate). Not loaded by as-built firmware;
  used to evaluate a band-limiting decimation filter.
- `fir_hpf_400khz_gain16.coe`: byte-for-byte copy of the FIR filter loaded by `fir_compiler_0.xci`
  in as-built firmware `cb7f097`.
- `firmware_chirp_registers.csv`: ADF4158 chirp register configuration extracted from firmware `cb7f097`.
