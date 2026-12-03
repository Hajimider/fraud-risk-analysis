import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader


def render(
    summary_path: Path,
    template_dir: Path,
    output: Path,
    template_name: str = "\u4e1a\u52a1\u5206\u6790\u62a5\u544a.md.j2",
):
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    template = Environment(loader=FileSystemLoader(template_dir), autoescape=False).get_template(
        template_name
    )
    output.write_text(template.render(s=summary), encoding="utf-8")
