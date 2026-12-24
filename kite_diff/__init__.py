"""Local review of two Kite x402 manifests."""
import argparse
import json
import re
import sys
from decimal import Decimal, localcontext
from html import escape
from importlib.resources import files
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from ruamel.yaml import YAML, YAMLError

SCHEMA = json.loads(files(__package__).joinpath("service.schema.json").read_text("utf8"))
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
ZERO = "0x" + "0" * 40


def read(path):
    try:
        source = path.read_text(encoding="utf8")
        try:
            doc = YAML(typ="safe", pure=True).load(source)
        except OverflowError as err:
            raise ValueError(f"YAML value out of range: {err}") from err
        issue = next(VALIDATOR.iter_errors(doc), None)
        if issue:
            hint = " (quote this value)" if issue.validator == "type" and issue.validator_value == "string" else ""
            raise ValueError(f"{issue.json_path}: {issue.message}{hint}")
        prices = {}
        for ep in doc["endpoints"]:
            key = (ep["method"], ep["path"])
            if key in prices:
                raise ValueError(f"duplicate endpoint {key}")
            if doc["status"] != "draft" and "example_request" not in ep:
                raise ValueError(f"missing example_request for {key}")
            if not re.fullmatch(r"(0|[1-9][0-9]*)(\.[0-9]{1,6})?", ep["price_usd"]):
                raise ValueError(f"invalid price for {key}")
            prices[key] = Decimal(ep["price_usd"])
        return doc, prices
    except (OSError, YAMLError, ValueError, TypeError, RecursionError) as err:
        raise ValueError(f"{path}: {err}") from err


def money(value):
    whole, _, frac = format(value, "f").partition(".")
    return "$" + whole + ("." + frac.rstrip("0") if frac.rstrip("0") else "")


def compare(old, new, calls):
    before, a = read(old)
    after, b = read(new)
    if before["name"] != after["name"]:
        raise ValueError("service names differ")
    lines = [f'# {after["name"]} · Kite x402', "",
             f"{calls:,} calls per endpoint · USD list prices only, excluding fees.", ""]
    review = False
    changes = []
    for field in ("status", "network", "pay_to"):
        left, right = before[field], after[field]
        if left.lower() != right.lower():
            review |= field != "status"
            changes.append(f"- {field}: {left} → {right}")
    if before.get("base_url") != after.get("base_url"):
        review = True
        if "base_url" not in before:
            changes.append("- base_url added")
        elif "base_url" not in after:
            changes.append("- base_url removed")
        else:
            changes.append("- base_url changed")
    for label, doc in (("Before", before), ("After", after)):
        notes = []
        if doc["status"] == "draft":
            notes.append("draft")
        if doc["pay_to"] == ZERO:
            notes.append("zero payout address")
        if notes:
            lines.append(f"> {label}: {', '.join(notes)}. Do not assume this service is live.")
    for key in sorted(a.keys() | b.keys()):
        x, y = a.get(key), b.get(key)
        if x == y:
            continue
        endpoint = "<code>" + escape(" ".join(key)) + "</code>"
        if x is None:
            changes.append(f"- Added {endpoint} at {money(y)}/call")
        elif y is None:
            review = True
            changes.append(f"- Removed {endpoint} (was {money(x)}/call)")
        else:
            review |= y > x
            with localcontext() as ctx:
                ctx.prec = max(len(str(x)), len(str(y))) + len(str(calls)) + 10
                changes.append(f"- {endpoint}: {money(x)} → {money(y)}/call · "
                               f"{money(x*calls)} → {money(y*calls)} "
                               f"({'+' if y > x else '-'}{money(abs(y-x)*calls)})")
    lines.extend(["", "## Review required" if review else "## No blocking changes", ""])
    lines.extend(changes or ["No changes in the compared fields."])
    return "\n".join(lines), int(review)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("--calls", type=int, default=1000, help="calls per endpoint (default 1000)")
    args = parser.parse_args(argv)
    if not 1 <= args.calls <= 100_000_000:
        parser.error("--calls must be between 1 and 100000000")
    try:
        report, code = compare(args.old, args.new, args.calls)
    except ValueError as err:
        print(f"Invalid input: {err}", file=sys.stderr)
        return 2
    print(report)
    return code
