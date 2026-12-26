#!/usr/bin/env python3
"""rate - turn usage into an invoice, the way usage-based billing actually works.

Usage billing goes wrong in four places: graduated tiers, a plan that starts
mid-month, a minimum commit, and rounding. Each of them is arithmetic that
someone has to be able to check by hand, so this does it in whole paise and
prints the working.

    python3 rate.py pricing.json usage.csv
    python3 rate.py --selftest

Standard library only. Money is integer paise everywhere; nothing is a float
until it is printed.
"""

import argparse
import csv
import json
import sys
from datetime import date

PAISE = 100


def rupees(paise):
    return "%.2f" % (paise / PAISE)


def tiered(total_units, tiers):
    """Graduated pricing: each band is charged at its own rate."""
    remaining = total_units
    lower = 0
    paise = 0
    lines = []
    for tier in tiers:
        upper = tier["up_to"]
        band = remaining if upper is None else min(remaining, upper - lower)
        if band <= 0:
            break
        amount = round(band * tier["unit_price"] * PAISE)
        paise += amount
        lines.append({"band": "%s-%s" % (lower, upper if upper is not None else "inf"),
                      "units": band, "unit_price": tier["unit_price"], "paise": amount})
        remaining -= band
        lower = upper if upper is not None else lower
        if remaining <= 0:
            break
    return paise, lines


def prorate(paise, start, period_start, period_end):
    """A plan that starts mid-period pays for the days it was live."""
    if start <= period_start:
        return paise, 1.0
    total_days = (period_end - period_start).days + 1
    live_days = (period_end - start).days + 1
    if live_days <= 0:
        return 0, 0.0
    share = live_days / total_days
    return round(paise * share), share


def invoice(customer, units, pricing, period_start, period_end, start=None):
    start = start or period_start
    flat, share = prorate(pricing.get("flat_fee_paise", 0), start, period_start, period_end)
    usage_paise, bands = tiered(units, pricing["tiers"])
    subtotal = flat + usage_paise
    floor = pricing.get("minimum_commit_paise", 0)
    top_up = max(0, floor - subtotal)
    total = subtotal + top_up
    return {
        "customer": customer,
        "units": units,
        "flat_fee": flat,
        "prorated_share": round(share, 4),
        "usage": usage_paise,
        "bands": bands,
        "minimum_top_up": top_up,
        "total_paise": total,
        "total": rupees(total),
    }


def run(pricing, usage_rows, period_start, period_end):
    invoices = []
    for row in usage_rows:
        start = date.fromisoformat(row["start"]) if row.get("start") else None
        invoices.append(invoice(row["customer"], int(row["units"]), pricing,
                                period_start, period_end, start))
    check = sum(i["total_paise"] for i in invoices)
    parts = sum(i["flat_fee"] + i["usage"] + i["minimum_top_up"] for i in invoices)
    if check != parts:
        raise SystemExit("invoice totals do not add up: %d vs %d" % (check, parts))
    return invoices


SAMPLE_PRICING = {
    "flat_fee_paise": 500000,
    "minimum_commit_paise": 900000,
    "tiers": [
        {"up_to": 1000, "unit_price": 2.0},
        {"up_to": 10000, "unit_price": 1.2},
        {"up_to": None, "unit_price": 0.6},
    ],
}


def selftest():
    failures = 0

    def check(name, got, want):
        nonlocal failures
        if got != want:
            failures += 1
            print("FAIL %s: got %r want %r" % (name, got, want))

    # Graduated: 1500 units = 1000 x Rs2 + 500 x Rs1.20 = 2000 + 600 = 2600
    paise, bands = tiered(1500, SAMPLE_PRICING["tiers"])
    check("tiered_1500", paise, 260000)
    check("tiered_bands", len(bands), 2)
    check("tiered_first_band", bands[0]["paise"], 200000)

    # 12000 units = 2000 + 9000x1.20=10800 + 2000x0.60=1200 -> 14000
    check("tiered_12000", tiered(12000, SAMPLE_PRICING["tiers"])[0], 1400000)

    # Proration: half a 30 day month at 5000 flat = 2500
    flat, share = prorate(500000, date(2027, 1, 16), date(2027, 1, 1), date(2027, 1, 30))
    check("prorate_half", flat, 250000)
    check("prorate_share", round(share, 2), 0.5)

    # Minimum commit tops up a small invoice to the floor, not above it.
    small = invoice("a", 100, SAMPLE_PRICING, date(2027, 1, 1), date(2027, 1, 31))
    check("min_commit_topup", small["total_paise"], 900000)
    big = invoice("b", 20000, SAMPLE_PRICING, date(2027, 1, 1), date(2027, 1, 31))
    check("no_topup_when_above", big["minimum_top_up"], 0)

    # Whole invoice adds up: flat + usage + top-up == total.
    for row in (small, big):
        check("adds_up_" + row["customer"],
              row["flat_fee"] + row["usage"] + row["minimum_top_up"], row["total_paise"])

    print("%d checks failed" % failures if failures else "all checks passed")
    return 1 if failures else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Usage to invoice, in whole paise.")
    parser.add_argument("pricing", nargs="?")
    parser.add_argument("usage", nargs="?")
    parser.add_argument("--period-start", default="2027-01-01")
    parser.add_argument("--period-end", default="2027-01-31")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv) if argv is not None else parser.parse_args()

    if args.selftest:
        return selftest()

    pricing = json.load(open(args.pricing, encoding="utf-8"))
    with open(args.usage, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    invoices = run(pricing, rows,
                   date.fromisoformat(args.period_start), date.fromisoformat(args.period_end))
    if args.json:
        print(json.dumps(invoices, indent=2))
        return 0
    for item in invoices:
        print("%-12s %6d units   flat %8s   usage %8s   top-up %8s   total %10s" % (
            item["customer"], item["units"], rupees(item["flat_fee"]),
            rupees(item["usage"]), rupees(item["minimum_top_up"]), item["total"]))
    print("\n%-12s %26s" % ("invoice total", rupees(sum(i["total_paise"] for i in invoices))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
