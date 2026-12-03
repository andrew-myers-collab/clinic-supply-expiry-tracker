# clinic-supply-expiry-tracker

[![ci](https://github.com/andrew-myers-collab/clinic-supply-expiry-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/clinic-supply-expiry-tracker/actions/workflows/ci.yml)

A free clinic holds donated and bought supplies with expiry dates. Expired items stay on shelves, and newer lots get used first by mistake. This tool records supply lots with their expiry dates, lists what is expired or expiring, and prints a use-first list for each shelf. It is written for volunteers and a supply lead, not for engineers.

This tool tracks dates. It gives no clinical advice and does not say a product is safe after its date. Follow your medical director and the supplier labels for every expiry decision.

## Quick start

Needs Python 3.12 or newer. There is nothing to install.

```
python -m clinicsupply demo
```

Real use (below, `clinicsupply` means `python -m clinicsupply`):

```
clinicsupply add gauze --lot G123 --expiry 2027-02-28 --qty 40 --shelf B2
clinicsupply expiring        # weekly check: expired, then expiring in 30, 60, 90 days
clinicsupply use-first       # which lot to use first, walking each shelf in order
clinicsupply use gauze --qty 5
```

Commands: `init`, `add`, `use`, `discard`, `expiring`, `expired`, `use-first`, `stock`, `import`, `export`, `demo`. Global options: `--db FILE` (default `clinicsupply.db`) and `--today YYYY-MM-DD`. Run `clinicsupply COMMAND --help` for each command. Exit codes: 0 ok; 1 the report found expired stock, a use was short, or an import skipped rows; 2 usage error or bad file.

## Sample output

Real output of `python -m clinicsupply demo` (shortened here; the full run lists every item):

```
Clinic supplies, today Jun 01, 2026
Demo Free Clinic. All data is synthetic.
Import: 38 rows loaded, 1 skipped.
  Line 21: CSE004: '2026-02-30' is not a real calendar date. Write it as YYYY-MM-DD or YYYY-MM.

EXPIRED  Cotton balls        lot CB1   shelf B1  6   expired 152 days ago
EXPIRED  Wound dressing 2x2  lot WD1   shelf B2  18  expired 22 days ago
EXPIRED  Saline flush        lot S77   shelf F1  25  expired 12 days ago
TODAY    Alcohol swabs       lot A9    shelf B1  10  expires today
SOON30   Gauze pads 4x4      lot G101  shelf B2  40  29 days left
SOON30   Exam gloves M       lot GM1   shelf A1  12  30 days left
...
SOON90   Rapid test kits     lot RT1   shelf F2  10  90 days left  COLD

USE FIRST  Gauze pads 4x4: lot G101 (Jun 30) before lot G123 (Feb 28, 2027) before lot G140 (Jan 31, 2028)
...
This list shows dates only. A supply lead decides what to do with each item.
```

## The first-expired-first-out rule

Use the lot that expires first. Every report and the `use` command follow the same order for the lots of one item:

1. The earlier expiry date comes first. A lot with no expiry date comes after every lot that has one.
2. If the expiry dates are equal, the lot received earlier comes first.
3. If that is equal too, the lot code in text order comes first, then the lot id.
4. A lot with a quantity of 0 is skipped.

Example: gauze has lot G123 (expires Feb 28, 2027) and lot G101 (expires Jun 30, 2026). Lot G101 comes first, even though G123 arrived earlier or sits at the front of the shelf. `use gauze --qty 45` with 40 in G101 and 40 in G123 takes 40 from G101 and 5 from G123.

`use` never takes from an expired lot. It says how many expired lots it left alone (CSE001). If the stock that is in date is smaller than the quantity asked for, it takes nothing and prints the shortage (CSE002). A lot that expires today can still be used and is taken first.

## Report groups and day counts

`days left` is the expiry date minus today, in calendar days. The groups, in print order:

| Group | Days left |
|---|---|
| EXPIRED | below 0 |
| TODAY | 0 |
| SOON30 | 1 to 30 |
| SOON60 | 31 to 60 |
| SOON90 | 61 to 90 |

A lot goes in the smallest window that fits. A lot with more than 90 days left, or no expiry date, is not listed. Change the windows with `--windows 14,45`. Rows inside a group sort by expiry date, item name, and lot code. A `COLD` tag marks a lot with the refrigeration flag; it is information only.

`use-first` lists only items that have more than one lot in date. The first lot is `USE FIRST`, later lots are `LATER`, and a lot with 30 days or less left also gets `USE SOON`. Rows sort by shelf so a volunteer can walk the shelf in order; the first-expired-first-out marks do not change with the shelf sort. `use-first --shelf B2` shows one shelf, with marks that still compare against the lots on every shelf.

## CSV import

```
name,lot,expiry,qty,shelf,cold,unit
Gauze pads 4x4,G123,2027-02-28,40,B2,no,box
Saline flush,S77,2026-06-10,25,F1,no,each
```

All seven columns must be in the header. `expiry` is `YYYY-MM-DD`, `YYYY-MM` (the last day of that month), or `none`. `cold` is `yes` or `no`. A bad row is reported with its line number and the other rows still load. A missing column or an unreadable file stops the import with exit code 2. `export --out DIR` writes `DIR/lots.csv` in the same format. Importing a file twice adds the quantities twice, because a lot with the same item, lot code, and expiry date adds to the existing lot.

## Design notes

- Standard library only (`sqlite3`, `csv`, `argparse`). Python 3.12 or newer.
- Three tables: `items`, `lots`, `moves`. Each lot quantity equals the sum of its moves (`receive`, `use`, `discard`, `adjust`). `stock` checks this and prints the result.
- A change writes all of its moves in one transaction. If one move fails, none stays.
- The first-expired-first-out sort key is one function (`fefo.py`). The reports and `use` share it.
- The code never changes an expiry date and never uses an expired lot.
- Error codes: CSE001 expired lots were left unused; CSE002 short stock; CSE003 reason needed; CSE004 bad date; CSE005 bad quantity; CSE006 expiry over 15 years away (add `--confirm-far`). CSE007 to CSE014 cover unknown lot or item, empty lot, not enough in a lot, bad value in a file, and file problems.
- Tests: `python -m unittest discover -s tests -v`.

## Limits

- No patient data, no medication dispensing, no ordering, no temperature logs, no web page, no network.
- No clinical decisions. The tool lists dates. A supply lead decides what to do with each item.
- The `adjust` move exists in the code and the tests, but no command exposes it yet.
- Item names must match (letter case is ignored). `gauze` and `Gauze pads 4x4` are two items.
- No standard is claimed. First-expired-first-out is a general stock rotation practice.
- One user at a time. SQLite file locking is the only protection.

All data is synthetic. The demo clinic and every item, lot, and shelf are made up.

This tool tracks dates. It gives no clinical advice and does not say a product is safe after its date.

## License

MIT. See `LICENSE`.
