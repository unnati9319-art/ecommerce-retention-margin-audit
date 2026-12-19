"""
Step 3: Execute SQL queries against store.db and save 4 executive charts.
Project: ecommerce-retention-margin-audit (Northstar Goods)

Outputs (outputs/):
  - 01_monthly_revenue_margin.png
  - 02_category_discount_margin.png
  - 03_channel_retention_profit.png
  - 04_cohort_retention_heatmap.png
"""

from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from matplotlib.colors import LinearSegmentedColormap

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "clean" / "store.db"
OUTPUTS_DIR = BASE_DIR / "outputs"
SQL_PATH = BASE_DIR / "sql" / "analysis.sql"

OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

# Clean, modern palette matching executive reporting conventions
NAVY = "#0f172a"
BLUE = "#2563eb"
TEAL = "#0d9488"
AMBER = "#d97706"
ROSE = "#e11d48"
SLATE = "#64748b"
LIGHT_BG = "#f8fafc"
GRID_COLOR = "#e2e8f0"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "axes.edgecolor": "#cbd5e1",
        "axes.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.dpi": 180,
    }
)


def load_sql_queries(path: Path) -> dict[str, str]:
    """Split analysis.sql into named queries Q1..Q7."""
    raw = path.read_text()
    blocks = [
        b.strip()
        for b in raw.split(";")
        if b.strip()
        and not all(line.strip().startswith("--") or not line.strip() for line in b.splitlines())
    ]
    return {f"Q{i}": sql for i, sql in enumerate(blocks, 1)}


def plot_monthly_revenue_margin(df: pd.DataFrame) -> None:
    months = [m[-2:] for m in df["order_month"]]
    labels = [pd.to_datetime(m + "-01").strftime("%b") for m in df["order_month"]]
    x = np.arange(len(df))

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(10.2, 6.2), sharex=True, gridspec_kw={"height_ratios": [1.35, 1]}
    )
    fig.subplots_adjust(hspace=0.22, top=0.84, bottom=0.10, left=0.09, right=0.96)

    # Highlight H2 promo zone (Jul-Dec: indices 5.5 to 11.5)
    for ax in (ax1, ax2):
        ax.axvspan(5.5, 11.5, color="#fef3c7", alpha=0.45, zorder=0)
        ax.grid(axis="y", color=GRID_COLOR, linewidth=0.7, zorder=0)

    # Top: Revenue vs Gross Profit
    ax1.plot(x, df["net_revenue"] / 1000, marker="o", color=BLUE, linewidth=2.4, label="Net Revenue ($K)", zorder=3)
    ax1.plot(x, df["gross_profit"] / 1000, marker="s", color=TEAL, linewidth=2.4, label="Gross Profit ($K)", zorder=3)
    ax1.fill_between(x, df["gross_profit"] / 1000, df["net_revenue"] / 1000, color=BLUE, alpha=0.08, zorder=1)
    ax1.set_ylabel("USD ($ Thousands)", fontsize=9.5, color=NAVY, fontweight="bold")
    ax1.set_ylim(0, 73)
    ax1.yaxis.set_major_formatter(mtick.StrMethodFormatter("${x:.0f}K"))
    ax1.legend(loc="upper left", frameon=True, facecolor="white", edgecolor="#e2e8f0", fontsize=8.8)

    # Subtle direct annotations on key points
    ax1.annotate(
        "H2 Promo Surge (Electronics ~24% avg off)",
        xy=(8.5, 65.5), ha="center", va="center", fontsize=8.4, color="#92400e", fontweight="bold",
    )
    ax1.annotate(
        "$54.3K", (8, df.loc[8, "net_revenue"] / 1000),
        textcoords="offset points", xytext=(0, 8), ha="center", fontsize=7.8, color=BLUE, fontweight="bold",
    )
    ax1.annotate(
        "$16.1K", (11, df.loc[11, "gross_profit"] / 1000),
        textcoords="offset points", xytext=(0, -13), ha="center", fontsize=7.6, color=TEAL, fontweight="bold",
    )

    # Bottom: Gross Margin %
    ax2.plot(x, df["gross_margin_pct"], marker="o", color=ROSE, linewidth=2.4, label="Gross Margin %", zorder=3)
    ax2.axhline(df["gross_margin_pct"].iloc[:6].mean(), xmin=0, xmax=0.5, linestyle="--", color=SLATE, linewidth=1.2)
    ax2.text(2.5, 44.5, f"H1 Avg: {df['gross_margin_pct'].iloc[:6].mean():.1f}%", ha="center", fontsize=8, color=SLATE, fontweight="bold")
    ax2.set_ylabel("Gross Margin (%)", fontsize=9.5, color=NAVY, fontweight="bold")
    ax2.set_ylim(24, 48)
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=9, color=NAVY)
    ax2.set_xlabel("2025 Month (Completed Orders Only)", fontsize=9, color=SLATE, labelpad=6)

    for idx in [0, 5, 6, 8, 11]:
        val = df.loc[idx, "gross_margin_pct"]
        offset_y = -13 if idx in [6, 8, 11] else 8
        ax2.annotate(f"{val:.1f}%", (idx, val), textcoords="offset points", xytext=(0, offset_y), ha="center", fontsize=7.6, color=ROSE, fontweight="bold")

    fig.suptitle(
        "H2 Revenue Rose, But Gross Profit Stalled as Margin Fell ~10 Points",
        x=0.09, ha="left", fontsize=13, fontweight="bold", color=NAVY, y=0.955,
    )
    fig.text(
        0.09, 0.902,
        "Northstar Goods 2025  •  Monthly Net Revenue, Gross Profit, and Gross Margin % (n = 1,357 completed orders)",
        fontsize=8.8, color=SLATE,
    )
    out = OUTPUTS_DIR / "01_monthly_revenue_margin.png"
    fig.savefig(out)
    plt.close(fig)
    print(f"Saved: {out}")


def plot_category_discount_margin(df_cat: pd.DataFrame, df_tier: pd.DataFrame) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.8, 4.9))
    fig.subplots_adjust(wspace=0.28, top=0.79, bottom=0.16, left=0.07, right=0.97)

    # Left: H1 vs H2 Margin % by Category
    cats = ["Electronics", "Home", "Kitchen", "Fitness"]
    h1 = [df_cat[(df_cat["category"] == c) & (df_cat["half_year"].str.startswith("H1"))]["gross_margin_pct"].iloc[0] for c in cats]
    h2 = [df_cat[(df_cat["category"] == c) & (df_cat["half_year"].str.startswith("H2"))]["gross_margin_pct"].iloc[0] for c in cats]
    x = np.arange(len(cats))
    w = 0.36

    b1 = ax1.bar(x - w / 2, h1, width=w, color=BLUE, label="H1 (Jan–Jun)", zorder=3)
    b2 = ax1.bar(x + w / 2, h2, width=w, color=ROSE, label="H2 (Jul–Dec)", zorder=3)
    ax1.grid(axis="y", color=GRID_COLOR, linewidth=0.7, zorder=0)
    ax1.set_title("Gross Margin % by Category (H1 vs. H2)", fontsize=10, fontweight="bold", color=NAVY, pad=10)
    ax1.set_xticks(x)
    ax1.set_xticklabels(cats, fontsize=9, color=NAVY)
    ax1.set_ylim(0, 68)
    ax1.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax1.legend(frameon=True, facecolor="white", edgecolor="#e2e8f0", fontsize=8.3)

    for bars in (b1, b2):
        for bar in bars:
            val = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, val + 1.2, f"{val:.1f}%", ha="center", va="bottom", fontsize=7.6, color=NAVY, fontweight="bold")

    # Right: Margin % by Discount Tier
    tiers = df_tier["discount_tier"].tolist()
    short_labels = ["0%\n(Full Price)", "1–15%\n(Moderate)", "16–25%\n(Steep)", "26%+\n(Heavy Promo)"]
    margins = df_tier["gross_margin_pct"].tolist()
    colors = [TEAL, BLUE, AMBER, ROSE]
    x2 = np.arange(len(tiers))

    bars2 = ax2.bar(x2, margins, width=0.58, color=colors, zorder=3)
    ax2.grid(axis="y", color=GRID_COLOR, linewidth=0.7, zorder=0)
    ax2.set_title("Gross Margin % by Discount Tier", fontsize=10, fontweight="bold", color=NAVY, pad=10)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(short_labels, fontsize=8.4, color=NAVY)
    ax2.set_ylim(0, 62)
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))

    for bar, profit in zip(bars2, df_tier["gross_profit"]):
        val = bar.get_height()
        ax2.text(
            bar.get_x() + bar.get_width() / 2, val + 1.2,
            f"{val:.1f}%\n(${profit/1000:.1f}K)",
            ha="center", va="bottom", fontsize=7.5, color=NAVY, fontweight="bold",
        )

    fig.suptitle(
        "Discounts Above 15% Slashed Electronics Margin From 35% to 20%",
        x=0.07, ha="left", fontsize=13, fontweight="bold", color=NAVY, y=0.945,
    )
    fig.text(
        0.07, 0.885,
        "H2 Electronics avg discount jumped to 24.3% (vs. 6.1% in H1)  •  Heavy promos (26%+) earned only $6.2K gross profit on $54.8K revenue",
        fontsize=8.6, color=SLATE, parse_math=False,
    )
    out = OUTPUTS_DIR / "02_category_discount_margin.png"
    fig.savefig(out)
    plt.close(fig)
    print(f"Saved: {out}")


def plot_channel_retention_profit(df: pd.DataFrame) -> None:
    df = df.sort_values("repeat_rate_pct", ascending=True).reset_index(drop=True)
    y = np.arange(len(df))
    labels = [f"{r['acquisition_channel']}\n(n = {int(r['buying_customers'])} buyers)" for _, r in df.iterrows()]
    colors = [ROSE if c == "Instagram Ads" else (AMBER if c == "Google Shopping" else (BLUE if c == "Organic Search" else TEAL)) for c in df["acquisition_channel"]]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.6), sharey=True)
    fig.subplots_adjust(wspace=0.14, top=0.77, bottom=0.15, left=0.19, right=0.95)

    # Left: Repeat Buyer Rate
    bars1 = ax1.barh(y, df["repeat_rate_pct"], height=0.58, color=colors, zorder=3)
    ax1.grid(axis="x", color=GRID_COLOR, linewidth=0.7, zorder=0)
    ax1.set_title("Repeat Buyer Rate (%)", fontsize=10, fontweight="bold", color=NAVY, pad=10)
    ax1.set_xlim(0, 66)
    ax1.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax1.set_yticks(y)
    ax1.set_yticklabels(labels, fontsize=8.8, color=NAVY, fontweight="bold")
    for bar in bars1:
        val = bar.get_width()
        ax1.text(val + 1.0, bar.get_y() + bar.get_height() / 2, f"{val:.1f}%", va="center", fontsize=8.3, color=NAVY, fontweight="bold")

    # Right: Gross Profit per Buyer
    bars2 = ax2.barh(y, df["profit_per_buyer"], height=0.58, color=colors, zorder=3)
    ax2.grid(axis="x", color=GRID_COLOR, linewidth=0.7, zorder=0)
    ax2.set_title("Avg Gross Profit per Buyer ($)", fontsize=10, fontweight="bold", color=NAVY, pad=10)
    ax2.set_xlim(0, 385)
    ax2.xaxis.set_major_formatter(mtick.StrMethodFormatter("${x:.0f}"))
    for bar, disc in zip(bars2, df["avg_discount_pct"]):
        val = bar.get_width()
        ax2.text(
            val + 4.5, bar.get_y() + bar.get_height() / 2,
            f"${val:.0f}  ({disc:.1f}% avg off)",
            va="center", fontsize=7.9, color=NAVY, fontweight="bold",
        )

    fig.suptitle(
        "Instagram Ads Brought the Most Buyers — Yet Worst Loyalty & Profit",
        x=0.05, ha="left", fontsize=13, fontweight="bold", color=NAVY, y=0.94,
    )
    fig.text(
        0.05, 0.875,
        "Email/Referral buyers repeat at 4.7x the rate of Instagram buyers and generate 81% more gross profit per customer",
        fontsize=8.7, color=SLATE,
    )
    out = OUTPUTS_DIR / "03_channel_retention_profit.png"
    fig.savefig(out)
    plt.close(fig)
    print(f"Saved: {out}")


def plot_cohort_heatmap(df: pd.DataFrame) -> None:
    cols = ["m0_pct", "m1_pct", "m2_pct", "m3_pct", "m4_pct"]
    col_labels = ["Month 0\n(First Buy)", "Month 1", "Month 2", "Month 3", "Month 4"]
    row_labels = [f"{r['cohort_month']}  (n={int(r['cohort_size'])})" for _, r in df.iterrows()]

    data = df[cols].to_numpy(dtype=float)

    # Custom color scale anchored at 0-40% (so M1-M4 differences pop visually)
    cmap = LinearSegmentedColormap.from_list(
        "cohort_blue", ["#f1f5f9", "#bfdbfe", "#3b82f6", "#1e3a8a"]
    )
    # Use masked display array: clip color scaling to 0..42% for M1-M4 readability while M0 renders dark navy
    display_data = np.where(np.isnan(data), np.nan, np.minimum(data, 42.0))

    fig, ax = plt.subplots(figsize=(9.8, 6.2))
    fig.subplots_adjust(top=0.81, bottom=0.08, left=0.20, right=0.83)

    cmap.set_bad(color="#f1f5f9")
    ax.imshow(display_data, cmap=cmap, aspect="auto", vmin=0, vmax=42)

    # Draw cell borders & annotations
    n_rows, n_cols = data.shape
    for r in range(n_rows):
        for c in range(n_cols):
            val = data[r, c]
            if np.isnan(val):
                txt, color, weight = "—", "#94a3b8", "normal"
            elif c == 0:
                txt, color, weight = "100%", "white", "bold"
            else:
                txt = f"{val:.1f}%"
                color = "white" if val >= 24.0 else NAVY
                weight = "bold" if c == 1 else "normal"
            ax.text(c, r, txt, ha="center", va="center", fontsize=8.8, color=color, fontweight=weight)

    # Subtle separator line between H1 and H2 cohorts (after row index 5 = 2025-06)
    ax.axhline(5.5, color=ROSE, linewidth=2.0, linestyle="--")
    ax.text(4.58, 5.5, "H2 Instagram\nsurge starts\nhere", fontsize=7.8, color=ROSE, fontweight="bold", va="center", ha="left", clip_on=False)

    ax.set_xticks(np.arange(n_cols))
    ax.set_xticklabels(col_labels, fontsize=9, fontweight="bold", color=NAVY)
    ax.xaxis.tick_top()
    ax.set_yticks(np.arange(n_rows))
    ax.set_yticklabels(row_labels, fontsize=8.8, color=NAVY)

    # Thin white grid lines between cells
    ax.set_xticks(np.arange(-0.5, n_cols, 1), minor=True)
    ax.set_yticks(np.arange(-0.5, n_rows, 1), minor=True)
    ax.grid(which="minor", color="white", linestyle="-", linewidth=1.8)
    ax.tick_params(which="minor", bottom=False, left=False, top=False)
    for spine in ax.spines.values():
        spine.set_visible(False)

    fig.suptitle(
        "Cohort Retention Fell by Half From May (35.8%) to November (17.4%)",
        x=0.06, ha="left", fontsize=12.8, fontweight="bold", color=NAVY, y=0.955,
    )
    fig.text(
        0.06, 0.902,
        "% of customers making a repeat completed order after their first-order month  •  Future months masked as '—' (right-censored)",
        fontsize=8.3, color=SLATE,
    )

    out = OUTPUTS_DIR / "04_cohort_retention_heatmap.png"
    fig.savefig(out)
    plt.close(fig)
    print(f"Saved: {out}")


def main():
    queries = load_sql_queries(SQL_PATH)
    with sqlite3.connect(DB_PATH) as conn:
        df_monthly = pd.read_sql_query(queries["Q2"], conn)
        df_cat = pd.read_sql_query(queries["Q3"], conn)
        df_tier = pd.read_sql_query(queries["Q4"], conn)
        df_channel = pd.read_sql_query(queries["Q6"], conn)
        df_cohort = pd.read_sql_query(queries["Q7"], conn)

    plot_monthly_revenue_margin(df_monthly)
    plot_category_discount_margin(df_cat, df_tier)
    plot_channel_retention_profit(df_channel)
    plot_cohort_heatmap(df_cohort)
    print("\nAll 4 charts generated successfully.")


if __name__ == "__main__":
    main()
