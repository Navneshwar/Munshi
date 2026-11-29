# Parser and text normalization

## 1. Purpose

The parser maps a normalized shop-owner utterance to a structured intent and entities. The default parser is deterministic, local code and requires no API key.

## 2. Normalization (`api/app/normalise.py`)

Processing includes:

1. Replace known Tamil-script words/phrases with project-defined Tanglish/English forms using the longest matching mapping first.
2. Transliterate remaining Tamil-script runs into Latin characters.
3. Convert recognized Tamil and English number words into digits.
4. Convert fractions: `kaal` → `1/4`, `arai` → `1/2`, `mukkal` → `3/4`.
5. Extract a size and canonicalize units such as `inches` → `inch`, `litre/liter` → `L`.
6. Identify `from` and `to` locations using location markers and known aliases.
7. Build sound skeletons for Tanglish words to tolerate spelling variation.

The explicit Tamil vocabulary includes common action words, number/fraction words, locations, units and product loanwords. Unlisted Tamil-script words use the fallback transliterator; that fallback is not a general-purpose Tamil linguistic model.

## 3. Rule parser (`api/app/parser_rules.py`)

The parser uses regex/keyword rules plus sound-trigger matching. Its intent precedence is implemented in `_intent()`; it is not an unconstrained natural-language model.

Intent values:

- `refused`
- `move`
- `shortage`
- `ask_stock`
- `briefing`
- `send_order`
- `add_item`
- `yes`
- `no`
- `forget`
- `unknown`

The `no` intent is only accepted as a proposal rejection when a proposal is pending. A refusal is distinguished by the combination of a negative marker (`illa` / `illai`) and a request verb such as `kettaar`, `kettaanga`, `kekkuraanga` or `asked`.

The parser extracts:

- `item`
- `size`
- `qty`
- `from`
- `to`
- `customer`
- `supplier`

The returned dictionary uses `None` for values that were not identified. It should not invent a missing quantity, customer, supplier or size.

## 4. Intent matching rules

The source contains keyword patterns for movements, shortages, stock questions, briefings and add-item requests, plus separate yes/no/forget/send/refusal handling. Sound triggers are used for selected words whose Tanglish spelling commonly varies.

The exact current rules are in `api/app/parser_rules.py`; update this document if those rules change.

## 5. Example

Input:

```text
Godown-la irundhu anju box anchor bolt 10 mm showcase-ku eduthutu vaa
```

Illustrative normalized fields:

```json
{
  "intent": "move",
  "item": "anchor bolt",
  "size": "10 mm",
  "qty": 5,
  "from": "godown",
  "to": "showcase",
  "customer": null,
  "supplier": null
}
```

The parser returns structured data; it does not itself write stock. `actions.py` resolves the item and creates a proposal for owner confirmation.

## 6. Optional LLM fallback

`api/app/actions.py::parse()` calls the rule parser first. Only an `unknown` intent can trigger `api/app/parser_llm.py`, and only if a provider is available.

Provider precedence:

1. Groq when `GROQ_API_KEY` is configured.
2. OpenAI when `OPENAI_API_KEY` is configured and Groq is not.
3. Ollama local model when no cloud key is configured and the model is ready.

The model output is cleaned: intent must be allowed, `no` is rejected when no operation is pending, quantity must be a positive integer, locations must be one of the supported values, and customer/supplier must match known names.

If the optional call fails or returns invalid data, the rule parser's result is retained.

## 7. Parser tests

Relevant coverage includes:

- `api/tests/test_parser.py`
- `api/tests/test_rules.py`
- `api/tests/test_tamil_script.py`
- `api/tests/sentences.csv`
- `api/tests/variants.csv`

The CSV fixtures include Tanglish and Tamil-script utterances. Test coverage is not a claim of field accuracy; any accuracy percentage must be tied to a documented evaluation set and method.
