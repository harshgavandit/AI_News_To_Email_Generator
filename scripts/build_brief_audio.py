"""Voice the brief on GitHub and write the GitHub Pages site the Brief page plays from.

    python -m scripts.build_brief_audio --site _site

Writes ``changed=true|false`` to ``$GITHUB_OUTPUT`` so the workflow deploys only when listeners would
hear something new. Never fails the workflow: without a database, an API key or the previous site,
it reports why and leaves the published narration as it is.
"""

import argparse
import logging
import os
import sys

from app import brief_audio
from app.launch_store import get_store

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")


def output(name, value):
    path = os.getenv("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"{name}={value}\n")


def report(lines):
    print("\n".join(lines))
    path = os.getenv("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", default="_site")
    parser.add_argument("--base-url", default=os.getenv("NEWS_AUDIO_BASE_URL", ""))
    args = parser.parse_args(argv)
    output("changed", "false")
    if not args.base_url:
        report(["### Narrated brief", "Skipped: NEWS_AUDIO_BASE_URL is not set."])
        return 0
    if not os.getenv("OPENAI_API_KEY"):
        report(["### Narrated brief", "Skipped: OPENAI_API_KEY is not set."])
        return 0
    store = get_store()
    if store is None:
        report(["### Narrated brief", "Skipped: the archive is not configured."])
        return 0
    try:
        summary = brief_audio.build(store, args.site, args.base_url)
    except Exception as error:  # noqa: BLE001 - the published narration stays as it is
        report(["### Narrated brief", f"Not updated: {type(error).__name__}."])
        return 0
    output("changed", "true" if summary["changed"] else "false")
    lines = ["### Narrated brief", "| Item | Value |", "| --- | --- |"]
    for edition, result in summary["editions"].items():
        lines.append(
            f"| {edition} | {result['status']} · {result['stories']} stories |"
        )
    lines += [
        f"| newly voiced clips | {summary['voiced']} |",
        f"| reused clips | {summary['reused']} |",
        f"| voice | {summary['voice']} ({summary['model']}) |",
        f"| publish | {'yes' if summary['changed'] else 'no change'} |",
    ]
    report(lines)
    return 0


if __name__ == "__main__":
    sys.exit(main())
