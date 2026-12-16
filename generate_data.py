# Creates data/property_listings.csv with synthetic listings (fixed seed)
import csv
import os
import random

random.seed(42)

AMENITIES = ["parking", "lift", "gym", "swimming pool", "security",
             "power backup", "garden", "clubhouse"]
# locality: (price per sq ft, number of listings)
LOCALITIES = {
    "Tambaram": (4600, 16),
    "Sholinganallur": (5800, 18),
    "Velachery": (7200, 20),
    "Anna Nagar": (12500, 18),
    "Adyar": (14500, 16),
    "T Nagar": (16500, 14),
    "Perungudi": (8200, 1),      # exactly one listing
}
AREA_RANGE = {1: (450, 700), 2: (800, 1200), 3: (1200, 1800), 4: (1800, 2800)}
BHK_WEIGHTS = [2, 5, 4, 1]
FURN_FACTOR = {"Unfurnished": 0.97, "Semi": 1.0, "Full": 1.06}

rows = []
for loc, (ppsf, n) in LOCALITIES.items():
    for _ in range(n):
        bhk = random.choices([1, 2, 3, 4], weights=BHK_WEIGHTS)[0]
        lo, hi = AREA_RANGE[bhk]
        area = round(random.randint(lo, hi) / 10) * 10
        furn = random.choice(["Unfurnished", "Semi", "Full"])
        price = area * ppsf * FURN_FACTOR[furn] * random.uniform(0.88, 1.12) / 100000
        amen = ";".join(random.sample(AMENITIES, k=random.randint(1, 5)))
        rows.append({"locality": loc, "bhk": bhk, "area_sqft": area,
                     "price_lakhs": round(price, 2), "furnishing": furn,
                     "amenities": amen})

random.shuffle(rows)
# Make 8 listings have no amenities (at least 5 required)
for i in random.sample(range(len(rows)), 8):
    rows[i]["amenities"] = ""
for n, r in enumerate(rows, 1):
    r["listing_id"] = f"L{n:04d}"

cols = ["listing_id", "locality", "bhk", "area_sqft", "price_lakhs", "furnishing", "amenities"]
os.makedirs("data", exist_ok=True)
with open("data/property_listings.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    w.writerows(rows)
print(f"Wrote {len(rows)} rows to data/property_listings.csv")
