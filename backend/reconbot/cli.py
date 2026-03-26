"""CLI entry — data generation and one-shot pipeline (M5)."""

import sqlite3
from datetime import date
from pathlib import Path

import typer

from reconbot.config import get_settings
from reconbot.datagen import format_generation_stdout, generate_trade_files
from reconbot.services.pipeline import run_pipeline
from reconbot.services.tableau_export import export_tableau_csvs

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main() -> None:
    """ReconBot command-line tools."""


@app.command("generate-data")
def generate_data(
    rows: int = typer.Option(
        5_000,
        "--rows",
        "-n",
        min=1,
        help="Base trade count (default 5k; pass e.g. 100000 for larger stress/dev runs)",
    ),
    error_rate: float = typer.Option(
        0.03, "--error-rate", min=0.0, max=1.0, help="Approx. share of rows in error pool"
    ),
    seed: int | None = typer.Option(
        None, "--seed", help="RNG seed for reproducible files (optional)"
    ),
    internal_out: Path | None = typer.Option(
        None,
        "--internal-out",
        help="Override internal CSV path (default: settings.internal_trades_path)",
    ),
    external_out: Path | None = typer.Option(
        None,
        "--external-out",
        help="Override external CSV path (default: settings.external_trades_path)",
    ),
) -> None:
    """Write synthetic internal/external trade CSVs under ``data/`` (by default)."""

    settings = get_settings()
    internal_path = internal_out or settings.internal_trades_path
    external_path = external_out or settings.external_trades_path
    _, _, summary = generate_trade_files(
        rows,
        error_rate=error_rate,
        seed=seed,
        internal_path=internal_path,
        external_path=external_path,
    )
    typer.echo(format_generation_stdout(summary))


@app.command("run-once")
def run_once(
    as_of: str | None = typer.Option(
        None,
        "--as-of",
        help="Business date YYYY-MM-DD for loader + recon (default: today UTC)",
    ),
) -> None:
    """Load CSVs from settings paths, reconcile, write SQLite."""

    settings = get_settings()
    as_of_d = date.fromisoformat(as_of) if as_of else None
    try:
        result = run_pipeline(
            internal_path=settings.internal_trades_path,
            external_path=settings.external_trades_path,
            quarantine_dir=settings.quarantine_dir,
            database_path=settings.database_path,
            as_of=as_of_d,
        )
    except FileNotFoundError as exc:
        typer.echo(f"Input error: {exc}", err=True)
        typer.echo("Hint: run `reconbot-run generate-data` first.", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(
        f"run_id={result.run_id} duration={result.duration_seconds:.3f}s "
        f"trades={result.summary['total_trades']} matched={result.summary['matched']} "
        f"breaks={result.summary['total_breaks']} quarantine={result.quarantine_rows} "
        f"db={settings.database_path}"
    )


@app.command("export-tableau")
def export_tableau(
    out_dir: Path | None = typer.Option(
        None,
        "--out-dir",
        "-o",
        help="CSV output directory (default: tableau_export next to recon_history.db)",
    ),
) -> None:
    """Write run_log.csv and breaks.csv for Tableau Text file connector (see docs/TABLEAU.md)."""

    settings = get_settings()
    dest = out_dir or (settings.database_path.parent / "tableau_export")
    try:
        run_log, breaks = export_tableau_csvs(settings.database_path, dest)
    except FileNotFoundError as exc:
        typer.echo(f"Export failed: {exc}", err=True)
        typer.echo("Hint: run `reconbot-run run-once` (or POST /runs/) first.", err=True)
        raise typer.Exit(code=1) from exc
    except sqlite3.Error as exc:
        typer.echo(f"Export failed (SQLite): {exc}", err=True)
        raise typer.Exit(code=1) from exc
    except OSError as exc:
        typer.echo(f"Export failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"wrote {run_log}\n{breaks}")


def cli_entry() -> None:
    app()


if __name__ == "__main__":
    cli_entry()
