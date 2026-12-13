"""Mini datasets small enough to be worked through by hand in the worked examples of the chapters."""
from __future__ import annotations

import numpy as np
import pandas as pd


def quality_mini() -> pd.DataFrame:
    """Quality grading of 14 production batches – the hand-worked example for decision trees and naive Bayes (Chapter 9)."""
    rows = [
        # Temperature, Material, Shift, Maintained, Quality
        ("high",   "A", "day",   "no",  "scrap"),
        ("high",   "A", "day",   "yes", "scrap"),
        ("normal", "A", "day",   "no",  "good"),
        ("low",    "B", "day",   "no",  "good"),
        ("low",    "B", "night", "no",  "good"),
        ("low",    "B", "night", "yes", "scrap"),
        ("normal", "B", "night", "yes", "good"),
        ("high",   "B", "day",   "no",  "scrap"),
        ("high",   "B", "night", "no",  "good"),
        ("low",    "A", "day",   "no",  "good"),
        ("high",   "A", "night", "yes", "good"),
        ("normal", "B", "day",   "yes", "good"),
        ("normal", "A", "night", "no",  "good"),
        ("low",    "A", "day",   "yes", "scrap"),
    ]
    return pd.DataFrame(rows, columns=["Temperature", "Material", "Shift", "Maintained", "Quality"])


def basket_mini() -> list[list[str]]:
    """Eight shopping baskets for the hand-worked Apriori and FP-growth example (Chapter 6)."""
    return [
        ["coffee", "milk", "sugar"],
        ["coffee", "milk"],
        ["tea", "lemon", "sugar"],
        ["coffee", "milk", "biscuits"],
        ["tea", "lemon"],
        ["coffee", "sugar", "biscuits"],
        ["coffee", "milk", "sugar", "biscuits"],
        ["tea", "milk", "biscuits"],
    ]


def points_mini() -> pd.DataFrame:
    """Seven points in the plane for the hand-worked hierarchical and k-means clustering example (Chapter 5)."""
    return pd.DataFrame({"x1": [1.0, 1.5, 3.0, 5.0, 3.5, 4.5, 3.5],
                         "x2": [1.0, 2.0, 4.0, 7.0, 5.0, 5.0, 4.5]},
                        index=list("ABCDEFG"))


def regression_mini() -> pd.DataFrame:
    """Six measurements: cooling-water flow (m3/h) and electric power consumption (kW) – Chapter 8."""
    return pd.DataFrame({"F_coolant": [2.0, 3.0, 4.0, 5.0, 6.0, 7.0],
                         "E_power": [64.1, 66.0, 69.2, 70.1, 73.4, 74.8]})


def timeseries_mini() -> tuple[np.ndarray, np.ndarray]:
    """Two short, time-shifted signal shapes for the hand-worked dynamic time warping example (Chapter 12)."""
    a = np.array([0.0, 1.0, 3.0, 4.0, 3.0, 1.0, 0.0, 0.0])
    b = np.array([0.0, 0.0, 1.0, 3.0, 4.0, 3.0, 1.0, 0.0])
    return a, b


def text_mini() -> list[str]:
    """Five short documents for the hand-worked TF-IDF example (Chapter 13)."""
    return [
        "the coffee is fresh and the coffee is aromatic",
        "the tea is fresh",
        "the delivery was slow",
        "the coffee delivery was fast",
        "aromatic tea and fresh coffee",
    ]
