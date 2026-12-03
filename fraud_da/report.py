import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader


def render(summary_path: Path, template_dir: Path, output: Path):
    s = json.loads(summary_path.read_text(encoding="utf-8"))
    output.write_text(
        Environment(loader=FileSystemLoader(template_dir), autoescape=False)
        .get_template("业务分析报告.md.j2")
        .render(s=s),
        encoding="utf-8",
    )
