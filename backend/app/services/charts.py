import os
from collections import defaultdict
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx

from app.core.config import settings
from app.services.graph_store import EvidenceGraphView


def _ensure_media_dir(user_id: str) -> Path:
    out_dir = Path(settings.MEDIA_DIR) / user_id
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def generate_tier_breakdown_chart(user_id: str, graph_view: EvidenceGraphView) -> str:
    out_dir = _ensure_media_dir(user_id)
    out_path = out_dir / "tier_breakdown_chart.png"

    breakdown = graph_view.tier_breakdown()["counts"]
    labels = ["T1 (Source Attested)", "T3 (Owner Documentary)", "T4 (Self Declared)"]
    values = [
        breakdown["T1_source_attested"],
        breakdown["T3_owner_documentary"],
        breakdown["T4_self_declared"],
    ]
    colors = ["#2e7d32", "#1565c0", "#ef6c00"]

    fig, ax = plt.subplots(figsize=(6, 3.8))
    if sum(values) == 0:
        ax.text(0.5, 0.5, "No evidence nodes yet", ha="center", va="center", fontsize=12)
        ax.set_axis_off()
    else:
        bars = ax.bar(labels, values, color=colors)
        ax.set_title("Evidence Strength by Tier")
        ax.set_ylabel("Node Count")
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{int(h)}", xy=(bar.get_x() + bar.get_width() / 2, h),
                        xytext=(0, 3), textcoords="offset points", ha="center", va="bottom")
    plt.tight_layout()
    plt.savefig(out_path, dpi=120)
    plt.close(fig)
    return f"/media/{user_id}/tier_breakdown_chart.png"


def generate_revenue_trend_chart(user_id: str, graph_view: EvidenceGraphView) -> str:
    out_dir = _ensure_media_dir(user_id)
    out_path = out_dir / "revenue_trend_chart.png"

    monthly_rev: dict[str, float] = defaultdict(float)
    monthly_exp: dict[str, float] = defaultdict(float)

    for n in graph_view.get_nodes():
        amt = n.get("amount")
        d_str = n.get("date")
        if amt is None or not d_str:
            continue
        ym = str(d_str)[:7]
        cat = n.get("category")
        if cat == "revenue":
            monthly_rev[ym] += float(amt)
        elif cat == "expense":
            monthly_exp[ym] += float(amt)

    months = sorted(set(monthly_rev.keys()) | set(monthly_exp.keys()))
    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    if not months:
        ax.text(0.5, 0.5, "No dated revenue/expense data yet", ha="center", va="center", fontsize=11)
        ax.set_axis_off()
    else:
        rev_vals = [monthly_rev[m] for m in months]
        exp_vals = [monthly_exp[m] for m in months]
        ax.plot(months, rev_vals, marker="o", label="Revenue", color="#2e7d32")
        ax.plot(months, exp_vals, marker="s", label="Expense", color="#c62828")
        ax.set_title("Monthly Revenue vs Expense Trend (INR)")
        ax.set_ylabel("Amount (INR)")
        ax.legend()
        plt.xticks(rotation=30, ha="right")
    plt.tight_layout()
    plt.savefig(out_path, dpi=120)
    plt.close(fig)
    return f"/media/{user_id}/revenue_trend_chart.png"


def generate_evidence_graph_render(user_id: str, graph_view: EvidenceGraphView) -> str:
    out_dir = _ensure_media_dir(user_id)
    out_path = out_dir / "evidence_graph_render.png"

    g = nx.node_link_graph(graph_view.to_node_link_data(), directed=True)
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    if g.number_of_nodes() == 0:
        ax.text(0.5, 0.5, "Empty Evidence Graph", ha="center", va="center", fontsize=12)
        ax.set_axis_off()
    else:
        pos = nx.spring_layout(g, seed=42)
        color_map = {
            "T1_source_attested": "#66bb6a",
            "T3_owner_documentary": "#42a5f5",
            "T4_self_declared": "#ffa726",
        }
        node_colors = [
            color_map.get(g.nodes[n].get("tier", "T4_self_declared"), "#bdbdbd")
            for n in g.nodes()
        ]
        labels = {
            n: f"{g.nodes[n].get('category', '')[:3]}\n₹{g.nodes[n].get('amount') or '?'}"
            for n in g.nodes()
        }
        nx.draw(
            g,
            pos,
            ax=ax,
            with_labels=True,
            labels=labels,
            node_color=node_colors,
            node_size=900,
            font_size=7,
            arrows=True,
        )
        ax.set_title("Business Evidence & Corroboration Graph")
    plt.tight_layout()
    plt.savefig(out_path, dpi=120)
    plt.close(fig)
    return f"/media/{user_id}/evidence_graph_render.png"


def generate_all_dossier_charts(user_id: str, graph_view: EvidenceGraphView) -> dict[str, str]:
    return {
        "tier_breakdown_chart": generate_tier_breakdown_chart(user_id, graph_view),
        "revenue_trend_chart": generate_revenue_trend_chart(user_id, graph_view),
        "evidence_graph_render": generate_evidence_graph_render(user_id, graph_view),
    }
