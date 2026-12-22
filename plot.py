import csv
from pathlib import Path

import config


def load_results(results_dir=config.OUTPUT_DIR):
    rows = []
    for path in sorted(Path(results_dir).glob("real_*.csv")):
        with path.open(newline="", encoding="utf-8") as file:
            rows.extend(csv.DictReader(file))
    if not rows:
        raise FileNotFoundError("No real result CSV files found in results/")
    return rows


def plot_results(results_dir=config.OUTPUT_DIR):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    import evaluate

    rows = load_results(results_dir)
    summary = evaluate.summarize(rows)
    labels = [f"{method} {budget}" for budget, method in summary]
    accuracies = [summary[key]["accuracy"] for key in summary]
    tokens = [summary[key]["average_tokens"] for key in summary]

    folder = Path(results_dir) / "figures"
    folder.mkdir(parents=True, exist_ok=True)

    figure, axis = plt.subplots(figsize=(8, 4))
    axis.bar(labels, accuracies, color="#4C78A8")
    axis.set(title="Final-answer accuracy from real runs", ylabel="Accuracy", ylim=(0, 1))
    axis.tick_params(axis="x", rotation=45)
    figure.tight_layout()
    figure.savefig(folder / "accuracy_comparison.png", dpi=160)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(8, 4))
    axis.bar(labels, tokens, color="#F2CF5B")
    axis.set(title="Average input and output tokens", ylabel="Tokens per question")
    axis.tick_params(axis="x", rotation=45)
    figure.tight_layout()
    figure.savefig(folder / "average_tokens.png", dpi=160)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(6, 4))
    axis.scatter(tokens, accuracies, color="#4C78A8")
    for label, x, y in zip(labels, tokens, accuracies):
        axis.annotate(label, (x, y), xytext=(4, 4), textcoords="offset points")
    axis.set(
        title="Accuracy versus token use",
        xlabel="Average input and output tokens",
        ylabel="Accuracy",
        ylim=(0, 1),
    )
    figure.tight_layout()
    figure.savefig(folder / "accuracy_vs_tokens.png", dpi=160)
    plt.close(figure)
    print("Saved empirical plots in", folder)


if __name__ == "__main__":
    plot_results()
