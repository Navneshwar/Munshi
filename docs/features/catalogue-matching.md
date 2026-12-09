# Catalogue matching

## 1. Purpose

Catalogue matching resolves the item phrase extracted by the parser against the current shop's `items` and `item_aliases` records.

## 2. Implementation

Source: `api/app/matcher.py`.

- Uses RapidFuzz token-set similarity.
- Scores both ordinary text and sound-normalized forms.
- Uses item names and stored aliases as candidate strings.
- Filters candidates to the exact normalized size when a size was spoken.
- Treats an exact single name/alias match as an automatic match.

## 3. Current thresholds

| Rule | Current value | Behaviour |
|---|---:|---|
| Automatic match | Score ≥ 85 and at least 10 points above second place | Select item |
| Minimum candidate score | 60 | Below this, return no match |
| Ambiguous shortlist | Top 3 | Ask the owner “Edhu?” |
| Optional LLM shortlist | Up to 10 items with score ≥ 40 | LLM may choose only from these candidates |

The optional LLM choice is not accepted merely because the model picked an item. `actions._told_apart()` checks whether the owner's words contain a distinguishing word/model code/size that separates the picked item from nearby alternatives.

## 4. Safety rules

- A spoken size restricts matching to items with that exact size.
- The matcher must not silently change 3/4 inch to 1 inch, or choose A38 over A42 without distinguishing evidence.
- Short words are not aggressively sound-normalized because terms such as “belt”, “bolt” and “blade” can collapse to similar sound skeletons.
- If the result remains ambiguous, the UI displays candidate buttons.
- If no catalogue item is suitable, the owner can request a new item. The backend returns an `add_item` proposal and creates the catalogue record only after explicit confirmation.

## 5. Alias learning

After the owner selects an item from an “Edhu?” candidate list, `actions._learn_alias()` may save a short phrase as an `ItemAlias`. It excludes phrases containing an explicit size, long sentences, plain catalogue-name words and aliases that already exist. This avoids learning overly broad terms that could silently select the wrong variant.

## 6. Example

“Fan belt evlo irukku?” is ambiguous when the catalogue contains Fan belt A38 and Fan belt A42. Munshi asks which one. “Fan belt A38” provides distinguishing evidence.

## 7. Tests

- `api/tests/test_nbest_and_shortlist.py`
- `api/tests/test_nice_to_have.py`
- `api/tests/test_tamil_script.py`
