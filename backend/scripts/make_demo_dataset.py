"""Generate the synthetic 'messy retail orders' demo dataset (deterministic).

Every problem in it is planted on purpose, to show what the engine detects:
  * currency strings with thousands separators ($1,299.00) and percentages (15%)
  * category variants: 'north', ' North ', 'NORTH', and a typo 'Wets' for 'West'
  * missing-value placeholders: 'N/A', '?', '-', blanks
  * an order-ID column (identifier), a constant column, an all-empty column
  * a few exact duplicate rows
  * a yes/no target (Returned) that depends on rating, delivery time and discount
  * a leakage column (Refund Amount is only non-zero for returned orders)

Usage:  python scripts/make_demo_dataset.py  →  data/samples/retail_orders_messy.csv
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[2] / "data" / "samples" / "retail_orders_messy.csv"
N = 600


def main() -> None:
    rng = np.random.default_rng(42)
    region = rng.choice(["North", "South", "East", "West"], N, p=[0.3, 0.25, 0.25, 0.2])
    category = rng.choice(["Electronics", "Clothing", "Home", "Toys"], N, p=[0.3, 0.3, 0.25, 0.15])
    base_price = {"Electronics": 420, "Clothing": 45, "Home": 120, "Toys": 30}
    price = np.array([max(5, rng.normal(base_price[c], base_price[c] * 0.35)) for c in category]).round(2)
    units = rng.integers(1, 6, N)
    discount = rng.choice([0, 5, 10, 15, 20, 30], N, p=[0.35, 0.2, 0.2, 0.1, 0.1, 0.05])
    delivery = np.clip(rng.normal(4, 1.6, N) + (region == "West") * 1.5, 1, 12).round().astype(int)
    customer = rng.choice(["New", "Returning"], N, p=[0.4, 0.6])
    rating = np.clip(np.round(rng.normal(4.1, 0.9, N) - (delivery > 6) * 1.2), 1, 5).astype(int)
    dates = pd.Timestamp("2025-01-01") + pd.to_timedelta(rng.integers(0, 365, N), unit="D")

    logit = -2.2 + 0.9 * (rating <= 2) + 0.35 * (delivery - 4) + 0.03 * discount + 0.6 * (category == "Clothing")
    returned = rng.random(N) < 1 / (1 + np.exp(-logit))

    df = pd.DataFrame({
        "Order ID": [f"ORD-{i:05d}" for i in range(1, N + 1)],
        "Order Date": dates.strftime("%Y-%m-%d"),
        "Region": region.astype(object),
        "Customer Type": customer,
        "Category": category,
        "Units": units.astype(str).astype(object),
        "Unit Price": [f"${p:,.2f}" for p in price],
        "Discount": [f"{d}%" for d in discount],
        "Delivery Days": delivery.astype(str).astype(object),
        "Rating": rating.astype(str).astype(object),
        "Country": "UK",
        "Gift Note": "",
        "Refund Amount": np.where(returned, (price * units * (1 - discount / 100)).round(2), 0.0),
        "Returned": np.where(returned, "Yes", "No"),
    })

    # --- plant the mess ---------------------------------------------------
    idx = rng.permutation(N)
    variants = {"North": ["north", " North ", "NORTH"], "West": ["Wets"]}
    for i in idx[:40]:
        if df.at[i, "Region"] in variants:
            df.at[i, "Region"] = rng.choice(variants[df.at[i, "Region"]])
    for i in idx[40:55]:
        df.at[i, "Units"] = "N/A"
    for i in idx[55:75]:
        df.at[i, "Delivery Days"] = rng.choice(["?", "-", ""])
    for i in idx[75:95]:
        df.at[i, "Rating"] = ""
    dupes = df.iloc[idx[95:100]]
    df = pd.concat([df, dupes], ignore_index=True)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    print(f"wrote {OUT} ({len(df)} rows, {df.shape[1]} columns, {int(returned.sum())} returned)")


if __name__ == "__main__":
    main()
