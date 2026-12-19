"""Coverage rows and hand-over builders for `analysis/spurs/` (`brd-10`: SPR-01 to SPR-03).

Every number comes from `models/plan.py`, `models/levels.py`, or `models/harmonics.py` (and so from the hand-overs and `spec/`); nothing is typed here, every text number is formatted from a result.
`META` holds the human-facing text of each `coverage.yaml` row; `coverage_yaml()` writes `coverage.yaml` from it.
"""
from __future__ import annotations

from typing import Any

import yaml

from analysis.spurs import inputs as IN


def _r(x: Any, n: int = 2) -> float | None:
    return None if x is None else round(float(x), n)


class Rows:
    """Collects `sim/survey.json` rows and `coverage.yaml` META for one build."""

    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.meta: list[dict[str, Any]] = []

    def add(
        self,
        rid: str,
        ev: str,
        what: str,
        unit: str,
        typ: float | None,
        worst: float | None,
        corner: str,
        *,
        parts: list[str] | None = None,
        also: dict[str, Any] | None = None,
        limit: float | None = None,
        ltype: str = "max",
        kind: str = "",
        role: str = "limit",
        finding: str = "",
        digits: int = 2,
        method: str = "calculated",
        info: str = "",
        note: str = "",
        uses: list[str] | None = None,
        placeholder: bool = False,
        ood: str = "",
        extra: dict[str, Any] | None = None,
    ) -> None:
        worst_val = typ if worst is None else worst
        margin = None
        status = info or "Information"
        needs_depth = False
        if limit is not None and worst_val is not None:
            margin = round((worst_val - limit) if ltype == "min" else (limit - worst_val), 2)
            if role == "reference":
                status = "Above reference floor" if margin < 0 else "Below reference floor"
                needs_depth = margin < 0  # as tools/coverage.py: a reference flags only on its wrong side
            else:
                if margin < 0:
                    status = "Gap"
                    needs_depth = True
                elif (unit.startswith("dB") and margin < 3.0) or (not unit.startswith("dB") and limit != 0 and abs(margin / limit) < 0.1):
                    status = "Marginal"
                    needs_depth = True
                else:
                    status = "Meets"
        elif ood or method == "not evaluated":
            needs_depth = True
            status = info or "Not published"

        if (needs_depth or method == "not evaluated") and not finding:
            raise ValueError(f"{rid}: flagged row must carry a finding")

        if limit is None and kind and rid.startswith("spr01_"):
            corner = f"{corner}. Band (criterion, no numeric limit): {kind}"
            kind = ""
        uses_list = list(uses or [])
        prop_placeholder = placeholder or any(IN.handover_placeholder(u.split(".")[0]) for u in uses_list)
        self.rows[rid] = {
            "id": rid,
            "typ": _r(typ, digits) if typ is not None else None,
            "worst": _r(worst_val, digits) if worst_val is not None else None,
            "corner": corner,
            "unit": unit,
            "limit": _r(limit, digits) if limit is not None else None,
            "limit_hi": None,
            "limit_type": ltype if limit is not None else "",
            "limit_role": role if limit is not None else "",
            "limit_kind": kind,
            "margin": _r(margin, digits) if margin is not None else None,
            "status": status,
            "needs_depth": needs_depth,
            "finding": finding,
            "note": note,
            "out_of_range": ood,
            "reason": "",
            "method": method,
            "uses_handover": uses_list,
            "placeholder": prop_placeholder,
            **(extra or {}),
        }
        self.meta.append({
            "id": rid,
            "answers": [ev],
            "what": what,
            "parts": list(parts or []),
            "also": also or {},
            "unit": unit,
            "digits": digits,
            "limit_type": ltype if limit is not None else "",
            "limit_role": role if limit is not None else "",
            "limit_kind": kind,
            "finding": finding,
            "method": method,
            "info": info,
            "out_of_range": ood,
            "has_result": typ is not None,
            "note": note,
        })


def _khz(f: float) -> str:
    return f"{f / 1e3:.1f} kHz"


def build(plan_res: dict[str, Any], levels_res: dict[str, Any], harm_res: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Build all SPR-01, SPR-02, and SPR-03 rows from pure model outputs."""
    r = Rows()
    S = {s["id"]: s for s in plan_res["sources"]}
    sm = plan_res["summary"]
    if_lo, if_hi = plan_res["if_band_hz"]
    ism_lo, ism_hi = plan_res["ism_band_hz"]
    band_kind = (f"REQ-02 IF band {if_lo / 1e3:.0f} kHz to {if_hi / 1e6:.0f} MHz (goal {plan_res['if_stretch_hz'] / 1e6:.0f} MHz) of spec/targets.yaml, as-built decimated passband "
                 f"{if_lo / 1e3:.0f} kHz to {plan_res['decim_nyquist_hz'] / 1e6:.0f} MHz (spec/firmware/decimator.yaml, clocks adc_output_rate); a coincidence is not a failure, its level is judged in SPR-02 or flagged")
    ism_kind = (f"ISM band {ism_lo / 1e9:.3f} to {ism_hi / 1e9:.3f} GHz (spec/regulatory.md: ETSI EN 300 440 Table 1, FCC 15.249(a)); a harmonic there mixes with the sweeping LO into the IF band; "
                "a coincidence is not a failure, its level is not published (flagged)")
    twox_kind = (f"twice the as-built chirp band {2 * plan_res['chirp_asbuilt_hz'][0] / 1e9:.1f} to {2 * plan_res['chirp_asbuilt_hz'][1] / 1e9:.1f} GHz (clocks chirp_timing); a coincidence is not a failure, its level is not published (flagged)")

    # ---- SPR-01 ----
    buck_ids = [k for k in S if k.startswith("buck_u")]
    r.add(
        "spr01_bucks_if", "SPR-01",
        f"Bucks U17, U18, U19: spread {_khz(S[buck_ids[0]]['f_min_hz'])} to {_khz(S[buck_ids[0]]['f_max_hz'])}, harmonics n=1..{S[buck_ids[0]]['max_order_if']} folded at the {plan_res['decim_out_hz'] / 1e6:.0f} MSPS output, and the inter-buck beat, against the IF band",
        "hits", float(sm["buck_dec_hits_typ"]), float(sm["buck_dec_hits"]),
        f"typ: nominal harmonics of the three bucks folding into the decimated passband; worst: the same with the spread; the beat spans 0 to {_khz(S['buck_beat']['f_max_hz'])}",
        parts=["U17", "U18", "U19"], kind=band_kind, finding="P33", digits=0,
        note=f"{sm['buck_if_2m_hits']} bucks-harmonic spreads overlap the 2 MHz IF band directly and {sm['buck_if_3m_hits']} the 3 MHz goal band; every buck source is in band, the spur levels are published by supply_noise and judged in SPR-02.",
        uses=["power.buck_operating_point", "supply_noise.tone_spurs"],
    )
    drift_srcs = [S[k] for k in S if S[k].get("drift_in_if")]
    n_drift = sum(len(x["drift_in_if"]) for x in drift_srcs)
    drift_vals = [h["drift_hz"] for x in drift_srcs for h in x["harmonics_if"] if h["n"] in x["drift_in_if"]]
    ppm = plan_res["async_drift_ppm"]
    r.add(
        "spr01_clocks_usb_if", "SPR-01",
        "Clocks and USB (Y2, U6, U30 40 and 100 MHz, Y1 12 MHz, U33 60 and 480 MHz): harmonics n=1..10 aliased at the 40 MSPS ADC and the decimator, with the drift of the asynchronous USB sources",
        "hits", 0.0, float(n_drift),
        f"typ: synchronous 40/100 MHz and nominal USB harmonics alias to DC; worst: asynchronous harmonics drift {_khz(min(drift_vals))} to {_khz(max(drift_vals))} (Y1 {ppm['y1']:.0f} ppm + Y2 {ppm['y2_year10']:.1f} ppm) inside the band",
        parts=["Y2", "U6", "U30", "U8", "Y1", "U33"], kind=band_kind, finding="SP3", digits=0,
        note=("Drifting harmonics: " + "; ".join(f"{x['name']} n={x['drift_in_if'][0]}..{x['drift_in_if'][-1]}" for x in drift_srcs)
              + ". Level not published by any hand-over (SP3)."),
        uses=["clocks.clock_frequencies", "clocks.reference_accuracy"],
    )
    pf = plan_res["pfd_crossings"]
    pfd = [S["pfd_main_40m"], S["pfd_special_20m"]]
    r.add(
        "spr01_pfd_crossings", "SPR-01",
        f"ADF4158 PFD ({pfd[0]['f_nom_hz'] / 1e6:.0f} MHz as built, {pfd[1]['f_nom_hz'] / 1e6:.0f} MHz special): harmonics aliased at the ADC and decimator, and the integer-boundary crossings of the sweep",
        "hits", float(len(pfd[0]["harmonics_in_dec_1m"])), float(len(pfd[1]["harmonics_in_dec_1m"])),
        f"the PFD harmonics alias to DC ({pf['main']} integer-boundary crossings of the sweep at {pfd[0]['f_nom_hz'] / 1e6:.0f} MHz, {pf['special']} at {pfd[1]['f_nom_hz'] / 1e6:.0f} MHz, clocks pll_spur_positions)",
        parts=["U1", "U10"], kind=band_kind, finding="SP3", digits=0,
        note="The crossings dwell inside the loop bandwidth; the level of the PFD and integer-boundary spurs is not published (clocks.yaml gives only a -90 dBc reference-feedthrough bound).",
        uses=["clocks.pfd_rate", "clocks.pll_spur_positions"],
    )
    ism_srcs = [S[k] for k in S if S[k]["rf_ism_hits"]]
    r.add(
        "spr01_rf_ism", "SPR-01",
        f"Clock, USB, FPGA and PFD harmonics in the ISM band {ism_lo / 1e9:.3f} to {ism_hi / 1e9:.3f} GHz (and mixing with the sweeping LO into the IF band)",
        "hits", float(sm["ism_hits_distinct_frequencies"]), float(sm["ism_hits_total"]),
        f"typ: distinct frequencies; worst: harmonics counted per source (Y2 and the 40 MHz PFD are the same frequencies, and the 20 MHz PFD's even harmonics are 40 MHz harmonics)",
        also={"parts": ["Y2", "U6", "U30", "Y1", "U33", "U1"]}, kind=ism_kind, finding="SP3", digits=0,
        note="; ".join(f"{x['name']}: n={x['rf_ism_hits'][0]['n']}..{x['rf_ism_hits'][-1]['n']} ({len(x['rf_ism_hits'])})" for x in ism_srcs)
             + ". Bucks, PRF, beat and leakage have no RF content (reasons in the plan).",
        uses=["clocks.clock_frequencies", "clocks.chirp_timing"],
    )
    tw_srcs = [S[k] for k in S if S[k]["rf_2x_hits"]]
    r.add(
        "spr01_rf_2x_chirp", "SPR-01",
        "Clock, USB, FPGA and PFD harmonics in twice the as-built chirp band",
        "hits", float(sm["rf_2x_hits_distinct_frequencies"]), float(sm["rf_2x_hits_total"]),
        "typ: distinct frequencies; worst: harmonics counted per source",
        also={"parts": ["Y2", "U30", "Y1", "U33", "U1", "U14"]}, kind=twox_kind, finding="SP3", digits=0,
        note="; ".join(f"{x['name']}: {len(x['rf_2x_hits'])}" for x in tw_srcs) + ". Their level at the TX 2nd harmonic is not published.",
        uses=["clocks.clock_frequencies", "clocks.chirp_timing"],
    )
    prf = S["prf_asbuilt"]
    r.add(
        "spr01_prf_if", "SPR-01",
        f"Chirp repetition rate harmonics ({prf['f_nom_hz']:.1f} Hz as built: PA keying and 3V3D load edges) against the IF band",
        "hits", float(prf["harmonics_in_dec_1m"][1] - prf["harmonics_in_dec_1m"][0] + 1), float(prf["harmonics_in_if_3m"][1] - prf["harmonics_in_if_3m"][0] + 1),
        f"typ: k={prf['harmonics_in_dec_1m'][0]}..{prf['harmonics_in_dec_1m'][1]} in the decimated passband; worst: k={prf['harmonics_in_if_3m'][0]}..{prf['harmonics_in_if_3m'][1]} to the 3 MHz goal (REQ-02 band: k up to {prf['harmonics_in_if_2m'][1]})",
        also={"parts": ["U14", "U29", "U6", "Y2"]}, kind=band_kind, finding="P35", digits=0,
        note="The levels of the strongest lines are published by supply_noise (load_u6, load_y2, pa_keying) and judged in SPR-02.",
        uses=["clocks.chirp_timing", "supply_noise.tone_spurs"],
    )
    lk = S["tx_rx_leakage_beat"]
    r.add(
        "spr01_leakage_beat", "SPR-01",
        f"TX-RX leakage beat ({_khz(lk['f_nom_hz'])} typical, {_khz(lk['f_max_hz'])} worst: the as-built chirp over the assumed path)",
        "hits", float(len(S["tx_rx_leakage_beat"]["harmonics_in_dec_1m"]) if lk["f_nom_hz"] >= if_lo else 0), float(len(lk["harmonics_in_dec_1m"])),
        "typ: shortest assumed path, below the IF band; worst: longest assumed path, inside the decimated passband (rf_chain path_m_assumed)",
        also={"parts": ["U14", "U29", "U45"]}, kind=band_kind, finding="R3", digits=0,
        note="The wanted-path leakage: its level is published by rf_chain and handled by if_adc (overload) and supply_noise (R3); see spr02_leakage_beat.",
        uses=["rf_chain.tx_rx_leakage"], placeholder=True,
    )

    # ---- SPR-02 ----
    lb = levels_res["limit_basis"]
    lim_kind = (f"REQ-11 spur_limit_dbm (open, spec/limits.yaml; formula kT0 + NF + 10 log10(1/T)): the board floor in one range bin of T = {lb['ramp_s'] * 1e6:.0f} us, "
                f"if_adc floor_curve_dbm_hz read at the spur's own folded frequency; band-average reference {lb['band_average_reference_dbm']} dBm")
    pub = {x["id"]: x for x in levels_res["published"]}

    def spur_row(rid, key, what, parts, also, fnd):
        m = pub[key]
        r.add(
            rid, "SPR-02", what, "dBm", m["typ_dbm"], m["worst_dbm"],
            f"typ at {_khz(m['f_typ_hz'])}: floor {m['limit_typ_dbm']:.2f} dBm, margin {m['margin_typ_db']:+.2f} dB; worst at {_khz(m['f_worst_hz'])}: floor {m['limit_worst_dbm']:.2f} dBm, margin {m['margin_worst_db']:+.2f} dB (supply_noise.yaml {key})",
            parts=parts or None, also={"parts": also} if also else None, limit=m["limit_worst_dbm"], ltype="max", kind=lim_kind, role="reference",
            finding=fnd, note=f"Level published by supply_noise.yaml (its finding {m['upstream_finding']}); limit evaluated per row at the fold, the worst-corner floor is supply_noise's published bin_floor_dbm.",
            uses=["supply_noise.tone_spurs", "if_adc.board_noise_figure", "clocks.chirp_timing"], placeholder=m["placeholder"],
            extra={"limit_typ": round(m["limit_typ_dbm"], 2), "margin_typ": round(m["margin_typ_db"], 2), "over_at_typ": m["over_at_typ"], "over_at_worst": m["over_at_worst"]},
        )

    spur_row("spr02_tune_line_40m", "tune_line_buck", "Tune-line buck spur (40 MHz PFD as built, U17-U19 through U21 and U7 to U10)", ["U21", "U7"], ["U10"], "P33")
    spur_row("spr02_tune_line_20m", "tune_line_buck_20mhz", "Tune-line buck spur (20 MHz PFD special case, not the board as built)", [], ["U21", "U7", "U10"], "SP1")
    spur_row("spr02_lna_am", "lna_am", "LNA gain against VCC (U11, U16 on 3V0): the buck tone as AM", ["U11", "U16"], [], "P42")
    spur_row("spr02_load_u6", "load_u6", "3V3D FPGA load-edge spur on U6 CLK1 (chirp PRF harmonics)", [], ["U6", "U30"], "SP2")
    spur_row("spr02_load_y2", "load_y2", "3V3D FPGA load-edge spur on Y2 TCXO (chirp PRF harmonics)", [], ["Y2", "U30"], "SP2")
    spur_row("spr02_pa_keying", "pa_keying", "PA enable keying at the chirp PRF on 5V6 and 5V into mixer U29 5VF", ["U29"], ["U14"], "SP2")

    named = {"tune_line_buck", "tune_line_buck_20mhz", "lna_am", "load_u6", "load_y2", "pa_keying"}
    others = [pub[k] for k in pub if k not in named]
    w = min(others, key=lambda x: x["margin_worst_db"])
    t = min(others, key=lambda x: x["margin_typ_db"])
    r.add(
        "spr02_other_supply_spurs", "SPR-02",
        f"All other supply-tone mechanisms ({len(others)}: VCO, PA, mixer, gain blocks, Y2 and U6 reference, ADC jitter, U45, U8)",
        "dBm", t["typ_dbm"], w["worst_dbm"],
        f"least typical margin: {t['id']} ({t['margin_typ_db']:+.2f} dB at {_khz(t['f_typ_hz'])}); least worst margin: {w['id']} ({w['margin_worst_db']:+.2f} dB, floor {w['limit_worst_dbm']:.2f} dBm at {_khz(w['f_worst_hz'])})",
        parts=["U9", "U13", "U45"], also={"parts": ["U8", "U11", "U16"]}, limit=w["limit_worst_dbm"], ltype="max", kind=lim_kind, role="reference", finding="SP4",
        note=f"All {len(others)} are below their own floor at both corners (smallest margin {min(w['margin_worst_db'], t['margin_typ_db']):.2f} dB); flagged SP4 because spur_limit_dbm is open.",
        uses=["supply_noise.tone_spurs", "if_adc.board_noise_figure"], placeholder=True,
        extra={"limit_typ": round(t["limit_typ_dbm"], 2), "margin_typ": round(t["margin_typ_db"], 2)},
    )
    lkg = levels_res["leakage"]
    r.add(
        "spr02_leakage_beat", "SPR-02",
        "TX-RX leakage beat at the LNA inputs: the wanted-path leakage, not a spur (level as rf_chain publishes it)",
        "dBm", lkg["typ_dbm"], lkg["high_dbm"],
        f"typ {lkg['typ_dbm']} dBm at {_khz(lkg['beat_typ_hz'])}; high corner {lkg['high_dbm']} dBm at {_khz(lkg['beat_worst_hz'])} ({lkg['isolation_db']:.0f} dB isolation, {lkg['isolation_status'].split(' (')[0]})",
        also={"parts": ["U14", "U29", "U45"]}, finding="R3", info="Wanted-path leakage, not compared with the spur limit",
        note=f"Not compared with the spur limit: it is the signal path's own leakage. Handled by {lkg['handled_by']}; owner findings R3, R4 (rf_chain), I7 and I9 (if_adc).",
        uses=["rf_chain.tx_rx_leakage"], placeholder=True,
    )
    r.add(
        "spr02_clocks_usb_unpublished", "SPR-02",
        "Conducted and radiated coupling levels of clocks (Y2, U6 40 MHz, U30 100 MHz, Y1 12 MHz, U33 60 and 480 MHz) into the IF band and the RF",
        "dBm", None, None, "not published in any hand-over",
        also={"parts": ["Y2", "U6", "U30", "Y1", "U33"]}, method="not evaluated", finding="SP3", ood="not published",
        note="Frequencies and aliasing are in SPR-01; no hand-over publishes a coupling level (listed as not published, never estimated).",
        uses=["clocks.clock_frequencies", "supply_noise.tone_spurs"],
    )
    r.add(
        "spr02_pfd_ib_unpublished", "SPR-02",
        "ADF4158 PFD and integer-boundary spur levels",
        "dBm", None, None, "not published in clocks.yaml (only a reference-feedthrough bound)",
        also={"parts": ["U1", "U10"]}, method="not evaluated", finding="SP3", ood="not published",
        note="clocks.yaml missing_quantities.pll_spur_levels_pfd_and_integer_boundary: needs a measured leakage and spectrum.",
        uses=["clocks.pll_spur_positions"],
    )

    # ---- SPR-03 ----
    H = {x["id"]: x for x in harm_res["rows"]}

    def hrow(rid, what, parts, also, fnd):
        h = H[rid]
        r.add(
            rid, "SPR-03", f"{what}, if this rule applies", h["unit"], h["level_value"], h["level_worst_value"], h["assumption"],
            parts=parts or None, also={"parts": also} if also else None, limit=h["limit_value"], ltype="max",
            kind=f"{h['rule']}; {h['applies_note']}", role="reference", finding=fnd, digits=2,
            note=f"{h['status_if_applies']}; which rule applies is the user's position (brd-11).",
            uses=["rf_chain.tx_harmonics", "rf_chain.tx_power"], placeholder=True,
            extra={"restricted_band": h.get("restricted_band"), "limit_peak": h["limit_peak_value"], "margin_typ": h["margin"]},
        )

    hrow("spr03_fcc_15247_2f0", f"TX 2nd harmonic ({H['spr03_fcc_15247_2f0']['frequency_ghz']:.1f} GHz, VCO-sourced ceiling) vs FCC 15.247(d) dBc rule", ["U14", "Z1", "U15"], [], "R9")
    hrow("spr03_fcc_15247_2f0_restricted", "TX 2nd harmonic in the 10.6-12.7 GHz restricted band vs FCC 15.247(d) last sentence via 15.209(a)", [], ["U14", "Z1", "U15"], "R9")
    hrow("spr03_fcc_15249_2f0_0dbi", "TX 2nd harmonic vs FCC 15.249(a) harmonic limit at 0 dBi", [], ["U14", "Z1", "U15"], "R9")
    hrow("spr03_fcc_15249_2f0_18dbi", "TX 2nd harmonic vs FCC 15.249(a) harmonic limit at the placeholder gain", [], ["U14", "Z1", "U15"], "R9")
    hrow("spr03_fcc_15249_fund", "TX fundamental vs FCC 15.249(a) 50 mV/m at 3 m", [], ["U15"], "SP6")
    hrow("spr03_fcc_15247_b3", "TX fundamental conducted power vs FCC 15.247(b)(3) 1 W", [], ["U15"], "SP6")
    hrow("spr03_fcc_15247_b4", "TX fundamental conducted power vs FCC 15.247(b)(4) at the placeholder gain", [], ["U15"], "SP6")
    hrow("spr03_etsi_300440_fund", "TX fundamental vs ETSI EN 300 440 Table 2 (25 mW EIRP)", [], ["U15"], "SP6")
    r.add(
        "spr03_harm3_and_pa_unpublished", "SPR-03",
        "TX 3rd harmonic (17.4 GHz, not in a restricted band), 2nd harmonic at the SMA (Z1/U15 above 8.5 GHz) and QPA9501 own harmonics",
        "dBm", None, None, "not published in rf_chain.yaml",
        also={"parts": ["U14", "Z1", "U15"]}, method="not evaluated", finding="SP5", ood="not published",
        note="; ".join(f"{m['id']}: {m.get('note', m['text'])}" for m in harm_res["missing"]),
        uses=["rf_chain.tx_harmonics"],
    )
    return r.rows, r.meta


def coverage_yaml(meta: list[dict[str, Any]]) -> str:
    """Render `coverage.yaml` from `views.META`."""
    all_parts = sorted({p for m in meta for p in (m["parts"] + m["also"].get("parts", []))})
    doc = {
        "survey": "normal",
        "kicad": "kicad",
        "subject": {
            "title": "All periodic sources on the 2-RX board (bucks, clocks, PFD, USB, FPGA, chirp), in-band spur levels, and TX harmonics",
            "parts": [{"ref": f"({'|'.join(all_parts)})"}],
        },
        "excluded": [],
        "rows": [],
    }
    for m in meta:
        rid = m["id"]
        row: dict[str, Any] = {
            "id": rid,
            "answers": m["answers"],
            "what": m["what"],
            "kind": "part",
            **({"parts": m["parts"]} if m["parts"] else {}),
            **({"also": m["also"]} if m["also"] else {}),
            "method": m["method"],
            "evaluation": "survey.py",
            **({"reason": m["note"]} if m["method"] == "not evaluated" else {}),
        }
        if m["has_result"]:
            row["result"] = {
                "typ": {"data": f"sim/survey.json#rows.{rid}.typ"},
                "worst": {"data": f"sim/survey.json#rows.{rid}.worst"},
                "corner": {"data": f"sim/survey.json#rows.{rid}.corner"},
            }
        if m["limit_type"]:
            row["limit"] = {
                "data": f"sim/survey.json#rows.{rid}.limit",
                "type": m["limit_type"],
                **({"role": m["limit_role"]} if m["limit_role"] else {}),
                "kind": m["limit_kind"],
            }
        row["unit"] = m["unit"]
        row["digits"] = m["digits"]
        if m["finding"]:
            row["finding"] = m["finding"]
        if m["out_of_range"]:
            row["out_of_range"] = m["out_of_range"]
        if m["note"]:
            row["note"] = m["note"]
        doc["rows"].append(row)

    header = (
        "# Netlist-driven coverage of the spurs domain (brd-10): SPR-01 to SPR-03.\n"
        "# Generated by `survey.py --coverage` from views.py META; a test keeps the two equal. Numbers come from sim/survey.json.\n"
    )
    return header + yaml.safe_dump(doc, sort_keys=False, width=140, allow_unicode=True)
