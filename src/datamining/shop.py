"""PannonShop – the book's business running case.

Generates two years of transaction data for a fictitious Hungarian online shop,
following the schema of the Online Retail II dataset (UCI; Chen et al., 2012). Since we
generate the data ourselves, the "true" underlying structure (customer segments, churn,
planted purchase rules, anomalous transactions) is known, so the results of the methods
can be verified. Generation is deterministic: the same `seed` gives the same data.

Main function: :func:`generate_shop`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Product catalogue: category -> subcategory -> (product, average price in HUF)
# ---------------------------------------------------------------------------
CATALOG: dict[str, dict[str, list[tuple[str, float]]]] = {
    "Coffee & tea": {
        "Coffee": [("Coffee beans 1 kg", 7990), ("Ground coffee 250 g", 2490), ("Coffee capsules 30 pcs", 3290),
                   ("Decaf coffee 250 g", 2790)],
        "Tea": [("Green tea 50 bags", 1490), ("Black tea 50 bags", 1290), ("Fruit tea 40 g", 1190),
                ("Matcha powder 30 g", 3990)],
        "Accessories": [("Descaler 500 ml", 1990), ("Milk frothing jug", 4490), ("Coffee filter paper 100 pcs", 890)],
    },
    "Home appliances": {
        "Coffee machines": [("Coffee machine", 89990), ("Moka pot", 8990), ("Coffee grinder", 19990)],
        "Kitchen appliances": [("Electric kettle", 12990), ("Blender", 24990), ("Toaster", 14990)],
    },
    "Kitchenware": {
        "Cookware": [("Teapot", 6990), ("Cast-iron frying pan", 15990), ("Saucepan set", 29990)],
        "Utensils": [("Silicone spatula", 1490), ("Kitchen scale", 6490), ("Knife set", 18990),
                     ("Chopping board", 4990)],
        "Mugs": [("Porcelain mug", 2490), ("Travel mug", 5990), ("Espresso cup set", 7990)],
    },
    "Decoration": {
        "Candles": [("Scented candle", 3490), ("Tealights 50 pcs", 1990), ("Candle holder", 4990)],
        "Home textiles": [("Cushion", 5990), ("Throw blanket", 9990), ("Table runner", 4490)],
        "Seasonal": [("Advent wreath", 7990), ("Christmas lights", 6990), ("Christmas ornament set", 5490)],
    },
    "Gifts": {
        "Packaging": [("Gift wrapping", 990), ("Gift box", 1990), ("Gift card", 490)],
        "Gift items": [("Gift voucher HUF 10,000", 10000), ("Ceramic fridge magnet", 1290),
                       ("Photo album", 6990)],
    },
    "Stationery": {
        "Paper": [("Dotted notebook A5", 1990), ("Planner", 4990), ("Notepad", 990)],
        "Writing": [("Pen set", 2990), ("Fountain pen", 12990), ("Highlighters 4 pcs", 1490)],
    },
}

#: Planted purchase rules: if the antecedent is in the basket, the consequent is added
#: with this probability. The algorithms of Chapter 6 should find them.
PLANTED_RULES: list[tuple[tuple[str, ...], str, float]] = [
    (("Coffee machine",), "Coffee beans 1 kg", 0.70),
    (("Coffee machine",), "Descaler 500 ml", 0.45),
    (("Coffee grinder",), "Coffee beans 1 kg", 0.60),
    (("Teapot",), "Green tea 50 bags", 0.55),
    (("Teapot",), "Black tea 50 bags", 0.40),
    (("Dotted notebook A5",), "Pen set", 0.50),
    (("Milk frothing jug",), "Coffee beans 1 kg", 0.50),
    (("Scented candle",), "Candle holder", 0.35),
]

SEGMENTS = {
    # name: (share, expected orders per year, expected basket size,
    #        quantity multiplier, annual churn rate, category preference)
    "loyal":          (0.22, 9.0, 4.0, 1.0, 0.15, {"Coffee & tea": 3, "Kitchenware": 2, "Stationery": 1}),
    "occasional":     (0.38, 1.6, 2.5, 1.0, 0.55, {"Gifts": 2, "Decoration": 2, "Kitchenware": 1}),
    "bargain hunter": (0.20, 3.5, 3.5, 1.3, 0.35, {"Home appliances": 2, "Decoration": 2, "Kitchenware": 2}),
    "reseller":       (0.05, 6.0, 9.0, 12.0, 0.10, {"Coffee & tea": 3, "Gifts": 2, "Decoration": 2}),
    "churning":       (0.15, 5.0, 3.0, 1.0, 2.50, {"Coffee & tea": 2, "Stationery": 2, "Gifts": 1}),
}

REGIONS = {
    "Central Hungary": 0.34, "Central Transdanubia": 0.11, "Western Transdanubia": 0.10,
    "Southern Transdanubia": 0.08, "Northern Hungary": 0.09, "Northern Great Plain": 0.11,
    "Southern Great Plain": 0.10, "Austria": 0.03, "Slovakia": 0.02, "Germany": 0.02,
}

PROMO_WEEKS = {  # promotion periods (ISO week): Black Friday and the early-January sale
    2024: [2, 3, 47, 48], 2025: [2, 3, 47, 48],
}


@dataclass
class ShopData:
    """The generated data and the ground truth in one bundle."""
    transactions: pd.DataFrame
    products: pd.DataFrame
    customers: pd.DataFrame
    reviews: pd.DataFrame
    truth: dict = field(default_factory=dict)


def _product_table() -> pd.DataFrame:
    rows = []
    code = 10001
    for cat, subs in CATALOG.items():
        for sub, items in subs.items():
            for name, price in items:
                rows.append({"StockCode": str(code), "Description": name, "Category": cat,
                             "Subcategory": sub, "ListPrice": float(price)})
                code += 1
    return pd.DataFrame(rows)


def _seasonality(dates: pd.DatetimeIndex) -> np.ndarray:
    """Relative daily sales intensity: yearly (Christmas peak, summer dip) and weekly pattern."""
    doy = dates.dayofyear.values
    yearly = 1.0 + 0.25 * np.cos(2 * np.pi * (doy - 15) / 365.25)          # winter > summer
    xmas = 1.0 + 1.6 * np.exp(-0.5 * ((doy - 345) / 12.0) ** 2)             # mid-December
    weekly = np.array([0.95, 0.92, 0.95, 1.0, 1.08, 1.12, 0.98])[dates.dayofweek.values]
    return yearly * xmas * weekly


def generate_shop(seed: int = 2026, n_customers: int = 3000,
                  start: str = "2024-01-01", end: str = "2025-12-31") -> ShopData:
    """Generating the PannonShop data.

    Parameters
    ----------
    seed : int
        Seed of the random number generator (reproducibility).
    n_customers : int
        Number of registered customers.
    start, end : str
        First and last day of the period studied.

    Returns
    -------
    ShopData
        ``transactions`` (invoice lines, in the Online Retail II schema),
        ``products``, ``customers``, ``reviews`` and ``truth`` (the ground truth).
    """
    rng = np.random.default_rng(seed)
    products = _product_table()
    name2code = dict(zip(products.Description, products.StockCode))
    days = pd.date_range(start, end, freq="D")
    season = _seasonality(days)
    season = season / season.mean()
    horizon_years = len(days) / 365.25

    # ---------------- customers ----------------
    seg_names = list(SEGMENTS)
    seg_p = np.array([SEGMENTS[s][0] for s in seg_names])
    seg = rng.choice(seg_names, size=n_customers, p=seg_p / seg_p.sum())
    region_names = list(REGIONS)
    reg_p = np.array(list(REGIONS.values()))
    region = rng.choice(region_names, size=n_customers, p=reg_p / reg_p.sum())
    # registration: uniformly over the first 60% of the period
    reg_day = rng.integers(0, int(0.6 * len(days)), size=n_customers)
    reg_day[rng.random(n_customers) < 0.35] = 0  # customers already registered at the start of the period
    churn_rate = np.array([SEGMENTS[s][4] for s in seg])
    lifetime_days = rng.exponential(365.25 / churn_rate)
    churn_day = reg_day + lifetime_days
    customers = pd.DataFrame({
        "CustomerID": np.arange(12001, 12001 + n_customers).astype(str),
        "Region": region,
        "Registered": days[reg_day],
    })

    # ---------------- orders ----------------
    cat_names = list(CATALOG)
    prod_by_cat = {c: products.index[products.Category == c].to_numpy() for c in cat_names}
    promo_mask = np.array([d.isocalendar().week in PROMO_WEEKS.get(d.year, []) for d in days])

    lines = []
    inv_no = 240001
    for i in range(n_customers):
        s = seg[i]
        _, rate, basket_mu, qty_mult, _, pref = SEGMENTS[s]
        lo = reg_day[i]
        hi = int(min(len(days) - 1, churn_day[i]))
        if hi <= lo:
            hi = lo + 1 if lo + 1 < len(days) else lo
        intensity = season[lo:hi + 1].copy()
        if s == "bargain hunter":
            intensity = intensity * np.where(promo_mask[lo:hi + 1], 6.0, 0.6)
        lam = rate / 365.25 * intensity
        n_orders_day = rng.poisson(lam)
        order_days = np.repeat(np.arange(lo, hi + 1), n_orders_day)
        if i < 40:  # guarantee at least one order for a few early customers
            order_days = np.append(order_days, lo)
        w = np.array([pref.get(c, 0.4) for c in cat_names], dtype=float)
        w /= w.sum()
        for d in order_days:
            k = max(1, rng.poisson(basket_mu - 1) + 1)
            cats = rng.choice(cat_names, size=k, p=w)
            items = {int(rng.choice(prod_by_cat[c])) for c in cats}
            # in December gift wrapping often ends up in the basket
            if days[d].month == 12 and rng.random() < 0.35:
                items.add(int(products.index[products.Description == "Gift wrapping"][0]))
            # planted rules
            names = set(products.Description.values[list(items)])
            for ante, cons, p in PLANTED_RULES:
                if set(ante) <= names and rng.random() < p:
                    items.add(int(products.index[products.Description == cons][0]))
            hour = int(np.clip(rng.normal(14, 4), 6, 23))
            ts = days[d] + pd.Timedelta(hours=hour, minutes=int(rng.integers(0, 60)))
            disc = 0.8 if (promo_mask[d] and rng.random() < 0.7) else 1.0
            for it in items:
                base_q = rng.geometric(0.6)
                q = int(np.ceil(base_q * qty_mult * rng.uniform(0.6, 1.4))) if qty_mult > 1 else int(base_q)
                price = products.ListPrice.values[it] * disc
                lines.append((f"S{inv_no}", products.StockCode.values[it],
                              products.Description.values[it], q, ts, round(price, 0),
                              customers.CustomerID.values[i], region[i]))
            inv_no += 1

    tx = pd.DataFrame(lines, columns=["Invoice", "StockCode", "Description", "Quantity",
                                      "InvoiceDate", "Price", "CustomerID", "Region"])

    # ---------------- guest purchases (missing customer ID) ----------------
    guest_inv = tx.Invoice.drop_duplicates().sample(frac=0.07, random_state=seed).values
    tx.loc[tx.Invoice.isin(guest_inv), "CustomerID"] = np.nan

    # ---------------- data quality errors ----------------
    # cancellation: ~2% of the invoices get a negative mirror invoice with a "C" prefix
    canc_inv = tx.Invoice.drop_duplicates().sample(frac=0.02, random_state=seed + 1).values
    canc = tx[tx.Invoice.isin(canc_inv)].copy()
    canc["Invoice"] = "C" + canc.Invoice.str[1:]
    canc["Quantity"] = -canc.Quantity
    canc["InvoiceDate"] = (canc.InvoiceDate + pd.to_timedelta(rng.integers(1, 72, len(canc)), unit="h")).clip(upper=pd.Timestamp(end) + pd.Timedelta(hours=23))
    # postage lines (not a product!)
    post_inv = tx.Invoice.drop_duplicates().sample(frac=0.15, random_state=seed + 2).values
    post = (tx[tx.Invoice.isin(post_inv)].groupby("Invoice", as_index=False).first())
    post["StockCode"], post["Description"], post["Quantity"], post["Price"] = "POST", "Postage", 1, 1490.0
    # duplicated rows and text noise in the description
    dup = tx.sample(frac=0.004, random_state=seed + 3)
    tx = pd.concat([tx, canc, post, dup], ignore_index=True)
    noisy = rng.random(len(tx)) < 0.01
    tx.loc[noisy, "Description"] = tx.loc[noisy, "Description"].str.upper() + "  "
    # a few zero prices (free gifts) and mistyped extreme prices
    zero = rng.random(len(tx)) < 0.002
    tx.loc[zero, "Price"] = 0.0
    typo = rng.random(len(tx)) < 0.0005
    tx.loc[typo, "Price"] = tx.loc[typo, "Price"] * 100

    # ---------------- anomalous (suspected fraud) orders – Chapter 11 ----------------
    n_fraud = 25
    fraud_rows = []
    fraud_inv = []
    for j in range(n_fraud):
        d = days[rng.integers(len(days) // 3, len(days))]
        ts = d + pd.Timedelta(hours=int(rng.choice([1, 2, 3, 4])), minutes=int(rng.integers(0, 60)))
        cid = str(19001 + j)  # new, previously unseen customer
        inv = f"S{inv_no}"
        inv_no += 1
        fraud_inv.append(inv)
        for it in rng.choice(products.index[products.ListPrice > 15000], size=rng.integers(2, 5), replace=False):
            fraud_rows.append((inv, products.StockCode.values[it], products.Description.values[it],
                               int(rng.integers(8, 30)), ts, products.ListPrice.values[it], cid,
                               rng.choice(["Germany", "Austria", "Slovakia"])))
    tx = pd.concat([tx, pd.DataFrame(fraud_rows, columns=tx.columns)], ignore_index=True)

    tx = tx.sort_values(["InvoiceDate", "Invoice"]).reset_index(drop=True)
    tx["InvoiceDate"] = pd.to_datetime(tx.InvoiceDate)

    # ---------------- customer reviews (Chapter 13) ----------------
    reviews = _generate_reviews(rng, products, tx, n=3000)

    truth = {
        "segment": pd.Series(seg, index=customers.CustomerID, name="segment"),
        "churn_date": pd.Series(days[0] + pd.to_timedelta(churn_day, unit="D"),
                                index=customers.CustomerID, name="churn"),
        "planted_rules": PLANTED_RULES,
        "fraud_invoices": fraud_inv,
        "cancel_invoices": ["C" + s[1:] for s in canc_inv],
        "promo_weeks": PROMO_WEEKS,
    }
    customers["Segment_true"] = seg  # for verification only! models must not use it
    return ShopData(transactions=tx, products=products, customers=customers,
                    reviews=reviews, truth=truth)


# ---------------------------------------------------------------------------
# Free-text customer reviews: sentences assembled by aspect (product, delivery, price,
# customer service). The star rating follows from the weighted sentiment of the aspects,
# so the link between text and rating is strong but not perfect – as in reality.
# ---------------------------------------------------------------------------
_ASPECT = {
    "product": {
        +1: ["I am very happy with the {t}.", "{A} {t} is of excellent quality.",
             "{A} {t} looks exactly like in the picture.", "Beautiful design, {a} {t} is perfect as a gift too.",
             "{A} {t} works flawlessly.", "{A} {t} is better than I expected.",
             "A sturdy, well-made {t}.", "{A} {t} has proved great in everyday use."],
        0:  ["An average {t}, does the job.", "{A} {t} is fine but nothing special.",
             "A {t} of medium quality.", "{A} {t} is usable, though it has shortcomings."],
        -1: ["{A} {t} was a disappointment.", "{A} {t} broke after two weeks.", "Poor quality {t}.",
             "{A} {t} is nothing like the description.", "{A} {t} wears out quickly.",
             "{A} {t} does not work properly.", "{A} {t} is made of flimsy material."],
    },
    "delivery": {
        +1: ["Delivery was fast.", "The parcel arrived the next day.", "It arrived carefully packed."],
        0:  ["Delivery took place within the promised time.", "The courier delivered it without problems."],
        -1: ["Delivery was a week late.", "It arrived in a damaged box.", "The courier did not show up on time."],
    },
    "price": {
        +1: ["Unbeatable value for money.", "I got it at a very good price on sale.", "Worth the money."],
        0:  ["The price is acceptable.", "Not cheap, but not expensive either."],
        -1: ["Too expensive for what it offers.", "It was money down the drain.", "You can get it cheaper elsewhere."],
    },
    "service": {
        +1: ["Customer service helped quickly and kindly.", "The complaint was handled immediately."],
        0:  ["I had no dealings with customer service."],
        -1: ["Customer service did not answer my e-mail.", "The complaint dragged on for weeks."],
    },
}
_CLOSE = {+1: ["Highly recommended!", "I will definitely order again.", "Five stars.", ""],
          0: ["", "We will see how durable it is."],
          -1: ["I do not recommend it.", "Never again.", "I am disappointed.", ""]}


def _article(word: str) -> str:
    """Definite article; kept as a function so that the templates stay language-independent."""
    return "the"


def _sent(x: float) -> int:
    return 1 if x > 0.45 else (-1 if x < -0.45 else 0)


def _generate_reviews(rng, products, tx, n=3000) -> pd.DataFrame:
    sold = tx[(tx.StockCode != "POST") & tx.CustomerID.notna() & (tx.Quantity > 0)]
    sample = sold.sample(n=min(n, len(sold)), random_state=int(rng.integers(1e9)))
    # a different "true" quality per product -> a different rating distribution
    quality = dict(zip(products.StockCode, rng.normal(0.3, 0.8, len(products))))
    rows = []
    for _, r in sample.iterrows():
        name = r.Description.strip().lower()
        s_t = _sent(quality[r.StockCode] + rng.normal(0, 0.8))
        s_d = _sent(rng.normal(0.35, 0.9))
        s_a = _sent(rng.normal(0.1, 0.9))
        s_u = _sent(rng.normal(-0.1, 0.9)) if s_t < 0 and rng.random() < 0.5 else 0
        score = 3.2 + 1.3 * s_t + 0.5 * s_d + 0.45 * s_a + 0.4 * s_u + rng.normal(0, 0.45)
        stars = int(np.clip(np.round(score), 1, 5))
        art = _article(name)
        parts = [rng.choice(_ASPECT["product"][s_t]).format(t=name, a=art, A=art.capitalize())]
        if rng.random() < 0.6:
            parts.append(rng.choice(_ASPECT["delivery"][s_d]))
        if rng.random() < 0.45:
            parts.append(rng.choice(_ASPECT["price"][s_a]))
        if s_u != 0:
            parts.append(rng.choice(_ASPECT["service"][s_u]))
        middle = parts[1:]
        rng.shuffle(middle)
        parts = [parts[0]] + middle
        overall = 1 if stars >= 4 else (-1 if stars <= 2 else 0)
        parts.append(rng.choice(_CLOSE[overall]))
        rows.append({"CustomerID": r.CustomerID, "StockCode": r.StockCode,
                     "Date": r.InvoiceDate + pd.Timedelta(days=int(rng.integers(3, 20))),
                     "Stars": stars, "Text": " ".join(p for p in parts if p)})
    out = pd.DataFrame(rows)
    out["Sentiment"] = np.select([out.Stars >= 4, out.Stars <= 2], ["positive", "negative"], "neutral")
    return out.reset_index(drop=True)
