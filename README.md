# rate

Turn usage into an invoice, the way usage-based billing actually works.

Usage billing goes wrong in four places: graduated tiers, a plan that starts mid-month, a minimum commit, and rounding. All four are arithmetic someone has to be able to check by hand, so this does the arithmetic in whole paise and prints the working.

```
python3 rate.py pricing.json usage.csv
python3 rate.py pricing.json usage.csv --json
python3 rate.py --selftest
```

Standard library only. Money is integer paise everywhere; nothing becomes a float until it is printed.

## What it handles

- **Graduated tiers.** Each band is charged at its own rate, not the whole volume at the last rate. 1,500 units on 0-1,000 at Rs 2.00 and 1,000-10,000 at Rs 1.20 is Rs 2,600, and the JSON shows both bands.
- **Proration.** A plan that starts on the 16th pays for the days it was live. Rs 5,000 flat over 15 of 30 days is Rs 2,580.65, to the paise.
- **Minimum commit.** An invoice below the floor is topped up to the floor, and the top-up is a separate line so finance can see it is not usage.
- **A total that adds up.** Every invoice asserts flat + usage + top-up equals the total, and the run fails loudly if a customer's lines do not reconcile.

## On sample data

```
$ python3 rate.py pricing.json usage.csv
acme           1500 units   flat  5000.00   usage  2600.00   top-up  1400.00   total    9000.00
beta          20000 units   flat  2580.65   usage 18800.00   top-up     0.00   total   21380.65
gamma           100 units   flat  5000.00   usage   200.00   top-up  3800.00   total    9000.00

invoice total                   39380.65
```

`beta` started mid-month, so its flat fee is prorated; `gamma` used almost nothing and was lifted to the commit; `acme` paid its own usage plus a smaller top-up.

## What the self-test checks

```
all checks passed
```

- 1,500 units across two bands is Rs 2,600, and 12,000 units across three is Rs 14,000
- proration of a mid-month start is half the flat fee for half the days
- a small invoice is topped up to the commit, a large one is not
- flat + usage + top-up equals the total on both

## What it is not

- It is not a billing system. No ledger, no dunning, no tax, no credit notes, no currency conversion.
- The pricing model is one flat fee plus one graduated meter. Real contracts have several meters, overage caps and ramps; the shape here is the smallest one that still gets the arithmetic honest.
- Rounding is half-up at the band level in paise. If a contract says otherwise, that is a line to change, not a bug to argue about.
