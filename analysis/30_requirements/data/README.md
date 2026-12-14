Inputs copied from outside this repo for `analysis/30_requirements/capability.py`.

- `fir20.coe`: a byte-for-byte copy of `fir20.coe` in `davidmhunt/fmcw3-ckflight-fw` at commit
  `cb7f097eaf21b407d9dcd2f65e28b1143f1d12d5` (added in 899d044, 2025-10-05). A 120-tap low-pass (-3 dB near 1 MHz, about 46 dB
  down beyond 2 MHz at the 40 MHz input rate). The firmware does not load it: `fir_compiler_0.xci` names
  `fir_hpf_400khz_gain16.coe` (a copy of that file is in `analysis/33_rf_chain/data/`). It is used only to show what a
  band-limiting decimation filter would give; it is not a proposal.
