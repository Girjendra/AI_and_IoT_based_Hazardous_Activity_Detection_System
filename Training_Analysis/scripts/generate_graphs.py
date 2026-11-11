"""
Training Analysis Graph Generator
=================================

Expected project structure:

Training_Analysis/
├── data/
│   └── training_metrics.csv
├── graphs/
├── scripts/
│   └── generate_graphs.py
└── Training_Analysis_Report.xlsx

Run from the Training_Analysis folder:
    python scripts/generate_graphs.py

The script uses only recorded values. Missing epochs remain gaps in graphs.
"""

from pathlib import Path
import sys
import pandas as pd
import matplotlib.pyplot as plt

# Project paths are resolved relative to this script's parent folder.
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_DIR / "data" / "training_metrics.csv"
GRAPHS_DIR = PROJECT_DIR / "graphs"
REPORT_FILE = PROJECT_DIR / "Training_Analysis_Report.xlsx"

# Columns expected in the master CSV.
METRICS = {
    "train_box": "train/box_loss",
    "train_cls": "train/cls_loss",
    "train_dfl": "train/dfl_loss",
    "val_box": "val/box_loss",
    "val_cls": "val/cls_loss",
    "val_dfl": "val/dfl_loss",
    "precision": "metrics/precision(B)",
    "recall": "metrics/recall(B)",
    "map50": "metrics/mAP50(B)",
    "map50_95": "metrics/mAP50-95(B)",
}

def require_columns(data, columns):
    missing = [column for column in columns if column not in data.columns]
    if missing:
        raise ValueError(
            "The master CSV is missing expected columns: "
            + ", ".join(missing)
        )

def save_line_plot(data, columns, labels, title, y_label, filename):
    """Plot available values only; NaNs create visible gaps."""
    available = [
        (column, label)
        for column, label in zip(columns, labels)
        if column in data.columns and data[column].notna().any()
    ]

    fig, ax = plt.subplots(figsize=(11, 6))

    if not available:
        ax.text(
            0.5, 0.5,
            "No recorded values available for this graph.",
            ha="center", va="center",
            transform=ax.transAxes
        )
        ax.set_axis_off()
    else:
        for column, label in available:
            ax.plot(
                data["epoch"],
                data[column],
                marker="o",
                markersize=3,
                linewidth=1.6,
                label=label
            )
        ax.set_xlabel("Epoch")
        ax.set_ylabel(y_label)
        ax.set_xlim(1, 100)
        ax.grid(True, alpha=0.3)
        ax.legend()
        ax.set_title(title)

    fig.tight_layout()
    output = GRAPHS_DIR / filename
    fig.savefig(output, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved graph: {output}")

def main():
    if not DATA_FILE.exists():
        raise FileNotFoundError(
            f"Master CSV not found: {DATA_FILE}\n"
            "Place training_metrics.csv inside the data folder."
        )

    GRAPHS_DIR.mkdir(parents=True, exist_ok=True)

    data = pd.read_csv(DATA_FILE)
    require_columns(data, ["epoch"])

    data["epoch"] = pd.to_numeric(data["epoch"], errors="coerce")
    data = data.sort_values("epoch").reset_index(drop=True)

    # Convert metric columns to numeric without replacing missing values.
    for column in METRICS.values():
        if column in data.columns:
            data[column] = pd.to_numeric(data[column], errors="coerce")

    # 1. Training losses
    save_line_plot(
        data,
        [METRICS["train_box"], METRICS["train_cls"], METRICS["train_dfl"]],
        ["Training box loss", "Training classification loss", "Training DFL loss"],
        "Training Loss vs Epoch",
        "Loss",
        "training_loss.png"
    )

    # 2. Validation losses (only where actual values exist)
    save_line_plot(
        data,
        [METRICS["val_box"], METRICS["val_cls"], METRICS["val_dfl"]],
        ["Validation box loss", "Validation classification loss", "Validation DFL loss"],
        "Validation Loss vs Epoch",
        "Loss",
        "validation_loss.png"
    )

    # 3. Precision and recall
    save_line_plot(
        data,
        [METRICS["precision"], METRICS["recall"]],
        ["Precision", "Recall"],
        "Precision and Recall vs Epoch",
        "Score",
        "precision_recall.png"
    )

    # 4. mAP@50
    save_line_plot(
        data,
        [METRICS["map50"]],
        ["mAP@50"],
        "mAP@50 vs Epoch",
        "mAP@50",
        "map50.png"
    )

    # 5. mAP@50-95
    save_line_plot(
        data,
        [METRICS["map50_95"]],
        ["mAP@50–95"],
        "mAP@50–95 vs Epoch",
        "mAP@50–95",
        "map50_95.png"
    )

    # Build an auditable coverage table.
    metric_columns = [
        column for column in METRICS.values()
        if column in data.columns
    ]
    coverage_rows = []
    for column in metric_columns:
        recorded = int(data[column].notna().sum())
        coverage_rows.append({
            "metric_column": column,
            "epochs_with_recorded_values": recorded,
            "epochs_missing_values": int(len(data) - recorded),
        })
    coverage = pd.DataFrame(coverage_rows)

    # Preserve original master data and add a concise summary.
    summary = pd.DataFrame([
        {"item": "Rows in master CSV", "value": len(data)},
        {"item": "First epoch", "value": data["epoch"].min()},
        {"item": "Last epoch", "value": data["epoch"].max()},
        {
            "item": "Epochs with any metric recorded",
            "value": int(data[metric_columns].notna().any(axis=1).sum())
            if metric_columns else 0
        },
        {
            "item": "Missing epochs (no metric recorded)",
            "value": int((~data[metric_columns].notna().any(axis=1)).sum())
            if metric_columns else len(data)
        },
        {
            "item": "Data policy",
            "value": "Missing values are kept blank; no interpolation or fabrication."
        },
    ])

    # Excel output requires openpyxl (commonly installed with pandas).
    with pd.ExcelWriter(REPORT_FILE, engine="openpyxl") as writer:
        data.to_excel(writer, sheet_name="Master Metrics", index=False)
        coverage.to_excel(writer, sheet_name="Data Coverage", index=False)
        summary.to_excel(writer, sheet_name="Summary", index=False)

    print("\nTraining analysis generation completed.")
    print(f"Master CSV used: {DATA_FILE}")
    print(f"Graphs folder:   {GRAPHS_DIR}")
    print(f"Excel report:    {REPORT_FILE}")
    print("\nReminder: graph gaps represent missing source values, not zero values.")

if __name__ == "__main__":
    main()
