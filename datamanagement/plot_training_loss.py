#!/usr/bin/env python3
"""Plot training and optional validation loss from a LeRobot metrics CSV."""

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


TRAIN_LOSS_COLUMNS = ("loss", "train_loss", "training_loss")
VALIDATION_LOSS_COLUMNS = (
    "validation_loss",
    "val_loss",
    "eval_loss",
    "validation/loss",
    "val/loss",
)


def _find_column(fieldnames, candidates):
    normalized = {name.strip().lower(): name for name in fieldnames if name}
    for candidate in candidates:
        if candidate in normalized:
            return normalized[candidate]
    return None


def _read_metrics(csv_path):
    with csv_path.open(newline="", encoding="utf-8-sig") as csv_file:
        reader = csv.DictReader(csv_file)
        if not reader.fieldnames:
            raise ValueError(f"{csv_path} does not contain a CSV header.")

        step_column = _find_column(reader.fieldnames, ("steps", "step"))
        loss_column = _find_column(reader.fieldnames, TRAIN_LOSS_COLUMNS)
        validation_column = _find_column(reader.fieldnames, VALIDATION_LOSS_COLUMNS)
        if step_column is None:
            raise ValueError("CSV must contain a 'steps' or 'step' column.")
        if loss_column is None:
            raise ValueError("CSV must contain a 'loss', 'train_loss', or 'training_loss' column.")

        steps = []
        training_losses = []
        validation_losses = []
        for line_number, row in enumerate(reader, start=2):
            try:
                steps.append(float(row[step_column]))
                training_losses.append(float(row[loss_column]))
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Invalid step or training loss on CSV line {line_number}."
                ) from error

            if validation_column is not None:
                value = row.get(validation_column, "")
                try:
                    validation_losses.append(float(value) if value else float("nan"))
                except ValueError as error:
                    raise ValueError(
                        f"Invalid validation loss on CSV line {line_number}."
                    ) from error

    if not steps:
        raise ValueError(f"{csv_path} does not contain any training metrics.")

    return steps, training_losses, validation_losses


def create_loss_plot(csv_path, output_path=None):
    csv_path = Path(csv_path)
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    steps, training_losses, validation_losses = _read_metrics(csv_path)
    validation_steps = steps
    # dataset_train.py writes the validation loss to a separate eval_metrics.csv.
    eval_csv_path = csv_path.with_name("eval_metrics.csv")
    if not any(value == value for value in validation_losses) and eval_csv_path.is_file():
        with eval_csv_path.open(newline="", encoding="utf-8-sig") as eval_file:
            rows = [row for row in csv.DictReader(eval_file) if row.get("eval_loss")]
        validation_steps = [float(row["steps"]) for row in rows]
        validation_losses = [float(row["eval_loss"]) for row in rows]
    output_path = Path(output_path) if output_path else csv_path.with_name(f"{csv_path.stem}_loss.png")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    figure, axis = plt.subplots(figsize=(11, 6))
    axis.plot(steps, training_losses, label="Training loss", linewidth=2)

    has_validation_loss = any(
        value == value for value in validation_losses
    )  # NaN values are not equal to themselves.
    if has_validation_loss:
        axis.plot(validation_steps, validation_losses, label="Validation loss", linewidth=2, marker="o")
    else:
        axis.text(
            0.02,
            0.03,
            "No validation loss in CSV; training loss alone cannot show overfitting.",
            transform=axis.transAxes,
            fontsize=9,
            color="dimgray",
        )

    axis.set(title="Training loss", xlabel="Training step", ylabel="Loss")
    axis.grid(True, alpha=0.3)
    axis.legend()
    figure.tight_layout()
    figure.savefig(output_path, dpi=160)
    plt.close(figure)
    return output_path, steps, training_losses, validation_losses


def main():
    parser = argparse.ArgumentParser(
        description="Plot training loss and validation loss, if the CSV contains it."
    )
    parser.add_argument("csv_path", type=Path, help="Training metrics CSV file.")
    parser.add_argument(
        "--output",
        type=Path,
        help="Output image path (default: <CSV name>_loss.png).",
    )
    args = parser.parse_args()

    try:
        output_path, steps, training_losses, validation_losses = create_loss_plot(
            args.csv_path, args.output
        )
    except (FileNotFoundError, ValueError) as error:
        parser.error(str(error))

    has_validation_loss = any(value == value for value in validation_losses)
    best_index = min(range(len(training_losses)), key=training_losses.__getitem__)
    print(f"Saved loss plot to {output_path}")
    print(
        f"Training loss: {training_losses[0]:.6g} at step {steps[0]:g} -> "
        f"{training_losses[-1]:.6g} at step {steps[-1]:g}; "
        f"best {training_losses[best_index]:.6g} at step {steps[best_index]:g}."
    )
    if not has_validation_loss:
        print("No validation loss column found; overfitting cannot be determined from this CSV.")


if __name__ == "__main__":
    main()
