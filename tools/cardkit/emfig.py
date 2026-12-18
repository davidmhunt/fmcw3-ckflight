"""Field-solver (openEMS) figures for cardkit: `type: em`, drawn from geometry primitives and stored S-parameters.

The kit knows no simulator and runs no solve. The domain supplies plain data, either inline (`data:`) or from a function
(`provider: package.module:function`, called with `args:`), and the kit draws it:

  view: structure   top view of the modelled copper and the plane cut-outs, both ports and reference planes, an optional
                    mesh-line overlay, and a stack-up cross-section through the structure; a caption line says what is not modelled
  view: response    |S11| and |S21| in dB against frequency, the answer mesh and its check mesh overlaid, the band marked,
                    the row's limit drawn with its source

Primitives (all lengths in mm, in the structure's own u, v frame):

  structure = {title, window: [u0, u1, v0, v1],
               layers: [{name, z, rects: [[u0, u1, v0, v1], ...]}, ...]    top layer first; the copper inside the window
               signal: {boxes: [{layer, u0, u1, v0, v1}], discs: [{layer, u, v, r}], barrels: [{u, v, r}]},
               barrels: [{u, v, r}]                                          ground vias
               holes: [{layer, u, v, r}]                                     round plane cut-outs (antipads)
               ports: [{label, axis, centre, width, start, stop, layer, ref_layer}],
               ref_planes: [{axis, at, label}],                              axis "u": the line u = at
               slabs: [{z_top, z_bot, er}],  mesh: {u: [...], v: [...]} (optional),
               section: {axis: "u", at: 0.0},                                the cut drawn in the cross-section
               not_modelled: "text", caption: "text"}
  response  = {title, f_hz: [...], view_label,
               curves: [{label, role: "answer" | "check", s11_db: [...], s21_db: [...]}],
               band_hz: [lo, hi], limit: {s11_db: {value, kind: "max"|"min", label, source}, s21_db: {...}} (optional)}
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Circle, Rectangle  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]

NAVY, ORANGE, GOLD, GREY, RED, GREEN = "#0b3d91", "#c05a00", "#d9a21b", "#6b7280", "#b42318", "#2e7d32"
LAYER_COL = ["#d9a21b", "#2b6cb0", "#2f855a", "#805ad5", "#c05621", "#718096"]
from . import report_checks as RC  # noqa: E402

RASTER = 0.05


class EmFigError(Exception):
    pass


def load(spec: dict) -> dict:
    """The primitives of a visual spec: inline `data:` or the result of `provider:` called with `args:`."""
    if spec.get("data") is not None:
        return spec["data"]
    prov = spec.get("provider")
    if not prov or ":" not in prov:
        raise EmFigError("type em needs `data:` or `provider: package.module:function`")
    mod, fn = prov.split(":", 1)
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    try:
        f = getattr(importlib.import_module(mod), fn)
    except (ImportError, AttributeError) as exc:
        raise EmFigError(f"provider {prov}: {exc}") from exc
    try:
        return f(**(spec.get("args") or {}))
    except Exception as exc:  # the domain says what is missing (a result not stored)
        raise EmFigError(f"provider {prov}: {exc}") from exc


def _need(d: dict, keys: tuple[str, ...], what: str) -> None:
    miss = [k for k in keys if k not in d]
    if miss:
        raise EmFigError(f"{what}: missing {', '.join(miss)}")


def _extent(s: dict) -> tuple[float, float, float, float]:
    u0, u1, v0, v1 = s["window"]
    for p in s.get("ports", []):
        a0, a1 = sorted((p["start"], p["stop"]))
        if p["axis"] == "u":
            u0, u1 = min(u0, a0), max(u1, a1)
            v0, v1 = min(v0, p["centre"] - p["width"] / 2), max(v1, p["centre"] + p["width"] / 2)
        else:
            v0, v1 = min(v0, a0), max(v1, a1)
            u0, u1 = min(u0, p["centre"] - p["width"] / 2), max(u1, p["centre"] + p["width"] / 2)
    return u0, u1, v0, v1


def _mask(rects: list, win: tuple, step: float = RASTER) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    u0, u1, v0, v1 = win
    uc = u0 + step * (np.arange(int(round((u1 - u0) / step))) + 0.5)
    vc = v0 + step * (np.arange(int(round((v1 - v0) / step))) + 0.5)
    m = np.zeros((len(vc), len(uc)), bool)
    for a0, a1, b0, b1 in rects:
        i0, i1 = np.searchsorted(uc, a0 - 1e-9), np.searchsorted(uc, a1 - 1e-9)
        k0, k1 = np.searchsorted(vc, b0 - 1e-9), np.searchsorted(vc, b1 - 1e-9)
        m[k0:k1, i0:i1] = True
    return uc, vc, m


def _top_view(ax, s: dict, mesh: bool) -> list:
    win = s["window"]
    ext = _extent(s)
    layers = s["layers"]
    handles = []
    for n, ly in enumerate(layers):
        col = LAYER_COL[n % len(LAYER_COL)]
        if ly["name"] == "F.Cu" or n == 0:
            for a0, a1, b0, b1 in ly["rects"]:
                ax.add_patch(Rectangle((a0, b0), a1 - a0, b1 - b0, fc=GOLD, ec="none", alpha=0.55, zorder=2, lw=0))
            handles.append(Rectangle((0, 0), 1, 1, fc=GOLD, alpha=0.55, label=f"{ly['name']} copper"))
        else:
            uc, vc, m = _mask(ly["rects"], win)
            void = ~m
            for h in s.get("holes", []):
                if h["layer"] == ly["name"]:
                    U, V = np.meshgrid(uc, vc)
                    void |= (U - h["u"]) ** 2 + (V - h["v"]) ** 2 < h["r"] ** 2
            if void.any():
                ax.contourf(uc, vc, void.astype(float), levels=[0.5, 1.5], colors="none", hatches=["////"], zorder=1)
                ax.contour(uc, vc, void.astype(float), levels=[0.5], colors=[col], linewidths=1.0, zorder=3)
                handles.append(Line2D([0], [0], color=col, lw=1.4, label=f"{ly['name']} cut-out"))
    sg = s.get("signal", {})
    for b in sg.get("boxes", []):
        a0, a1 = max(b["u0"], ext[0]), min(b["u1"], ext[1])
        b0, b1 = max(b["v0"], ext[2]), min(b["v1"], ext[3])
        ax.add_patch(Rectangle((a0, b0), a1 - a0, b1 - b0, fc=ORANGE, ec="none", zorder=5, alpha=0.9))
    for d in sg.get("discs", []):
        if d["layer"] == layers[0]["name"]:
            ax.add_patch(Circle((d["u"], d["v"]), d["r"], fc=ORANGE, ec="none", zorder=5, alpha=0.9))
    for d in sg.get("barrels", []):
        ax.add_patch(Circle((d["u"], d["v"]), d["r"], fc="white", ec=ORANGE, lw=0.8, zorder=6))
    for b in s.get("barrels", []):
        ax.add_patch(Circle((b["u"], b["v"]), b["r"], fc="white", ec=GREY, lw=0.6, zorder=4))
    handles.append(Rectangle((0, 0), 1, 1, fc=ORANGE, alpha=0.9, label="signal"))
    handles.append(Circle((0, 0), 1, fc="white", ec=GREY, label="ground via"))
    if mesh and s.get("mesh"):
        for u in s["mesh"].get("u", []):
            ax.axvline(u, color="#9aa5b1", lw=0.35, zorder=0)
        for v in s["mesh"].get("v", []):
            ax.axhline(v, color="#9aa5b1", lw=0.35, zorder=0)
        handles.append(Line2D([0], [0], color="#9aa5b1", lw=0.8, label="mesh lines"))
    wu0, wu1, wv0, wv1 = win
    ax.add_patch(Rectangle((wu0, wv0), wu1 - wu0, wv1 - wv0, fc="none", ec=GREY, lw=0.8, ls=(0, (6, 3)), zorder=7))
    for k, p in enumerate(s.get("ports", [])):
        a0, a1 = sorted((p["start"], p["stop"]))
        hw = p["width"] / 2
        if p["axis"] == "u":
            ax.add_patch(Rectangle((a0, p["centre"] - hw), a1 - a0, p["width"], fc=GREEN, ec=GREEN, alpha=0.35, zorder=6))
            ax.annotate(p["label"], ((a0 + a1) / 2, p["centre"] + hw), xytext=(0, 9 + 11 * k), textcoords="offset points", ha="center",
                        fontsize=10.5, color=GREEN, fontweight="bold")
        else:
            ax.add_patch(Rectangle((p["centre"] - hw, a0), p["width"], a1 - a0, fc=GREEN, ec=GREEN, alpha=0.35, zorder=6))
            ax.annotate(p["label"], (p["centre"] + hw, (a0 + a1) / 2), xytext=(8, 12 * k), textcoords="offset points", va="center",
                        fontsize=10.5, color=GREEN, fontweight="bold")
    for r in s.get("ref_planes", []):
        if r["axis"] == "u":
            ax.axvline(r["at"], color=RED, lw=1.1, ls="--", zorder=8)
            ax.annotate(r["label"], (r["at"], 0.5 * (ext[2] + ext[3])), xytext=(-2, 0), textcoords="offset points", va="center", ha="right",
                        rotation=90, fontsize=9.5, color=RED, zorder=10, bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=1))
        else:
            ax.axhline(r["at"], color=RED, lw=1.1, ls="--", zorder=8)
            ax.annotate(r["label"], (0.5 * (ext[0] + ext[1]), r["at"]), xytext=(0, 2), textcoords="offset points", ha="center", fontsize=9.5,
                        color=RED, zorder=10, bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=1))
    handles.append(Line2D([0], [0], color=RED, ls="--", lw=1.1, label="reference plane"))
    handles.append(Line2D([0], [0], color=GREY, ls=(0, (6, 3)), lw=0.8, label="model window"))
    handles.append(Rectangle((0, 0), 1, 1, fc=GREEN, alpha=0.35, label="port"))
    sec = s.get("section")
    if sec:
        if sec.get("axis", "u") == "u":
            ax.axhline(sec["at"], color=NAVY, lw=0.8, ls=":", zorder=9)
            ax.annotate("A", (ext[0], sec["at"]), xytext=(-9, -3), textcoords="offset points", fontsize=9.5, color=NAVY)
            ax.annotate("A'", (ext[1], sec["at"]), xytext=(3, -3), textcoords="offset points", fontsize=9.5, color=NAVY)
    pad = 0.04 * max(ext[1] - ext[0], ext[3] - ext[2])
    ax.set_xlim(ext[0] - pad, ext[1] + pad)
    ax.set_ylim(ext[2] - pad, ext[3] + 1.8 * pad)
    ax.set_aspect("equal")
    ax.set_xlabel("u (mm)", fontsize=9.5)
    ax.set_ylabel("v (mm)", fontsize=9.5)
    ax.tick_params(labelsize=9)
    return handles


def _section(ax, s: dict, ext: tuple) -> None:
    sec = s["section"]
    at = sec["at"]
    names = [ly["name"] for ly in s["layers"]]
    z = {ly["name"]: ly["z"] for ly in s["layers"]}
    u0, u1 = ext[0], ext[1]
    for sl in s.get("slabs", []):
        ax.add_patch(Rectangle((u0, sl["z_bot"]), u1 - u0, sl["z_top"] - sl["z_bot"], fc="#cfe3f7", ec="none", alpha=0.7, zorder=1))
        ax.text(u1, 0.5 * (sl["z_top"] + sl["z_bot"]), f"  er {sl['er']:g}", va="center", ha="left", fontsize=9, color=GREY)
    for n, ly in enumerate(s["layers"]):
        col = LAYER_COL[n % len(LAYER_COL)]
        zz = ly["z"]
        segs = [(a0, a1) for a0, a1, b0, b1 in ly["rects"] if b0 - 1e-9 <= at <= b1 + 1e-9]
        # merge touching intervals
        segs.sort()
        merged: list[list[float]] = []
        for a0, a1 in segs:
            if merged and a0 <= merged[-1][1] + 1e-6:
                merged[-1][1] = max(merged[-1][1], a1)
            else:
                merged.append([a0, a1])
        for a0, a1 in merged:
            ax.plot([a0, a1], [zz, zz], color=col, lw=2.4, solid_capstyle="butt", zorder=3)
        for h in s.get("holes", []):
            if h["layer"] == ly["name"] and abs(at - h["v"]) < h["r"]:
                half = (h["r"] ** 2 - (at - h["v"]) ** 2) ** 0.5
                ax.plot([h["u"] - half, h["u"] + half], [zz, zz], color="white", lw=3.4, zorder=4)
    sg = s.get("signal", {})
    for b in sg.get("boxes", []):
        if b["v0"] - 1e-9 <= at <= b["v1"] + 1e-9 and b["layer"] in z:
            a0, a1 = max(b["u0"], u0), min(b["u1"], u1)
            ax.plot([a0, a1], [z[b["layer"]]] * 2, color=ORANGE, lw=3.4, solid_capstyle="butt", zorder=6)
    ztop, zbot = z[names[0]], z[names[-1]]
    for d in sg.get("discs", []):
        if d["layer"] in z and abs(at - d["v"]) <= d["r"]:
            half = (d["r"] ** 2 - (at - d["v"]) ** 2) ** 0.5
            ax.plot([d["u"] - half, d["u"] + half], [z[d["layer"]]] * 2, color=ORANGE, lw=3.4, solid_capstyle="butt", zorder=6)
    for d in sg.get("barrels", []):
        if abs(at - d["v"]) <= d["r"]:
            ax.add_patch(Rectangle((d["u"] - d["r"], zbot), 2 * d["r"], ztop - zbot, fc=ORANGE, ec="none", alpha=0.85, zorder=5))
    for b in s.get("barrels", []):
        if abs(at - b["v"]) <= b["r"]:
            ax.add_patch(Rectangle((b["u"] - b["r"], zbot), 2 * b["r"], ztop - zbot, fc=GREY, ec="none", alpha=0.6, zorder=4))
    for r in s.get("ref_planes", []):
        if r["axis"] == "u":
            ax.axvline(r["at"], color=RED, lw=1.1, ls="--", zorder=8)
    wu0, wu1 = s["window"][0], s["window"][1]
    ax.axvspan(wu0, wu1, fill=False, edgecolor=GREY, ls=(0, (6, 3)), lw=0.8)
    for p in s.get("ports", []):
        if p["axis"] == "u":
            a0, a1 = sorted((p["start"], p["stop"]))
            ax.add_patch(Rectangle((a0, z[p["ref_layer"]]), a1 - a0, z[p["layer"]] - z[p["ref_layer"]], fc=GREEN, alpha=0.18, ec=GREEN,
                                   lw=0.6, zorder=2))
    pad = 0.08 * (ztop - zbot)
    ax.set_xlim(u0, u1)
    ax.set_ylim(zbot - pad, ztop + 2 * pad)
    ax.set_xlabel(f"u (mm), section A-A' at v = {at:g} mm; z scale stretched", fontsize=9.5)
    ax.set_yticks([ly["z"] for ly in s["layers"]])
    ax.set_yticklabels([ly["name"] for ly in s["layers"]], fontsize=9)
    for tl, n in zip(ax.get_yticklabels(), range(len(s["layers"]))):
        tl.set_color(LAYER_COL[n % len(LAYER_COL)])
    ax.tick_params(labelsize=9)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)


def draw_structure(s: dict, out_png: Path, mesh: bool = False) -> dict:
    _need(s, ("window", "layers"), "structure")
    for ly in s["layers"]:
        _need(ly, ("name", "z", "rects"), "structure layer")
    ext = _extent(s)
    fig = plt.figure(figsize=(12.5, 5.9))
    try:
        sec = s.get("section")
        w, h = ext[1] - ext[0], ext[3] - ext[2]
        side = bool(sec) and w / h < 1.3
        if side:                                    # a tall structure: the top view and the cross-section side by side
            gs = fig.add_gridspec(1, 2, width_ratios=[1, 1.7], wspace=0.22, left=0.06, right=0.78, top=0.90, bottom=0.25)
            ax = fig.add_subplot(gs[0])
        else:
            gs = fig.add_gridspec(2 if sec else 1, 1, height_ratios=[3.2, 1.7] if sec else [1], hspace=0.28,
                                  left=0.09, right=0.78, top=0.90, bottom=0.22 if sec else 0.26)
            ax = fig.add_subplot(gs[0])
        handles = _top_view(ax, s, mesh)
        if s.get("title"):
            fig.suptitle(s["title"], fontsize=11, x=0.01, ha="left", color=NAVY)
        fig.legend(handles=handles, loc="center left", bbox_to_anchor=(0.84, 0.5), fontsize=9, frameon=False)
        if sec:
            ax2 = fig.add_subplot(gs[1])
            _section(ax2, s, ext)
        cap = " ".join(x for x in (s.get("caption"), ("Not modelled: " + s["not_modelled"]) if s.get("not_modelled") else "") if x)
        if cap:
            import textwrap
            fig.text(0.01, 0.005, "\n".join(textwrap.wrap(cap, 165)), fontsize=9.5, color="#1f2937", va="bottom")
        RC.check_figure(fig, "EM structure figure")
        out_png = Path(out_png)
        out_png.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_png, dpi=170, facecolor="white")
    finally:
        plt.close(fig)
    return dict(file=str(out_png), ports=[p["label"] for p in s.get("ports", [])], ref_planes=len(s.get("ref_planes", [])),
                mesh_overlay=bool(mesh and s.get("mesh")), section=bool(s.get("section")), not_modelled=s.get("not_modelled", ""))


def draw_response(r: dict, out_png: Path) -> dict:
    _need(r, ("f_hz", "curves", "band_hz"), "response")
    f = np.asarray(r["f_hz"], float) / 1e9
    lo, hi = (x / 1e9 for x in r["band_hz"])
    lims = r.get("limit") or {}
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.4))
    meta: dict[str, Any] = dict(limit_lines=0, band=[lo, hi], curves=[c["label"] for c in r["curves"]], limits=[])
    try:
        for ax, key, ylabel in ((axes[0], "s11_db", "|S11| (dB)"), (axes[1], "s21_db", "|S21| (dB)")):
            vals = []
            for c in r["curves"]:
                y = np.asarray(c[key], float)
                vals.append(y)
                ans = c.get("role", "answer") == "answer"
                ax.plot(f, y, color=NAVY if ans else ORANGE, lw=1.9 if ans else 1.5, ls="-" if ans else "--", label=c["label"], zorder=4)
            ax.axvspan(lo, hi, color="#2e7d32", alpha=0.18, zorder=1, label=f"5.8 GHz band ({lo * 1e3:.0f} to {hi * 1e3:.0f} MHz)")
            ymin, ymax = min(v.min() for v in vals), max(v.max() for v in vals)
            lim = lims.get(key)
            if lim:
                ymin, ymax = min(ymin, lim["value"]), max(ymax, lim["value"])
            span = (ymax - ymin) or 1.0
            ax.set_ylim(ymin - 0.12 * span, ymax + 0.2 * span)
            if lim:
                ax.axhline(lim["value"], color=RED, lw=1.3, zorder=3)
                kind = "max" if lim.get("kind", "max") == "max" else "min"
                ax.text(0.995, lim["value"], f" limit {kind} {lim['value']:g} dB: {lim.get('source', lim.get('label', ''))} ", transform=ax.get_yaxis_transform(),
                        ha="right", va="bottom", fontsize=9, color=RED, bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=1))
                meta["limit_lines"] += 1
                meta["limits"].append(dict(panel=key, value=lim["value"], source=lim.get("source", "")))
            else:
                ax.text(0.01, 0.02, "no limit set for this row", transform=ax.transAxes, fontsize=9, color=GREY, va="bottom")
            ax.set_xlim(f.min(), f.max())
            ax.set_xlabel("frequency (GHz)", fontsize=9)
            ax.set_ylabel(ylabel, fontsize=9)
            ax.grid(alpha=0.3)
            ax.tick_params(labelsize=9)
            ax.legend(fontsize=9, loc="best", framealpha=0.9)
        if r.get("title"):
            fig.suptitle(r["title"], fontsize=11, x=0.01, ha="left", color=NAVY)
        if r.get("view_label"):
            import textwrap
            fig.text(0.01, 0.005, "\n".join(textwrap.wrap(r["view_label"], 200)), fontsize=9, color="#1f2937", va="bottom")
        fig.tight_layout(rect=(0, 0.07, 1, 0.94))
        RC.check_figure(fig, "EM response figure")
        out_png = Path(out_png)
        out_png.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_png, dpi=170, facecolor="white")
    finally:
        plt.close(fig)
    meta["file"] = str(out_png)
    return meta


def draw(spec: dict, out_png: Path) -> dict:
    """Draw one `type: em` visual; returns what was drawn (ports, limits, band) for the audit and the tests."""
    view = spec.get("view", "structure")
    data = load(spec)
    if view == "structure":
        return draw_structure(data, out_png, mesh=bool(spec.get("mesh", False)))
    if view == "response":
        return draw_response(data, out_png)
    raise EmFigError(f"view must be structure or response (got {view!r})")
