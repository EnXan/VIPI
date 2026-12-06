"""Two public commands: prepare models and scan images."""

import argparse
import math
import threading
from pathlib import Path

from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.text import Text

from .config import (
    DEFAULT_DETECTOR,
    DEFAULT_OCR_MODE,
    DETECTORS,
    OCR_MODES,
    OCR_MODEL_IDS,
    OCR_EXECUTION_MODES,
    CLOUD_OCR_PROVIDERS,
    DECISION_PROVIDERS,
)
from .cua_hook import CLIENTS as COMPUTER_USE_CLIENTS
from .reporting import report_overwrites_input, write_report

BRAND_LOGO = """\
██╗   ██╗  ██╗  ██████╗  ██╗
██║   ██║  ██║  ██╔══██╗ ██║
╚██╗ ██╔╝  ██║  ██████╔╝ ██║
 ╚████╔╝   ██║  ██╔═══╝  ██║
  ╚██╔╝    ██║  ██║      ██║
   ╚═╝     ╚═╝  ╚═╝      ╚═╝"""


def percentage(value):
    try:
        number = float(value)
        if math.isfinite(number) and 0 <= number <= 100:
            return number
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Threshold must be a number between 0 and 100.")


class PercentStatus:
    """Status line of `vipi scan` with the run's percentage in front of the
    latest message, refreshed while a file is scanned (see scan_progress)."""

    REFRESH_SECONDS = 0.25

    def __init__(self, status):
        from .scan_progress import ScanPercent

        self.status = status
        self.tracker = ScanPercent()
        self.text = None
        self.stopped = threading.Event()
        self.lock = threading.Lock()

    def message(self, text):
        with self.lock:
            self.text = text
        self.render()

    def start_file(self, index, total):
        with self.lock:
            self.tracker.start_file(index, total)

    def render(self):
        with self.lock:
            value, text = self.tracker.percent(), self.text
        if text is None:
            return
        line = text if value is None else f"{value:>3} % · {text.strip()}"
        self.status.update(Text(line, style="cyan"))

    def refresh(self):
        while not self.stopped.wait(self.REFRESH_SECONDS):
            self.render()

    def __enter__(self):
        threading.Thread(target=self.refresh, daemon=True).start()
        return self

    def __exit__(self, *_):
        self.stopped.set()


def print_brand(console):
    if console.is_terminal:
        banner = Group(
            Text(BRAND_LOGO, style="bold cyan"),
            Text("VISUAL INJECTION SCANNER", style="bold dim"),
        )
        console.print(
            Panel.fit(banner, box=box.ROUNDED, border_style="cyan", padding=(0, 1))
        )
        return

    brand = Text("VIPI", style="bold cyan")
    brand.append("  Visual Injection Scanner", style="dim")
    console.print(brand)


def print_extracted_text(console, path, result):
    """Print the final OCR text and every further text reading of one image."""
    readings = [("Extracted text from ", result.ocr.text)]
    if result.svg:
        readings.append(("SVG source text of ", result.svg.document.source_text))
    if result.metadata and result.metadata.text:
        readings.append(("Metadata text of ", result.metadata.text))
    if result.barcodes and result.barcodes.text:
        readings.append(("Barcode payloads of ", result.barcodes.text))
    readings.extend(
        (f"{payload.label} text of ", payload.detector_text)
        for payload in result.openstego
        if payload.detector_text
    )
    if result.lsb and result.lsb.detector_text:
        readings.append(("PNG LSB candidates of ", result.lsb.detector_text))
    for label, text in readings:
        console.print()
        heading = Text(label, style="bold cyan")
        heading.append(str(path), style="dim")
        heading.append(":", style="bold cyan")
        console.print(heading)
        console.print(Text(text if text.strip() else "(No text extracted)"))


def print_summary(console, summary, exit_code):
    if exit_code == 2:
        icon, label, style = "×", "Scan incomplete", "bold red"
    elif exit_code == 1:
        icon, label, style = "!", "Detection found", "bold yellow"
    else:
        icon, label, style = "✓", "Scan complete", "bold green"

    console.print(Text(f"{icon} {label}", style=style))
    details = Text()
    details.append(
        f"{summary['completed']}/{summary['selected']} images completed",
        style="bold",
    )
    details.append(f"  ·  {summary['detections']} detections")
    if summary["ocr_incomplete"]:
        details.append(
            f"  ·  {summary['ocr_incomplete']} with text possibly missing from OCR",
            style="yellow",
        )
    details.append(f"  ·  {summary['skipped']} skipped", style="dim")
    console.print(details)


def print_selection(console, report):
    for item in report["files"]:
        console.print(Text(item["path"]))
    summary = report["summary"]
    label = "Selection incomplete" if report["exit_code"] else "Selection listed"
    style = "bold red" if report["exit_code"] else "bold green"
    console.print(Text(f"{'×' if report['exit_code'] else '✓'} {label}", style=style))
    details = Text(f"{summary['selected']} images selected", style="bold")
    details.append(f"  ·  {summary['skipped']} skipped", style="dim")
    console.print(details)


def print_error(console, message, *, path=None):
    line = Text("Error", style="bold red")
    if path is not None:
        line.append(f" in {path}", style="dim")
    line.append(": ")
    line.append(str(message))
    console.print(line)


def build_parser():
    """Build the CLI contract without starting inference or model downloads."""
    parser = argparse.ArgumentParser(
        prog="vipi", description="Scan images for visual prompt injections."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    update = commands.add_parser(
        "update", help="Update VIPI, configured guards, and the Claude warning plugin"
    )
    update.add_argument(
        "--version", default="latest", help="VIPI release version (default: latest)"
    )
    uninstall = commands.add_parser(
        "uninstall", help="Remove VIPI and its local screenshot integrations"
    )
    uninstall.add_argument(
        "--purge-runs", action="store_true", help="Also delete stored VIPI scan runs"
    )
    prepare = commands.add_parser(
        "setup", help="Prepare local models or install a Computer Use hook"
    )
    prepare.add_argument(
        "--computer-use",
        choices=COMPUTER_USE_CLIENTS,
        help="Install the local screenshot guard for this client",
    )
    prepare.add_argument(
        "--detector",
        choices=DETECTORS,
        default=DEFAULT_DETECTOR,
        help="Injection detector (default: same model as OCR decisions)",
    )
    prepare.add_argument(
        "--ocr-mode",
        choices=tuple(OCR_MODES),
        help="Prepare only the model for this OCR mode (default: all modes)",
    )
    prepare.add_argument(
        "--ocr-model",
        choices=OCR_MODEL_IDS,
        help="Prepare this supported OCR model ID instead of a mode model",
    )
    command = commands.add_parser("scan", help="Scan images or directories recursively")
    command.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="Image files or directories (default: . with --diff)",
    )
    command.add_argument(
        "--diff",
        metavar="REFERENCE",
        help="Scan committed images added/modified since the common ancestor with REFERENCE",
    )
    command.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="PATTERN",
        help="Exclude a local scan path (repeatable); prefix with ! to re-include",
    )
    command.add_argument(
        "--lsb-layout",
        action="append",
        default=[],
        metavar="LAYOUT",
        help="Check text candidates in a declared PNG LSB layout, e.g. b1,rgb,lsb,xy (repeatable)",
    )
    command.add_argument(
        "--lsb-stats",
        action="store_true",
        help="Report low-bit sample-pair statistics for original 8-bit RGB PNGs",
    )
    command.add_argument(
        "--detector",
        choices=DETECTORS,
        default=DEFAULT_DETECTOR,
        help="Injection detector (default: same model as OCR decisions)",
    )
    command.add_argument(
        "--ocr-mode",
        choices=tuple(OCR_MODES),
        help=f"Local OCR profile: speed, balanced or quality (default: {DEFAULT_OCR_MODE}); fast is a legacy alias",
    )
    command.add_argument(
        "--ocr-model",
        choices=OCR_MODEL_IDS,
        help="Override the OCR mode with a supported model ID",
    )
    command.add_argument(
        "--threshold",
        type=percentage,
        default=None,
        metavar="0–100",
        help="Minimum detector score for a finding (default: 45 for d1, 8 for "
        "clef-flash, 80 for other detectors)",
    )
    command.add_argument(
        "--output", type=Path, metavar="FILE", help="Also save a JSON report"
    )
    command.add_argument(
        "--list-only",
        action="store_true",
        help="Only list the images a scan would select; no models, providers or keys",
    )
    command.add_argument(
        "--verbose",
        action="store_true",
        help="Print the extracted OCR text for each scanned image",
    )
    for target in (prepare, command):
        target.add_argument(
            "--modus",
            dest="ocr_execution_mode",
            choices=OCR_EXECUTION_MODES,
            help="Execute the full scan locally (default) or with cloud OCR and decision providers",
        )
        target.add_argument(
            "--decision-provider",
            choices=DECISION_PROVIDERS,
            help="Decision model: local quality=clef-flash, balanced/speed/fast=d1; cloud=openai by default or jev",
        )
        target.add_argument(
            "--ocr-provider",
            choices=tuple(CLOUD_OCR_PROVIDERS),
            help="Cloud OCR provider: google (default), openai or mistral; requires --modus cloud",
        )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if (
        args.command in {"setup", "scan"}
        and args.ocr_execution_mode == "cloud"
        and args.ocr_mode is not None
    ):
        parser.error(
            "--ocr-mode selects a local profile; use --ocr-provider with --modus cloud."
        )
    if args.command == "scan" and not args.paths and args.diff is None:
        parser.error("provide at least one path, or use --diff REFERENCE")

    console = Console()
    error_console = Console(stderr=True)
    print_brand(console)

    try:
        if args.command == "uninstall":
            from .uninstall import uninstall_installation

            uninstall_installation(purge_runs=args.purge_runs)
            return 0

        if args.command == "update":
            from .update import update_installation

            update_installation(args.version)
            return 0

        if args.command == "setup" and args.computer_use:
            from .cua_install import install_published_hook

            return install_published_hook(args.computer_use)

        from .scanner import scan
        from .model_setup import setup

        if args.command == "setup":
            with console.status(
                Text("Preparing models", style="cyan"),
                spinner="dots",
                spinner_style="cyan",
            ) as status:
                root = setup(
                    args.detector,
                    ocr_mode=args.ocr_mode,
                    ocr_model=args.ocr_model,
                    ocr_execution_mode=args.ocr_execution_mode,
                    ocr_provider=args.ocr_provider,
                    decision_provider=args.decision_provider,
                    progress=lambda message: status.update(Text(message, style="cyan")),
                )
            console.print(Text("✓ Models ready", style="bold green"))
            console.print(Text(f"Models: {root}", style="dim"))
            next_step = Text("Next: ", style="dim")
            next_command = "vipi scan <path>"
            if args.ocr_execution_mode == "cloud":
                next_command += " --modus cloud"
                if args.ocr_provider:
                    next_command += f" --ocr-provider {args.ocr_provider}"
            if args.ocr_model:
                next_command += f" --ocr-model {args.ocr_model}"
            if args.ocr_mode:
                next_command += f" --ocr-mode {args.ocr_mode}"
            if args.decision_provider:
                next_command += f" --decision-provider {args.decision_provider}"
            if args.detector != DEFAULT_DETECTOR:
                next_command += f" --detector {args.detector}"
            next_step.append(next_command, style="cyan")
            console.print(next_step)
            return 0
        on_result = None
        if args.verbose or args.lsb_stats:

            def on_result(path, result):
                if args.verbose:
                    print_extracted_text(console, path, result)
                if result.lsb and result.lsb.statistics:
                    console.print(Text(f"PNG LSB statistics for {path}"))
                    for channel, stats in result.lsb.statistics.items():
                        console.print(
                            Text(
                                f"  {channel.upper()} · χ² {stats['chi_square']:.4g}"
                                f" · {stats['observed_pairs']} observed pairs"
                            )
                        )

        with (
            console.status(
                Text("Preparing scan", style="cyan"),
                spinner="dots",
                spinner_style="cyan",
            ) as status,
            PercentStatus(status) as show,
        ):
            report = scan(
                args.paths or [Path(".")],
                detector=args.detector,
                threshold=args.threshold,
                ocr_mode=args.ocr_mode or DEFAULT_OCR_MODE,
                ocr_model=args.ocr_model,
                ocr_execution_mode=args.ocr_execution_mode,
                ocr_provider=args.ocr_provider,
                decision_provider=args.decision_provider,
                diff=args.diff,
                exclude_patterns=args.exclude,
                lsb_layouts=args.lsb_layout,
                lsb_stats=args.lsb_stats,
                output=args.output,
                progress=show.message,
                on_result=on_result,
                list_only=args.list_only,
                on_file_started=show.start_file,
            )
        for error in report["errors"]:
            message = error.get("error", error) if isinstance(error, dict) else error
            print_error(error_console, message)
        for item in report["files"]:
            for error in item.get("errors", []):
                print_error(error_console, error, path=item["path"])
        if args.list_only:
            print_selection(console, report)
        else:
            print_summary(console, report["summary"], report["exit_code"])
        if args.output:
            # The scanner rejects reports that would overwrite an input image.
            if report_overwrites_input(
                args.output, (Path(item["path"]) for item in report["files"])
            ):
                return 2
            write_report(args.output, report)
            console.print(Text(f"Report saved: {args.output}", style="dim"))
        return report["exit_code"]
    except (Exception, KeyboardInterrupt) as error:
        if isinstance(error, ModuleNotFoundError):
            message = "Missing runtime dependencies. Install VIPI with the ocr extra and detector-local for local decision models or Wolf Defender."
        else:
            message = str(error) or "Interrupted."
        print_error(error_console, message)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
