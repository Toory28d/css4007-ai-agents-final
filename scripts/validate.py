"""Port of the course section and due-date checks. No network access."""
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "project.config.json").read_text())
PROPOSAL = ("Project Title|Problem Description|Target Users|Selected Difficulty|Expected Functionality|"
            "Proposed Functions|Proposed Agent Tools|Model Selection|Architecture|Example Requests|"
            "Evaluation Plan|Weekly Milestones").split("|")
WEEKLY = ("Completed Work|Important Commits|Current Functionality|Problems Encountered|Solutions|"
          "What I Learned|Next Week").split("|")


def validate(filename, headings, required):
    path = ROOT / "reports" / filename
    text = path.read_text(encoding="utf8") if path.exists() else ""
    if not required and (not text or re.search(r"\bTODO\b", text)):
        return []
    errors = []
    for heading in headings:
        match = re.search(r"^## " + re.escape(heading) + r"[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
        body = match[1].strip() if match else ""
        if not body or re.search(r"\b(TODO|TBD|PLACEHOLDER)\b", body, re.I):
            errors.append(f"{filename} incomplete section {heading}")
        if heading == "Selected Difficulty" and not re.match(r"^[DCA](\s|$)", body):
            errors.append("Expected D, C or A level")
    return errors


if __name__ == "__main__":
    today = datetime.now(timezone(timedelta(hours=5))).date().isoformat()
    required = os.getenv("REQUIRED_WEEK")
    if required and not re.fullmatch("1[0-7]", required):
        raise SystemExit("REQUIRED_WEEK must be 10 through 17")
    errors = validate("proposal.md", PROPOSAL, bool(required) or today > CONFIG["schedule"][0]["end"])
    for entry in CONFIG["schedule"]:
        week = entry["week"]
        due = week <= int(required or 0) or today > entry["end"]
        errors.extend(validate(f"week-{week}.md", WEEKLY, due))
    if errors:
        raise SystemExit("\n".join(errors))
    print("Report structure complete. Instructor review required.")
