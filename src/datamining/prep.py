"""The data preparation steps developed in Chapter 3, in reusable form.

Later chapters call these functions, so every chapter starts from the same
cleaned data.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# PannonShop
# ---------------------------------------------------------------------------
def clean_transactions(tx: pd.DataFrame, products: pd.DataFrame | None = None,
                       keep_cancellations: bool = False) -> pd.DataFrame:
    """Cleaning the invoice lines.

    Steps: standardising the text fields, removing fully identical (duplicate) rows,
    dropping non-product lines (postage) and zero-price rows, correcting unit prices
    recorded as a multiple of the list price (typos) and – by default – removing the
    cancelled invoices together with their cancellations.
    """
    d = tx.copy()
    d["Description"] = d.Description.str.strip().str.capitalize()
    d = d.drop_duplicates()
    d = d[d.StockCode != "POST"]
    d = d[d.Price > 0]
    if products is not None:
        listp = d.StockCode.map(products.set_index("StockCode").ListPrice)
        typo = d.Price > 20 * listp
        d.loc[typo, "Price"] = d.loc[typo, "Price"] / 100
        # take the description from the master data (consistent spelling)
        d["Description"] = d.StockCode.map(products.set_index("StockCode").Description)
    if not keep_cancellations:
        cancel = d.Invoice.str.startswith("C")
        original = "S" + d.loc[cancel, "Invoice"].str[1:]
        d = d[~cancel & ~d.Invoice.isin(set(original))]
    d["Value"] = d.Quantity * d.Price
    return d.reset_index(drop=True)


def customer_features(tx_clean: pd.DataFrame, ref_date: str | pd.Timestamp | None = None,
                      products: pd.DataFrame | None = None) -> pd.DataFrame:
    """Customer-level features (RFM and purchase structure) from the cleaned invoice lines.

    R (recency): days elapsed since the last purchase up to the reference date;
    F (frequency): number of invoices; M (monetary): total net purchase value.
    In addition: average basket value, basket size, average time between purchases,
    average quantity per line, share of purchases made in promotion weeks and
    spending shares by category.
    """
    d = tx_clean[tx_clean.CustomerID.notna()].copy()
    if ref_date is None:
        ref_date = d.InvoiceDate.max().normalize() + pd.Timedelta(days=1)
    ref_date = pd.Timestamp(ref_date)
    d = d[d.InvoiceDate < ref_date]
    inv = (d.groupby(["CustomerID", "Invoice"])
             .agg(date=("InvoiceDate", "first"), value=("Value", "sum"),
                  lines=("StockCode", "nunique"), qty=("Quantity", "mean"))
             .reset_index())
    g = inv.groupby("CustomerID")
    feats = pd.DataFrame({
        "R_days": (ref_date - g.date.max()).dt.days,
        "F_invoices": g.size(),
        "M_value": g.value.sum(),
        "avg_basket_value": g.value.mean(),
        "avg_basket_size": g.lines.mean(),
        "avg_quantity": g.qty.mean(),
        "first_purchase_days": (ref_date - g.date.min()).dt.days,
    })
    span = feats.first_purchase_days - feats.R_days
    feats["avg_interpurchase_days"] = np.where(feats.F_invoices > 1, span / (feats.F_invoices - 1).clip(lower=1), np.nan)
    wk = inv.date.dt.isocalendar()
    promo = ((wk.week.isin([2, 3, 47, 48])).astype(float)).groupby(inv.CustomerID).mean()
    feats["promo_share"] = promo
    if products is not None:
        cat = d.merge(products[["StockCode", "Category"]], on="StockCode")
        share = cat.pivot_table(index="CustomerID", columns="Category", values="Value",
                                aggfunc="sum", fill_value=0)
        share = share.div(share.sum(axis=1), axis=0)
        # fixed column order (the same as in the first published version of the package)
        order = ["Gifts", "Decoration", "Home appliances", "Kitchenware", "Coffee & tea", "Stationery"]
        share = share[[c for c in order if c in share.columns] + [c for c in share.columns if c not in order]]
        short = {"Coffee & tea": "coffee", "Home appliances": "appliance", "Kitchenware": "kitchen",
                 "Decoration": "decor", "Gifts": "gift", "Stationery": "stationery"}
        share.columns = ["share_" + short.get(c, c) for c in share.columns]
        feats = feats.join(share)
    return feats


# ---------------------------------------------------------------------------
# Pannon Plant
# ---------------------------------------------------------------------------
def hampel(x: pd.Series, window: int = 7, k: float = 3.0, min_scale: float | None = None) -> pd.Series:
    """Hampel filter: flags as outliers the points lying outside k·MAD around the moving median.

    Returns a boolean series (True = outlier). The factor 1.4826 makes the MAD
    comparable with the standard deviation under a normal distribution. In a short window
    the local MAD estimate can be very small (especially for rounded data), which leads to
    false alarms; the scale is therefore bounded from below (by default by the median of
    the local MAD values).
    """
    med = x.rolling(window, center=True, min_periods=1).median()
    mad = (x - med).abs().rolling(window, center=True, min_periods=1).median() * 1.4826
    if min_scale is None:
        min_scale = float(mad[mad > 0].median())
    scale = mad.clip(lower=min_scale)
    return (x - med).abs() > k * scale


def clean_plant(m: pd.DataFrame, max_gap: int = 3) -> pd.DataFrame:
    """Cleaning the 10-minute plant measurements.

    Steps: physically impossible values (e.g. 0 bar pressure during operation) and the
    spikes flagged by the Hampel filter are set to missing, then gaps of at most
    ``max_gap`` samples are linearly interpolated. The rows of the cleaning shutdowns
    (``F_feed`` < 1) are flagged in the ``shutdown`` column.
    """
    d = m.copy().set_index("time")
    sensors = ["T_reactor", "F_coolant", "P_reactor", "T_coolant"]
    d["shutdown"] = d.F_feed < 1.0
    for c in sensors:
        s = d[c].copy()
        s[(s <= 0) & ~d.shutdown] = np.nan
        s[hampel(s.interpolate(limit=max_gap), window=7, k=5.0) & ~d.shutdown] = np.nan
        d[c] = s.interpolate(limit=max_gap, limit_area="inside")
    return d.reset_index()


# ---------------------------------------------------------------------------
# Modelling tables for the supervised learning chapters
# ---------------------------------------------------------------------------
def churn_dataset(tx_clean: pd.DataFrame, products: pd.DataFrame, cutoff: str = "2025-07-01",
                  horizon_days: int = 183, active_days: int = 365) -> pd.DataFrame:
    """Churn prediction table.

    The features are computed from the purchases before ``cutoff`` (we cannot see the
    future); the target is 1 if the customer made no purchase in the ``horizon_days`` days
    after ``cutoff``. Only customers who bought at least once in the ``active_days`` days
    before ``cutoff`` (active customers) are included.
    """
    cutoff = pd.Timestamp(cutoff)
    feats = customer_features(tx_clean, cutoff, products)
    feats = feats[feats.R_days <= active_days]
    future = tx_clean[(tx_clean.InvoiceDate >= cutoff) &
                    (tx_clean.InvoiceDate < cutoff + pd.Timedelta(days=horizon_days))]
    bought = set(future.CustomerID.dropna())
    feats["churned"] = (~feats.index.isin(bought)).astype(int)
    return feats


def quality_dataset(m_clean: pd.DataFrame, lab: pd.DataFrame, window: str = "60min") -> pd.DataFrame:
    """Lab samples and the process variables averaged over the window before sampling, in one table.

    Returns: time, grade, window means of the process variables, ``c_product`` (lab),
    ``impurity`` (lab) and ``in_spec`` (quality label).
    """
    num = ["T_ambient", "F_feed", "c_feed", "T_feed", "T_reactor", "T_setpoint",
           "F_coolant", "T_coolant", "P_reactor", "P_mixer", "E_power"]
    d = m_clean.set_index("time")[num].rolling(window, min_periods=3).mean()
    out = lab.set_index("time").join(d, how="left")
    out = out.dropna(subset=num).reset_index()
    out["dT"] = out.T_reactor - out.T_setpoint
    return out
