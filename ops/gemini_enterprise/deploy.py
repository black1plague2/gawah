"""Deploy the Owner Analyst to Vertex AI Agent Engine (Agent Runtime). GARV RUNS THIS, NOT CLAUDE.

Nothing happens unless you pass --yes-deploy. Without it the script only prints the command.
It wraps the ADK CLI (`adk deploy agent_engine`), which in ADK 2.x builds a container with
Cloud Build and needs no staging bucket. It records the reasoningEngines resource name in
deployed.json next to this file, which register.md then uses.

Prerequisites: see README.md (APIs, ADC login, google-cloud-agentplatform>=2.2 in this Python).
Usage:
    python ops/gemini_enterprise/deploy.py                  # dry run, prints the command
    python ops/gemini_enterprise/deploy.py --yes-deploy     # really deploys
"""
import argparse
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
AGENT_DIR = HERE / "gawah_analyst"
OUT = HERE / "deployed.json"
DEFAULT_PROJECT = "project-87422f42-5bfb-4827-875"
DEFAULT_REGION = "asia-south1"  # Mumbai; must match the Gemini Enterprise app (global apps accept any region)
RESOURCE = re.compile(r"projects/[\w-]+/locations/[\w-]+/reasoningEngines/\d+")


def command(args) -> list[str]:
    return [sys.executable, "-m", "google.adk.cli", "deploy", "agent_engine",
            "--project", args.project, "--region", args.region,
            "--display_name", args.display_name,
            "--description", "Read-only Owner Analyst for Gawah (calls the public Gawah HTTP API).",
            str(AGENT_DIR)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", default=DEFAULT_PROJECT)
    parser.add_argument("--region", default=DEFAULT_REGION)
    parser.add_argument("--display-name", default="Gawah Owner Analyst")
    parser.add_argument("--yes-deploy", action="store_true", help="actually create the Agent Runtime (billable)")
    args = parser.parse_args()
    cmd = command(args)
    print("Command:", " ".join(cmd))
    if not args.yes_deploy:
        print("Dry run only. Re-run with --yes-deploy to deploy.")
        return 0
    try:
        import agentplatform  # noqa: F401  (ships in google-cloud-agentplatform / google-cloud-aiplatform 2.x)
    except ImportError:
        print('Missing SDK. Run: pip install "google-cloud-agentplatform>=2.2"', file=sys.stderr)
        return 2
    found = None
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace")
    for line in proc.stdout:
        print(line, end="")
        if "Deployed to Agent Platform" in line and (match := RESOURCE.search(line)):
            found = match.group(0)
    if proc.wait() != 0 or not found:
        print("Deploy did not report a resource name. Check the output above; list instances with the REST call in register.md.",
              file=sys.stderr)
        return 1
    OUT.write_text(json.dumps({"reasoning_engine": found, "project": args.project, "region": args.region,
                               "deployed_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}, indent=2) + "\n")
    print(f"\nSaved {OUT}\nReasoning engine: {found}\nNext: follow ops/gemini_enterprise/register.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
