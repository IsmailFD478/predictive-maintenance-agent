"""Export reproducible exploratory figures from the prepared official splits."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def main():
    out = Path("reports/scania")
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for split in ("train", "validation", "test"):
        df = pd.read_parquet(f"data/processed/scania/{split}.parquet")
        rows.append(
            {
                "split": split,
                "examples": len(df),
                "vehicles": df.vehicle_id.nunique(),
                "positive_fraction": df.target.mean(),
            }
        )
        fig, ax = plt.subplots()
        df.target.value_counts().reindex([0, 1], fill_value=0).plot.bar(ax=ax)
        ax.set(
            title=f"{split}: repair within 48 steps", xlabel="Target", ylabel="Landmark examples"
        )
        fig.tight_layout()
        fig.savefig(out / f"{split}-classes.png", dpi=160)
        plt.close(fig)
    pd.DataFrame(rows).to_csv(out / "summary.csv", index=False)
    (out / "source.json").write_text(
        Path("docs/scania-source-manifest.json").read_text(), newline="\n"
    )


if __name__ == "__main__":
    main()
