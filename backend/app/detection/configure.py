"""Apply a validated rule configuration from stdin in the running backend."""
import argparse
import json
import sys

from sqlalchemy import select

from app.database import SessionLocal
from app.detection.registry import RULES, DetectionUnavailable, validated
from app.models import DetectionRule


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("code", choices=RULES)
    parser.add_argument("--enabled", choices=("true", "false"))
    parser.add_argument("--config", action="store_true", help="Read complete rule settings as JSON on stdin")
    args = parser.parse_args()
    if args.enabled is None and not args.config:
        parser.error("Choose --enabled or --config.")
    try:
        with SessionLocal.begin() as session:
            rule = session.scalars(select(DetectionRule).where(DetectionRule.code == args.code).with_for_update()).one()
            if args.config:
                rule.config = json.load(sys.stdin)
            if args.enabled is not None:
                rule.enabled = args.enabled == "true"
            validated(rule)
    except (ValueError, DetectionUnavailable):
        parser.exit(2, "Invalid rule settings. No changes applied.\n")
    print("Rule settings saved.")


if __name__ == "__main__":
    main()
