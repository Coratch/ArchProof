#!/usr/bin/env python3
from __future__ import annotations

import argparse
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from archproof.demo import run_demo

WIDTH = 1080
HEIGHT = 620
BACKGROUND = "#0d1117"
PANEL = "#161b22"
FOREGROUND = "#e6edf3"
MUTED = "#8b949e"
GREEN = "#3fb950"
YELLOW = "#d29922"
BLUE = "#58a6ff"


def _font(size: int):
    candidates = (
        "/System/Library/Fonts/Menlo.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationMono-Regular.ttf",
    )
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default(size=size)


def _frame(title: str, lines: list[tuple[str, str]]) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(image)
    title_font = _font(28)
    body_font = _font(21)
    small_font = _font(17)
    draw.rounded_rectangle((28, 28, WIDTH - 28, HEIGHT - 28), radius=14, fill=PANEL)
    draw.ellipse((54, 53, 68, 67), fill="#ff5f56")
    draw.ellipse((78, 53, 92, 67), fill="#ffbd2e")
    draw.ellipse((102, 53, 116, 67), fill="#27c93f")
    draw.text((140, 47), "ArchProof local demo", font=small_font, fill=MUTED)
    draw.text((58, 100), title, font=title_font, fill=FOREGROUND)

    y = 158
    for text, color in lines:
        wrapped = textwrap.wrap(text, width=86, replace_whitespace=False) or [""]
        for part in wrapped:
            draw.text((58, y), part, font=body_font, fill=color)
            y += 31
        y += 8
    draw.text(
        (58, HEIGHT - 64),
        "Evidence-backed. Human-approved. Bounded. Abstain when evidence is insufficient.",
        font=small_font,
        fill=MUTED,
    )
    return image


def render(output: Path, project_root: Path) -> None:
    finding_report, abstain_report = run_demo(project_root)
    finding = finding_report.findings[0]
    location = finding.code_locations[0]
    frames = [
        _frame(
            "$ make demo",
            [
                ("[1/4] Import ADR and historical PR evidence", BLUE),
                ("[2/4] Extract one candidate engineering decision", BLUE),
                ("[3/4] Simulate human approval -> active decision v2", GREEN),
                ("[4/4] Review violation and insufficient-evidence diffs", BLUE),
            ],
        ),
        _frame(
            "Violation: evidence-backed finding",
            [
                (f"outcome: {finding_report.outcome.value}", GREEN),
                (
                    f"{finding.severity.value.upper()}  confidence={finding.confidence:.2f}  "
                    f"{location.path}:{location.line_start}",
                    YELLOW,
                ),
                (finding.summary, FOREGROUND),
                (
                    f"decision={finding.decision_id} v{finding.decision_version}; "
                    f"evidence_refs={len(finding.evidence_refs)}",
                    BLUE,
                ),
                ("output: JSON + Markdown with source links", MUTED),
            ],
        ),
        _frame(
            "Insufficient evidence: no alert",
            [
                (f"outcome: {abstain_report.outcome.value}", YELLOW),
                (f"reason: {abstain_report.abstain_reason}", FOREGROUND),
                ("findings: 0", GREEN),
                (
                    f"state_transitions={abstain_report.usage.state_transitions}; "
                    f"model_calls={abstain_report.usage.model_calls}",
                    BLUE,
                ),
                ("ArchProof stops before semantic assessment when no decision applies.", MUTED),
            ],
        ),
    ]
    output.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        output,
        save_all=True,
        append_images=frames[1:],
        duration=(1900, 2400, 2400),
        loop=0,
        optimize=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="docs/assets/demo.gif")
    parser.add_argument("--project-root", default=".")
    args = parser.parse_args()
    render(Path(args.output), Path(args.project_root).resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
