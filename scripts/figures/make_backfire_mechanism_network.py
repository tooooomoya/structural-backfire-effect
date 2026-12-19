#!/usr/bin/env python3
"""Render the structural backfire mechanism schematic (Fig. 4)."""
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle

OUT = Path(__file__).resolve().parents[2] / "tex" / "figures" / "backfire-mechanism-network.png"

BLUE = np.array([42, 120, 214]) / 255.0
MID = np.array([179, 177, 169]) / 255.0
RED = np.array([227, 73, 72]) / 255.0


def opinion_color(o: float):
    if o < 0:
        t = min(1.0, -o)
        return tuple(MID + (RED - MID) * t)
    t = min(1.0, o)
    return tuple(MID + (BLUE - MID) * t)


INK = "#1F2937"
MUTED = "#6B7280"
FRAME = "#D5DAE1"
BAND = "#F3F4F6"
OPP_HEX = "#E34948"
CUT = "#111827"

# Canvas in inches (2 rows: 2 panels on top, 1 panel centered on bottom + legend)
W, H = 12.80, 9.25
PW, PH = 6.00, 3.85
HEAD = 0.56
R = 0.22

ORIGINS = [
    (0.25, 0.22),   # (a) top-left
    (6.55, 0.22),   # (b) top-right
    (3.40, 4.30),   # (c) bottom-center
]

HUB_Y = 0.90
USER_Y = 2.40
POS = {
    "HO1": (0.72, HUB_Y),
    "HO2": (1.72, HUB_Y),
    "T0":  (2.95, HUB_Y),
    "T1":  (4.25, HUB_Y),
    "HT":  (5.40, HUB_Y),
    "O1":  (0.58, USER_Y),
    "O2":  (1.38, USER_Y),
    "F1":  (2.28, USER_Y),
    "F2":  (3.18, USER_Y),
}


def main() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Liberation Sans", "Calibri"],
    })

    fig, ax = plt.subplots(figsize=(W, H), dpi=220)
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    fig.patch.set_facecolor("white")

    def draw_panel(idx: int, title: str, st: dict):
        px, py = ORIGINS[idx]
        X = lambda x: px + x
        Y = lambda y: py + HEAD + y

        ax.add_patch(Rectangle((px, py), PW, PH, facecolor="white", edgecolor=FRAME, lw=1.1, zorder=1))
        ax.text(px + 0.14, py + HEAD / 2, title, fontsize=13.5, fontweight="bold", color=INK,
                ha="left", va="center", zorder=5)

        ax.add_patch(Rectangle((px + 0.10, Y(0.04)), PW - 0.20, 1.38, facecolor=BAND, edgecolor="none", zorder=2))
        ax.add_patch(Rectangle((px + 0.10, Y(1.56)), PW - 0.20, 1.64, facecolor=BAND, edgecolor="none", zorder=2))
        ax.text(px + PW - 0.18, Y(1.33), "Hubs", fontsize=10.5, style="italic", color=MUTED,
                ha="right", va="bottom", zorder=4)
        ax.text(px + PW - 0.18, Y(3.12), "General users", fontsize=10.5, style="italic", color=MUTED,
                ha="right", va="bottom", zorder=4)

        def draw_edge(a: str, b: str, color=MUTED, lw=1.4, ls="-"):
            x1, y1 = POS[a]
            x2, y2 = POS[b]
            dx, dy = x2 - x1, y2 - y1
            L = np.hypot(dx, dy)
            ux, uy = dx / L, dy / L
            sx, sy = x1 + ux * (R + 0.02), y1 + uy * (R + 0.02)
            ex, ey = x2 - ux * (R + 0.04), y2 - uy * (R + 0.04)
            arr = FancyArrowPatch(
                (X(sx), Y(sy)), (X(ex), Y(ey)),
                arrowstyle="-|>,head_length=6.5,head_width=3.8",
                color=color, lw=lw, linestyle=ls, zorder=4,
                mutation_scale=1.0,
            )
            ax.add_patch(arr)
            return (sx + ex) / 2, (sy + ey) / 2

        def draw_cross(cx: float, cy: float):
            d = 0.11
            ax.plot([X(cx - d), X(cx + d)], [Y(cy - d), Y(cy + d)], color=CUT, lw=2.8, zorder=7)
            ax.plot([X(cx - d), X(cx + d)], [Y(cy + d), Y(cy - d)], color=CUT, lw=2.8, zorder=7)

        t_key = "T1" if st.get("shifted") else "T0"
        t_op = 0.95 if st.get("shifted") else 0.0

        draw_edge("O1", "HO1")
        draw_edge("O2", "HO2")
        draw_edge("F1", "HO1")
        draw_edge("F2", "HO2")
        if st.get("echo"):
            draw_edge("F1", "HO2")
            draw_edge("F2", "HO1")
        if st.get("followT"):
            draw_edge("F1", t_key)
            draw_edge("F2", t_key)
        if st.get("unfollowT"):
            for f in ("F1", "F2"):
                mx, my = draw_edge(f, "T1", color=CUT, lw=1.6, ls="--")
                draw_cross(mx, my)

        if st.get("echoBox"):
            ax.add_patch(FancyBboxPatch(
                (X(0.16), Y(0.14)), 3.38, 2.94,
                boxstyle="round,pad=0.02,rounding_size=0.25",
                facecolor="none", edgecolor=OPP_HEX, lw=1.8, linestyle="--", zorder=5,
            ))

        def draw_node(key: str, op: float, focus: bool = False, ghost: bool = False):
            x, y = POS[key]
            fc = "none" if ghost else opinion_color(op)
            ec = INK if focus else MUTED
            lw = 2.6 if focus else 1.1
            ls = "--" if ghost else "-"
            ax.add_patch(Circle((X(x), Y(y)), R, facecolor=fc, edgecolor=ec, lw=lw, linestyle=ls, zorder=6))

        draw_node("O1", -0.8)
        draw_node("O2", -0.8)
        draw_node("HO1", -0.9)
        draw_node("HO2", -0.9)
        draw_node("F1", st["fOpinion"], focus=True)
        draw_node("F2", st["fOpinion"], focus=True)
        if st.get("showShift"):
            draw_node("T0", 0.0, ghost=True)
        draw_node(t_key, t_op)
        draw_node("HT", 0.95)

        if st.get("showShift"):
            x0 = POS["T0"][0]
            x1 = POS["T1"][0]
            ay = 0.56
            arr = FancyArrowPatch(
                (X(x0), Y(ay)), (X(x1), Y(ay)),
                arrowstyle="-|>,head_length=6.5,head_width=4.0",
                color=INK, lw=1.9, zorder=7,
            )
            ax.add_patch(arr)
            ax.text(X((x0 + x1) / 2), Y(0.46), "Target hub: gradual\nopinion shift (\u0394 per step)",
                    fontsize=11.0, fontweight="bold", color=INK, ha="center", va="bottom",
                    linespacing=1.15, zorder=7)

        for text, x, y, opt in st.get("labels", []):
            ax.text(
                X(x), Y(y), text,
                fontsize=opt.get("fs", 11.5),
                fontweight="bold" if opt.get("bold") else "normal",
                color=opt.get("color", MUTED),
                ha=opt.get("ha", "center"),
                va=opt.get("va", "bottom"),
                zorder=7,
            )

    HUBLBL_Y = 0.56
    draw_panel(0, "(a) Before manipulation", {
        "fOpinion": -0.25,
        "followT": True,
        "labels": [
            ("Opposing hubs", 1.22, HUBLBL_Y, {}),
            ("Target hub", POS["T0"][0], HUBLBL_Y, {"color": INK, "bold": True}),
            ("Target-side hub", PW - 0.16, HUBLBL_Y, {"ha": "right"}),
            ("Moderate followers", 2.73, 2.94, {"color": INK, "bold": True}),
        ],
    })

    draw_panel(1, "(b) \u2460 Unfollowing and \u2461 bridge loss", {
        "fOpinion": -0.25,
        "shifted": True,
        "showShift": True,
        "unfollowT": True,
        "labels": [
            ("Moderate followers", 2.73, 2.94, {"color": INK, "bold": True}),
        ],
    })

    draw_panel(2, "(c) \u2462 Echo chamber", {
        "fOpinion": -0.60,
        "echo": True,
        "echoBox": True,
        "shifted": True,
        "labels": [
            ("Target hub", POS["T1"][0], HUBLBL_Y, {"color": INK, "bold": True}),
            ("Echo chamber", 1.85, 2.94, {"color": OPP_HEX, "bold": True}),
        ],
    })

    ax.text(ORIGINS[2][0] + PW / 2, ORIGINS[2][1] + PH + 0.26,
            "\u2463 Opposing posting grows relative to targeted posting",
            fontsize=12.8, fontweight="bold", color=INK, ha="center", va="center", zorder=6)

    LY = 8.78
    ax.text(1.05, LY, "Opinion", fontsize=12.2, fontweight="bold", color=INK, ha="left", va="center")

    bar_x, bar_w, bar_h = 2.08, 3.30, 0.16
    grad = np.linspace(-1, 1, 256)
    rgb = np.array([opinion_color(v) for v in grad]).reshape(1, 256, 3)
    ax.imshow(rgb, extent=[bar_x, bar_x + bar_w, LY + bar_h / 2, LY - bar_h / 2], aspect="auto", zorder=4)
    for frac, lbl in [(0.0, "Opposing"), (0.5, "Neutral"), (1.0, "Target")]:
        ax.text(bar_x + frac * bar_w, LY + 0.24, lbl, fontsize=11.0, color=MUTED, ha="center", va="center")

    ax.add_patch(FancyArrowPatch((6.05, LY), (6.65, LY), arrowstyle="-|>,head_length=6.5,head_width=3.8",
                                 color=MUTED, lw=1.7, zorder=5))
    ax.text(6.78, LY, "follows", fontsize=12.2, color=MUTED, ha="left", va="center")

    ax.add_patch(FancyArrowPatch((7.90, LY), (8.50, LY), arrowstyle="-|>,head_length=6.5,head_width=3.8",
                                 color=CUT, lw=1.7, linestyle="--", zorder=5))
    ax.text(8.63, LY, "unfollows", fontsize=12.2, color=MUTED, ha="left", va="center")

    ax.add_patch(Circle((10.18, LY), 0.13, facecolor=opinion_color(-0.25), edgecolor=INK, lw=2.4, zorder=5))
    ax.text(10.42, LY, "focus users", fontsize=12.2, color=MUTED, ha="left", va="center")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=220, bbox_inches="tight", pad_inches=0.06, facecolor="white")
    print("Saved:", OUT)


if __name__ == "__main__":
    main()
