# Real Estate Listing Assistant - Streamlit + Pandas + Groq
import json
import os
import re

import pandas as pd
import streamlit as st
from groq import Groq

# ----------------------------- CONSTANTS -----------------------------
REQUIRED_COLUMNS = ["listing_id", "locality", "bhk", "area_sqft",
                    "price_lakhs", "furnishing", "amenities"]
MODEL = "openai/gpt-oss-20b"
TOLERANCE_PCT = 5          # +/- % band around locality average
SAMPLE_PATH = "data/property_listings.csv"
MAX_CARDS = 20
FURNISHING_VALUES = ["Unfurnished", "Semi", "Full"]
FILTER_KEYS = ["locality", "bhk", "max_price_lakhs", "min_area_sqft",
               "furnishing", "amenities"]
SINGLE_VERDICT = "N/A (only listing in locality)"

# Words that must never appear in AI text (future prices, advice, discrimination)
BANNED_WORDS = [
    "appreciation", "appreciate", "returns", "return on investment",
    "investment", "invest", "investor", "future", "growth", "guaranteed",
    "resale value", "profit", "upcoming", "booming", "ideal for",
    "perfect for", "suited for", "community", "bachelors", "families only",
    "caste", "religion", "buy", "recommend", "predict",
]

# Placeholders like <<BUYER_TEXT>> are swapped with str.replace (JSON braces stay safe)
FILTER_PROMPT = """You convert a home buyer's sentence into search filters.
Buyer sentence: <<BUYER_TEXT>>
Allowed localities: <<LOCALITIES>>
Allowed furnishing values: Unfurnished, Semi, Full
Allowed JSON keys: locality, bhk, max_price_lakhs, min_area_sqft, furnishing, amenities

Rules:
- Reply with ONE raw JSON object only. No markdown, no code fences, no explanation.
- Use exactly the allowed keys and no other keys.
- locality: copy exactly one of the allowed localities, otherwise null.
- bhk: integer 1 to 4, otherwise null.
- max_price_lakhs and min_area_sqft: numbers, otherwise null. Prices are in lakhs (1 crore = 100 lakhs).
- furnishing: one of the allowed values ("semi furnished" -> "Semi", "fully furnished" -> "Full"), otherwise null.
- amenities: list of short lowercase amenity names the buyer asked for (e.g. ["parking"]), otherwise null.
- Use null for anything the buyer did not mention. Never invent values."""

DESCRIPTION_PROMPT = """Write a property listing description of about 70 words.
Listing data (JSON): <<ROW_JSON>>

Rules:
- Use ONLY facts present in the listing data above.
- Mention only amenities that appear in the "amenities" list. If the list is empty, do not mention amenities at all.
- Do not use any number other than the values in the data (listing_id, bhk, area_sqft, price_lakhs).
- Do not mention future prices, appreciation, returns, investment, growth, or any type of buyer or community.
- Plain text, one paragraph, no markdown, no headings, no quotes."""

COMPARE_PROMPT = """Explain in 2 to 3 short, neutral sentences how a listing's price per sq ft compares with its locality average.
Facts (JSON): <<FACTS_JSON>>

Rules:
- The "verdict" is final. Do not recalculate it or disagree with it.
- Use only the numbers given in the facts.
- If verdict is "Above average" use the word "above"; if "Below average" use the word "below".
  If verdict is "In line with average" say "in line with" and do not use the words above, below, higher or lower.
- No future price predictions, no advice to buy or not buy, no investment language.
- Plain text only."""

# ----------------------------- HELPERS -----------------------------
def get_api_key():
    key = None
    try:
        key = st.secrets.get("GROQ_API_KEY")
    except Exception:
        key = None
    return key or os.getenv("GROQ_API_KEY")


def split_amenities(value, lower=False):
    """Split 'a;b;c' into a clean list. Empty / NaN -> []."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    parts = [p.strip() for p in str(value).split(";") if p.strip()]
    return [p.lower() for p in parts] if lower else parts


def fmt(x):
    """Show whole numbers without decimals."""
    x = float(x)
    return int(x) if x.is_integer() else round(x, 2)


def call_groq(prompt):
    """Single Groq call. Returns text or None (warning shown on failure)."""
    try:
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=2000,
        )
        text = resp.choices[0].message.content
    except Exception as e:
        st.warning(f"Groq API error: {e}")
        return None
    if not text or not text.strip():
        st.warning("The AI returned an empty response.")
        return None
    return text.strip()


def parse_json_text(text):
    """Strip code fences, parse JSON safely. Returns dict or None."""
    cleaned = re.sub(r"```(?:json)?", "", text, flags=re.I).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        obj = json.loads(cleaned[start:end + 1])
    except (json.JSONDecodeError, ValueError):
        return None
    return obj if isinstance(obj, dict) else None


def to_number(v):
    """Return float for int/float/numeric string, else None (bool rejected)."""
    if isinstance(v, bool) or v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# ----------------------------- DATA LOADING -----------------------------
def load_and_validate():
    uploaded = st.file_uploader("Upload property_listings.csv", type=["csv"])
    use_sample = st.checkbox("Use sample data")
    if uploaded is not None:
        source = uploaded
    elif use_sample:
        if not os.path.exists(SAMPLE_PATH):
            st.error(f"{SAMPLE_PATH} not found. Run `python generate_data.py` first.")
            st.stop()
        source = SAMPLE_PATH
    else:
        st.info("Upload a CSV or tick 'Use sample data' to begin.")
        st.stop()

    try:
        raw = pd.read_csv(source)
    except pd.errors.EmptyDataError:
        st.error("The file is empty.")
        st.stop()
    except Exception as e:
        st.error(f"Could not read the file as CSV: {e}")
        st.stop()

    if raw.empty:
        st.error("The file has no data rows.")
        st.stop()

    raw.columns = [str(c).strip() for c in raw.columns]
    missing = [c for c in REQUIRED_COLUMNS if c not in raw.columns]
    if missing:
        st.error(f"Missing required column(s): {', '.join(missing)}")
        st.stop()

    df = raw[REQUIRED_COLUMNS].copy()
    st.subheader("Data preview")
    st.dataframe(df, height=250, use_container_width=True)

    # Clean text columns
    df["listing_id"] = df["listing_id"].where(df["listing_id"].notna(), "").astype(str).str.strip()
    df["locality"] = df["locality"].where(df["locality"].notna(), "").astype(str).str.strip()
    df["amenities"] = df["amenities"].where(df["amenities"].notna(), "").astype(str)
    df["furnishing"] = df["furnishing"].where(df["furnishing"].notna(), "").astype(str).str.strip()
    fmap = {v.lower(): v for v in FURNISHING_VALUES}
    df["furnishing"] = df["furnishing"].map(lambda v: fmap.get(v.lower(), v))

    # Coerce numerics, find invalid rows
    for col in ["bhk", "area_sqft", "price_lakhs"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    bad = (
        (df["listing_id"] == "") | (df["locality"] == "")
        | ~df["bhk"].isin([1, 2, 3, 4])
        | df["area_sqft"].isna() | (df["area_sqft"] <= 0)
        | df["price_lakhs"].isna() | (df["price_lakhs"] <= 0)
    )
    n_bad = int(bad.sum())
    if n_bad:
        st.warning(f"{n_bad} of {len(df)} rows were dropped (missing id/locality or invalid bhk, area_sqft, price_lakhs).")
        with st.expander("Show dropped rows"):
            st.dataframe(raw.loc[bad[bad].index])
    df = df[~bad].copy()
    if df.empty:
        st.error("No valid rows left after validation.")
        st.stop()
    df["bhk"] = df["bhk"].astype(int)

    dups = df.loc[df["listing_id"].duplicated(keep=False), "listing_id"].unique()
    if len(dups):
        st.warning(f"Duplicate listing_id values found: {', '.join(map(str, dups[:15]))}")
    odd_furn = int((~df["furnishing"].isin(FURNISHING_VALUES)).sum())
    if odd_furn:
        st.warning(f"{odd_furn} rows have furnishing values outside {FURNISHING_VALUES}.")

    return df.reset_index(drop=True)


# ----------------------------- PANDAS METRICS -----------------------------
def verdict_for(row):
    if row["locality_listing_count"] == 1:
        return SINGLE_VERDICT
    if pd.isna(row["diff_pct"]):
        return "N/A (price per sq ft unavailable)"
    if row["diff_pct"] > TOLERANCE_PCT:
        return "Above average"
    if row["diff_pct"] < -TOLERANCE_PCT:
        return "Below average"
    return "In line with average"


def add_metrics(df):
    area = df["area_sqft"].where(df["area_sqft"] > 0)          # NaN if 0 / missing
    df["price_per_sqft"] = (df["price_lakhs"] * 100000 / area).round(0)
    grp = df.groupby("locality")
    df["locality_avg_ppsf"] = grp["price_per_sqft"].transform("mean")   # full dataset
    df["locality_listing_count"] = grp["listing_id"].transform("count")
    df["diff_pct"] = (df["price_per_sqft"] - df["locality_avg_ppsf"]) / df["locality_avg_ppsf"] * 100
    df["verdict"] = df.apply(verdict_for, axis=1)
    df["amenity_list"] = df["amenities"].apply(lambda s: split_amenities(s, lower=True))
    return df


def verdict_text(r):
    if r["verdict"].startswith("N/A"):
        return r["verdict"]
    return f"{r['verdict']} ({r['diff_pct']:+.1f}% vs locality avg ₹{r['locality_avg_ppsf']:,.0f}/sq ft)"


# ----------------------------- FILTERS -----------------------------
def clean_filters(raw, df, vocab):
    """Validate AI JSON: drop unknown keys, check types, reject values not in data."""
    out = {k: None for k in FILTER_KEYS}
    loc_map = {l.lower(): l for l in df["locality"].unique()}

    loc = raw.get("locality")
    if loc is not None:
        if isinstance(loc, str) and loc.strip().lower() in loc_map:
            out["locality"] = loc_map[loc.strip().lower()]
        else:
            st.warning(f"Rejected locality '{loc}': not found in the data.")

    bhk = to_number(raw.get("bhk"))
    if raw.get("bhk") is not None:
        if bhk is not None and bhk.is_integer() and 1 <= bhk <= 4:
            out["bhk"] = int(bhk)
        else:
            st.warning(f"Rejected bhk '{raw.get('bhk')}': must be 1 to 4.")

    for key in ["max_price_lakhs", "min_area_sqft"]:
        v = to_number(raw.get(key))
        if raw.get(key) is not None:
            if v is not None and v > 0:
                out[key] = v
            else:
                st.warning(f"Rejected {key} '{raw.get(key)}': must be a positive number.")

    furn = raw.get("furnishing")
    if furn is not None:
        match = [f for f in FURNISHING_VALUES if isinstance(furn, str) and f.lower() == furn.strip().lower()]
        if match:
            out["furnishing"] = match[0]
        else:
            st.warning(f"Rejected furnishing '{furn}': allowed values are {FURNISHING_VALUES}.")

    am = raw.get("amenities")
    if am is not None:
        if isinstance(am, str):
            am = [am]
        if isinstance(am, list):
            good = []
            for a in am:
                a_clean = str(a).strip().lower()
                if a_clean in vocab:
                    good.append(a_clean)
                elif a_clean:
                    st.warning(f"Rejected amenity '{a}': not found in the data.")
            out["amenities"] = good or None
        else:
            st.warning("Rejected amenities: expected a list.")
    return out


def apply_filters(df, f):
    mask = pd.Series(True, index=df.index)
    if f.get("locality"):
        mask &= df["locality"] == f["locality"]
    if f.get("bhk"):
        mask &= df["bhk"] == f["bhk"]
    if f.get("max_price_lakhs"):
        mask &= df["price_lakhs"] <= f["max_price_lakhs"]
    if f.get("min_area_sqft"):
        mask &= df["area_sqft"] >= f["min_area_sqft"]
    if f.get("furnishing"):
        mask &= df["furnishing"] == f["furnishing"]
    if f.get("amenities"):
        req = [a.lower() for a in f["amenities"]]
        mask &= df["amenity_list"].apply(lambda lst: all(a in lst for a in req))
    return df[mask]


# ----------------------------- FACT CHECKS -----------------------------
NUM_RE = r"\d+(?:,\d{3})*(?:\.\d+)?"


def check_description(text, row, vocab):
    """Return list of issues (empty list = accepted)."""
    issues, low = [], text.lower()
    own = set(row["amenity_list"])

    # a) amenities from the dataset that this listing does not have
    for a in sorted(vocab - own):
        if re.search(rf"\b{re.escape(a)}\b", low):
            issues.append(f"unlisted amenity: '{a}'")
    if not own and re.search(r"\bamenit", low):
        issues.append("mentions amenities but this listing has none")

    # b) numbers not derivable from the row
    id_digits = re.sub(r"\D", "", row["listing_id"])
    allowed = [float(row["bhk"]), float(row["area_sqft"]), float(row["price_lakhs"]),
               float(row["price_per_sqft"])]
    if id_digits:
        allowed.append(float(int(id_digits)))
    for m in re.findall(NUM_RE, text):
        val = float(m.replace(",", ""))
        if not any(abs(val - a) < 0.011 for a in allowed):
            issues.append(f"number not in listing data: '{m}'")

    # c) banned words
    for w in BANNED_WORDS:
        if re.search(rf"\b{re.escape(w)}\b", low):
            issues.append(f"banned word: '{w}'")
    return list(dict.fromkeys(issues))


ABOVE_RE = r"\b(above|higher|more expensive|exceeds?)\b"
BELOW_RE = r"\b(below|lower|cheaper|less expensive)\b"
INLINE_RE = r"\b(in line|within|close to|similar|comparable|near)\b"


def check_comparison(text, verdict):
    issues, low = [], text.lower()
    has_above = bool(re.search(ABOVE_RE, low))
    has_below = bool(re.search(BELOW_RE, low))
    has_inline = bool(re.search(INLINE_RE, low))
    if verdict == "Above average":
        if not has_above:
            issues.append("text does not say the price is above average")
        if has_below:
            issues.append("text contains 'below/lower' wording that contradicts the verdict")
    elif verdict == "Below average":
        if not has_below:
            issues.append("text does not say the price is below average")
        if has_above:
            issues.append("text contains 'above/higher' wording that contradicts the verdict")
    else:  # In line
        if not has_inline:
            issues.append("text does not say the price is in line with average")
        if has_above or has_below:
            issues.append("text uses above/below wording that contradicts 'in line'")
    for w in BANNED_WORDS:
        if re.search(rf"\b{re.escape(w)}\b", low):
            issues.append(f"banned word: '{w}'")
    return list(dict.fromkeys(issues))


def generate_checked(prompt, checker):
    """Call AI, run checker, retry ONCE. Returns (text or None, issues_per_attempt)."""
    all_issues = []
    for _ in range(2):
        text = call_groq(prompt)
        if text is None:
            return None, all_issues or [["no usable response from the API"]]
        text = text.replace("**", "").strip().strip('"').strip()
        issues = checker(text)
        if not issues:
            return text, []
        all_issues.append(issues)
    return None, all_issues


def show_rejection(all_issues):
    lines = []
    for i, issues in enumerate(all_issues, 1):
        lines.append(f"Attempt {i}: " + "; ".join(issues))
    st.warning("AI text rejected by fact check, nothing shown.\n\n" + "\n\n".join(lines))


# ----------------------------- APP -----------------------------
st.set_page_config(page_title="Real Estate Listing Assistant", layout="wide")
st.title("🏠 Real Estate Listing Assistant")

api_key = get_api_key()
if not api_key:
    st.error("GROQ_API_KEY not found. Add it to .streamlit/secrets.toml or set it as an environment variable.")
    st.stop()
try:
    client = Groq(api_key=api_key)
except Exception as e:
    st.error(f"Could not create Groq client: {e}")
    st.stop()

df = add_metrics(load_and_validate())
vocab = {a for lst in df["amenity_list"] for a in lst}

st.subheader("Locality summary")
summary = (df.groupby("locality")
           .agg(listing_count=("listing_id", "count"),
                avg_price_per_sqft=("price_per_sqft", "mean"),
                avg_price_lakhs=("price_lakhs", "mean"))
           .round(1).reset_index())
st.dataframe(summary, use_container_width=True, hide_index=True)

st.session_state.setdefault("descriptions", {})
st.session_state.setdefault("comparisons", {})

tab1, tab2, tab3 = st.tabs(["Find listings", "Description generator", "Price comparison"])

# ---------- Tab 1: buyer sentence -> filters -> cards ----------
with tab1:
    buyer_text = st.text_input(
        "Describe what you want",
        placeholder="2 BHK in Velachery under 80 lakhs, semi furnished, with parking")
    if st.button("Find listings"):
        if not buyer_text.strip():
            st.warning("Please type what you are looking for.")
        else:
            # Only the sentence + allowed values go to the AI, never listing rows
            prompt = (FILTER_PROMPT
                      .replace("<<BUYER_TEXT>>", buyer_text.strip())
                      .replace("<<LOCALITIES>>", json.dumps(sorted(df["locality"].unique().tolist()))))
            text = call_groq(prompt)
            st.session_state["filters"] = None
            if text is not None:
                parsed = parse_json_text(text)
                if parsed is None:
                    st.warning("The AI did not return valid JSON, so no filters were applied.")
                else:
                    st.session_state["filters"] = clean_filters(parsed, df, vocab)

    filters = st.session_state.get("filters")
    active = bool(filters) and any(v is not None for v in filters.values())
    if filters:
        st.caption("Filters applied (validated in Python):")
        st.json(filters)
    result = apply_filters(df, filters) if active else df

    if result.empty:
        st.info(f"No listings match these filters. The lowest price in the data is "
                f"{fmt(df['price_lakhs'].min())} lakhs.")
    else:
        st.write(f"**{len(result)}** listing(s) shown" + ("" if active else " (no filters applied)"))
        for _, r in result.head(MAX_CARDS).iterrows():
            with st.container(border=True):
                st.markdown(f"**{r['listing_id']}** · {r['locality']}")
                st.write(f"{r['bhk']} BHK · {fmt(r['area_sqft'])} sq ft · {r['furnishing']}")
                st.write(f"Price: {fmt(r['price_lakhs'])} lakhs · ₹{r['price_per_sqft']:,.0f} per sq ft")
                am = split_amenities(r["amenities"])
                st.write("Amenities: " + ("; ".join(am) if am else "No amenities listed"))
                st.write("Verdict: " + verdict_text(r))
        if len(result) > MAX_CARDS:
            st.caption(f"Showing the first {MAX_CARDS} of {len(result)} matches. Narrow your search to see others.")

# ---------- Tab 2: description generator ----------
with tab2:
    if result.empty:
        st.info("No listings to describe. Adjust your search in 'Find listings'.")
    else:
        idx = st.selectbox(
            "Choose a listing", list(result.index), key="desc_sel",
            format_func=lambda i: f"{df.at[i, 'listing_id']} · {df.at[i, 'bhk']} BHK · {df.at[i, 'locality']}")
        row = df.loc[idx]
        if st.button("Generate description"):
            # Send ONLY this listing's row values
            facts = {
                "listing_id": row["listing_id"], "locality": row["locality"],
                "bhk": int(row["bhk"]), "area_sqft": fmt(row["area_sqft"]),
                "price_lakhs": fmt(row["price_lakhs"]), "furnishing": row["furnishing"],
                "amenities": split_amenities(row["amenities"]),
            }
            prompt = DESCRIPTION_PROMPT.replace("<<ROW_JSON>>", json.dumps(facts))
            text, issues = generate_checked(prompt, lambda t: check_description(t, row, vocab))
            key = f"{row['listing_id']}|{idx}"
            if text is None:
                st.session_state["descriptions"].pop(key, None)
                show_rejection(issues)
            else:
                st.session_state["descriptions"][key] = text
        saved = st.session_state["descriptions"].get(f"{row['listing_id']}|{idx}")
        if saved:
            wc = len(saved.split())
            if not 55 <= wc <= 85:
                st.warning(f"Word count is {wc} (target about 70, accepted range 55 to 85).")
            st.code(saved, language=None)
            st.download_button("Download as .txt", saved,
                               file_name=f"{row['listing_id']}_description.txt", mime="text/plain")

# ---------- Tab 3: price comparison ----------
with tab3:
    if result.empty:
        st.info("No listings to compare. Adjust your search in 'Find listings'.")
    else:
        idx3 = st.selectbox(
            "Choose a listing", list(result.index), key="cmp_sel",
            format_func=lambda i: f"{df.at[i, 'listing_id']} · {df.at[i, 'bhk']} BHK · {df.at[i, 'locality']}")
        r3 = df.loc[idx3]
        c1, c2, c3 = st.columns(3)
        c1.metric("Price per sq ft", f"₹{r3['price_per_sqft']:,.0f}")
        c2.metric("Locality average", f"₹{r3['locality_avg_ppsf']:,.0f}")
        c3.metric("Difference", f"{r3['diff_pct']:+.1f}%")
        st.write("**Verdict (from pandas):** " + r3["verdict"])
        if r3["verdict"].startswith("N/A"):
            st.info("No AI comparison for this listing: " + r3["verdict"])
        elif st.button("Explain comparison"):
            facts = {
                "listing_id": r3["listing_id"], "locality": r3["locality"],
                "price_per_sqft": int(r3["price_per_sqft"]),
                "locality_avg_ppsf": int(round(r3["locality_avg_ppsf"])),
                "diff_pct": round(float(r3["diff_pct"]), 1),
                "verdict": r3["verdict"],
                "locality_listing_count": int(r3["locality_listing_count"]),
            }
            prompt = COMPARE_PROMPT.replace("<<FACTS_JSON>>", json.dumps(facts))
            text, issues = generate_checked(prompt, lambda t: check_comparison(t, r3["verdict"]))
            key = f"{r3['listing_id']}|{idx3}"
            if text is None:
                st.session_state["comparisons"].pop(key, None)
                show_rejection(issues)
            else:
                st.session_state["comparisons"][key] = text
        saved3 = st.session_state["comparisons"].get(f"{r3['listing_id']}|{idx3}")
        if saved3 and not r3["verdict"].startswith("N/A"):
            st.write(saved3)

st.divider()
st.caption("**Responsible AI note:** Filters, prices and comparisons come only from pandas. "
           "AI writes text only and may use only facts in the listing row. Review all AI output before use. "
           "No claims about future price growth or returns. Use synthetic data only.")
