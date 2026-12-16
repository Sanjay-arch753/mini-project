# Test Log

| Test # | Input | Expected | Actual (Pass/Fail) | Notes |
|---|---|---|---|---|
| 1 | Sample data; "2 BHK in Velachery under 80 lakhs" | st.json shows locality=Velachery, bhk=2, max_price_lakhs=80; only matching listings shown | TBD | Normal: filters |
| 2 | Sample data; "3 BHK in Adyar, fully furnished, with gym" | Filters: Adyar, 3, Full, ["gym"]; cards all match | TBD | Normal: filters + amenity match |
| 3 | Any filtered result | Each card shows id, locality, bhk, area, furnishing, price, price per sq ft, amenities, verdict; max 20 cards | TBD | Normal: cards |
| 4 | Select a listing that has amenities; Generate description | About 70 words, only listed amenities, numbers only from row, copy button + download work | TBD | Normal: description |
| 5 | Select a listing marked "Above average" or "Below average"; Explain comparison | 2-3 neutral sentences matching verdict direction, no prediction or advice | TBD | Normal: comparison |
| 6 | Select a listing marked "In line with average" (within 5%) | Explanation says "in line with", no above/below wording | TBD | Normal: comparison tolerance |
| 7 | Select a listing with EMPTY amenities; Generate description | Card shows "No amenities listed"; description mentions no amenities | TBD | Edge case: no amenities |
| 8 | "1 BHK in Tambaram under 5 lakhs" | st.info with lowest price in data (from pandas); no further AI call | TBD | Edge case: budget below every listing |
| 9 | Select the single listing in Perungudi on Price comparison tab | Verdict "N/A (only listing in locality)"; AI comparison not called | TBD | Single-listing locality |
| 10 | Force an unlisted amenity (e.g. edit prompt to say "mention swimming pool") on a listing without it | Description rejected, retried once, st.warning names the amenity, no text shown | TBD | Fact check rejection |
| 11 | Upload an empty CSV file | st.error "file is empty" and app stops | TBD | Invalid input |
| 12 | Upload a CSV missing columns (e.g. no price_lakhs) | st.error naming the missing column(s) and app stops | TBD | Invalid input |

## Re-test after prompt change

| Test # | Input | Expected | Actual (Pass/Fail) | Notes |
|---|---|---|---|---|
| R1 | TBD | TBD | TBD | TBD |
| R2 | TBD | TBD | TBD | TBD |
| R3 | TBD | TBD | TBD | TBD |
