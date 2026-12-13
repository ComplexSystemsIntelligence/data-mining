"""datamining – companion package of the open textbook "Data Science – A Tool for Efficiency".

The package generates the data of the two running case studies deterministically (also
without internet access), provides mini datasets for the hand-worked examples, and sets
the figure style of the book.

Example::

    import datamining as dm
    dm.set_style()
    shop = dm.load_shop()          # PannonShop – business running case
    plant = dm.load_plant()        # Pannon Plant – engineering running case
    shop.transactions.head()
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from .mini import (basket_mini, points_mini, quality_mini, regression_mini,
                   text_mini, timeseries_mini)
from .plant import PlantData, generate_plant, generate_shift_log
from .shop import ShopData, generate_shop
from . import prep

__version__ = "2.0.0"
__all__ = ["load_shop", "load_plant", "generate_shop", "generate_plant", "set_style",
           "load_penguins", "quality_mini", "basket_mini", "points_mini",
           "regression_mini", "timeseries_mini", "text_mini", "ShopData", "PlantData", "PALETTE",
           "prep", "shop_clean", "customer_table", "plant_clean", "churn_table", "quality_table"]

#: The colour-blind-safe, validated categorical palette of the book.
PALETTE = ["#2E6DB4", "#C8711E", "#7A4EAB", "#1F9077", "#B23A48", "#6B7785"]
PE_BLUE = "#285780"


@lru_cache(maxsize=4)
def load_shop(seed: int = 2026) -> ShopData:
    """The PannonShop data (cached: generated only once per session)."""
    return generate_shop(seed=seed)


@lru_cache(maxsize=4)
def load_plant(seed: int = 2026) -> PlantData:
    """The Pannon Plant data (cached)."""
    return generate_plant(seed=seed)


@lru_cache(maxsize=2)
def load_shift_log(seed: int = 2026):
    """The shift log of the Pannon Plant (free-text operator entries, Chapter 13)."""
    return generate_shift_log(load_plant(seed), seed=seed)


def set_style() -> None:
    """Setting the matplotlib style of the book (with the IBM Plex Sans font shipped with the package)."""
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for f in (Path(__file__).parent / "fonts").glob("*.otf"):
        try:
            font_manager.fontManager.addfont(str(f))
        except Exception:  # pragma: no cover
            pass
    style = Path(__file__).with_name("pe.mplstyle")
    plt.style.use(str(style))


def load_penguins():
    """The Palmer penguins dataset (Horst et al., 2020; CC0) – a modern alternative to Iris.

    Tries the built-in loader of seaborn first, then the GitHub source of the package.
    """
    import pandas as pd
    try:
        import seaborn as sns
        return sns.load_dataset("penguins")
    except Exception:  # pragma: no cover - depends on the network
        url = ("https://raw.githubusercontent.com/allisonhorst/palmerpenguins/main/"
               "inst/extdata/penguins.csv")
        return pd.read_csv(url)


@lru_cache(maxsize=2)
def shop_clean(seed: int = 2026):
    """The PannonShop invoice lines cleaned in Chapter 3 (without cancellations)."""
    s = load_shop(seed)
    return prep.clean_transactions(s.transactions, s.products)


@lru_cache(maxsize=4)
def customer_table(ref_date: str = "2026-01-01", seed: int = 2026):
    """Customer-level feature table (RFM and purchase structure) up to the given reference date."""
    s = load_shop(seed)
    return prep.customer_features(shop_clean(seed), ref_date, s.products)


@lru_cache(maxsize=2)
def plant_clean(seed: int = 2026):
    """The 10-minute Pannon Plant measurements cleaned in Chapter 3."""
    return prep.clean_plant(load_plant(seed).measurements)


@lru_cache(maxsize=4)
def churn_table(cutoff: str = "2025-07-01", horizon_days: int = 183, seed: int = 2026):
    """Churn prediction table (features from before the cutoff, label from after the cutoff)."""
    s = load_shop(seed)
    return prep.churn_dataset(shop_clean(seed), s.products, cutoff, horizon_days)


@lru_cache(maxsize=2)
def quality_table(seed: int = 2026):
    """Table of the Pannon Plant lab samples and the process variables measured in the hour before sampling."""
    return prep.quality_dataset(plant_clean(seed), load_plant(seed).lab)
