"""Export of the running-case data to the data/ folder (CSV), for Excel, SQL and other tools.

The code of the book generates the data directly with the `datamining` package, so these
files are for convenience only. Usage:  python scripts/gen_data.py
"""
from pathlib import Path

import datamining as dm

D = Path(__file__).resolve().parents[1] / "data"
D.mkdir(exist_ok=True)
s = dm.load_shop()
s.transactions.to_csv(D / "pannonshop_transactions.csv.gz", index=False)
s.products.to_csv(D / "pannonshop_products.csv", index=False)
s.customers.drop(columns=["Segment_true"]).to_csv(D / "pannonshop_customers.csv", index=False)
s.reviews.to_csv(D / "pannonshop_reviews.csv.gz", index=False)
p = dm.load_plant()
p.measurements.to_csv(D / "pannonplant_measurements_10min.csv.gz", index=False)
p.hourly.to_csv(D / "pannonplant_hourly.csv.gz", index=False)
p.alarms.to_csv(D / "pannonplant_alarms.csv", index=False)
p.lab.to_csv(D / "pannonplant_lab.csv", index=False)
dm.load_shift_log().drop(columns=["event"]).to_csv(D / "pannonplant_shift_log.csv", index=False)
print("Done:", sorted(f.name for f in D.iterdir()))
