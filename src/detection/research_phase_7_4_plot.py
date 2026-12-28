"""Render only aggregate Phase 7.4 results using the existing research environment."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter

from src.detection.research_phase_7_4 import OUT, PANEL, read, digest


def render():
    files = read(OUT/"manifest.json")["outputs"]
    def table(name):
        key = name+".csv"
        if digest(OUT/key) != files[key]:
            raise ValueError("Changed analysis")
        return pd.read_csv(OUT/key).query("cohort == 'common'")

    plt.rcParams.update({"axes.spines.top":False, "axes.spines.right":False,
                         "font.size":10, "text.color":"#17364d", "axes.labelcolor":"#17364d"})
    fig, (left, right) = plt.subplots(1, 2, figsize=(12,5.3))
    fig.subplots_adjust(left=.075, right=.97, bottom=.215, top=.765, wspace=.55)
    fig.text(.055,.925,"Inspection yield and sources of error",weight="bold",fontsize=17)
    fig.text(.055,.865,"1,035-day histories   /   12,659 development consumers   /   936 proxy positives",fontsize=11)
    pr, budgets = table("pr_curve"), table("budgets")
    for arm, name, color in zip(PANEL, ("Clean blend","Gap-trained blend"), ("#007768","#b1531c")):
        r = pr[pr.model == arm]
        left.plot(r.recall,r.precision,color=color,lw=1.6,label=name)
        if arm == PANEL[0]:
            for k in (100,500,1000,2000):
                b = budgets[(budgets.model==arm)&(budgets.budget==k)].iloc[0]
                left.scatter(b.recall,b.precision,s=28,color=color,zorder=4)
                left.annotate(f"{k:,}", (b.recall,b.precision),xytext=(6,6),
                              textcoords="offset points",weight="bold")
    left.set(xlim=(0,1),ylim=(0,1.04),xlabel="Recall",ylabel="Precision")
    left.xaxis.set_major_formatter(PercentFormatter(1))
    left.yaxis.set_major_formatter(PercentFormatter(1))
    left.grid(alpha=.14)
    left.legend(frameon=False,loc="lower left")
    left.set_title("Visits on the clean blend’s ranked list",loc="left",weight="bold",pad=12)
    a = table("attribution")
    a = a[a.model == PANEL[0]].sort_values("f1_loss_share",ascending=True)
    labels = {"long_zero":"Sustained zeros","quality_gap":"Missingness","abrupt":"Abrupt changes",
              "repeating_season":"Seasonality","high_load":"High load","none_of_five":"None of the five"}
    bars = right.barh(np.arange(len(a)),a.f1_loss_share,color=["#93a5b4" if g=="none_of_five"
                       else "#007768" for g in a.group],height=.63)
    right.set_yticks(np.arange(len(a)),[labels[g] for g in a.group])
    right.bar_label(bars,labels=[f"{v:.1%}" for v in a.f1_loss_share],padding=4)
    right.set_xlim(0,.45)
    right.set_xticks([0,.1,.2,.3,.4])
    right.xaxis.set_major_formatter(PercentFormatter(1))
    right.set_title("Share of the clean blend’s F1 deficit",loc="left",weight="bold",pad=12)
    right.set_xlabel("Share of 828 errors")
    fig.text(.055,.045,"Each error is split equally across its observed markers. Shares describe overlap and do not estimate causal effects.",
             color="#425d70",fontsize=9.5)
    fig.savefig(OUT/"inspection_tradeoffs.png",dpi=145)
    plt.close(fig)


if __name__ == "__main__":
    render()
