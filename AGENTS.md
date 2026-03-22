# AGENTS.md

## Governing Principle

Agents write this code. Agents read this code. Humans review it.

Write code that is easy to reason about locally:
- a fresh engineer should be able to follow it without guessing
- an agent should be able to modify it without breaking hidden contracts
- a reviewer should see the tradeoffs in the code, not infer them

If two rules conflict, choose:
1. Correctness
2. Clarity
3. Consistency with the surrounding code
4. Brevity

These rules are defaults, not laws. Use judgment.

---

## Naming

Names do most of the explanatory work. Prefer precise names over comments.

```python
# Weak
def process(data, flag=True): ...

# Better
def normalize_transaction_amounts_to_usd(
    transactions: list[Transaction],
    *,
    apply_rounding: bool,
) -> list[Transaction]: ...
```

### Rules

- Functions: verb-first when they do work. `get_`, `list_`, `build_`, `validate_`, `normalize_`
- Classes: noun-first. `PaymentSettler`, `TransactionNormalizer`
- Constants: name the constraint, not the value. `MAX_RETRIES`, `INLINE_FILE_LIMIT_BYTES`
- Avoid vague names in shared code: `process`, `handle`, `manage`, `data`, `result`, `item`
- Short-lived local names are fine when the scope is tiny and obvious
- Common domain abbreviations are allowed when they are standard and clearer than expansion:
  `id`, `url`, `api`, `http`, `ctx`, `db`, `env`
- Avoid obscure abbreviations that force decoding:
  `amt`, `txn`, `resp_obj`, `cfg_map`

### Test names

Test names should state behavior, not implementation.

```python
def test_send_message_rejects_text_over_4096_characters() -> None: ...
```

---

## Type Hints

Type hints are part of the contract.

### Rules

- Fully type all public functions, methods, constants, and dataclass fields
- Type internal helpers unless the helper is trivial and the type is visually obvious
- Prefer concrete, readable types over `Any`
- Use `X | None` instead of `Optional[X]`
- Keep return types honest. Do not annotate a dict-shaped payload as `str`

```python
MAX_RETRIES: int = 3

def settle_payment(
    payment: Payment,
    *,
    dry_run: bool = False,
) -> SettlementResult: ...
```

### Closed sets

Use `Enum` or `Literal` for closed sets.

- Use `Enum` when the values are part of the public model or deserve names
- Use `Literal` for narrow internal string sets

```python
class ParseMode(str, Enum):
    PLAIN = "plain"
    MARKDOWN_V2 = "markdown_v2"
```

---

## Docstrings

Docstrings preserve intent between edits. Write them when a reader would otherwise
have to reconstruct constraints from the body.

Use Google style when you need more than a one-liner.

### When to write them

- No docstring:
  tiny helper, obvious name, obvious body
- One-liner:
  obvious function with one important purpose
- Full docstring:
  public function, non-trivial helper, class, or anything with important constraints,
  side effects, invariants, or failure modes

### Full docstrings should answer

- What must be true before the call?
- What shape comes back?
- What can fail?
- What does this touch or deliberately not touch?

```python
def settle_payment_batch(
    payments: list[Payment],
    *,
    settlement_date: date,
    dry_run: bool = False,
) -> BatchSettlementResult:
    """Settle a batch of validated payments for one settlement date.

    Args:
        payments: Pre-validated payments. Must not be empty.
        settlement_date: Target settlement date. Cannot be in the future.
        dry_run: When true, validate without writing settlement records.

    Returns:
        A batch result with counts, failures, and audit details.

    Raises:
        ValueError: If payments is empty or the settlement date is invalid.
        SettlementConflictError: If any payment is already settled.

    Note:
        Writes only to the settlement log. Does not mutate Payment objects.
    """
```

### Do not write docstrings that

- restate the function name
- repeat types without adding constraints
- mechanically list every argument for trivial functions

---

## Class Docstrings

Classes with real ownership should say what they own.

This is especially useful for:
- services
- orchestrators
- stateful helpers
- adapters around external systems

It is usually not needed for:
- enums
- simple dataclasses
- tiny wrappers with obvious purpose

```python
class PaymentSettlementService:
    """Own the lifecycle of settling validated payments.

    Responsible for:
        - Validating payments before settlement
        - Writing settlement records
        - Returning audit-ready results

    Never:
        - Mutates Payment objects
        - Touches the user data layer
    """
```

---

## Module Headers

Use a module header when the file has meaningful ownership, external dependencies,
or boundaries that are easy to violate.

Recommended for:
- service modules
- integration modules
- tool/adapter modules
- modules with architectural seams

Usually unnecessary for:
- `__init__.py`
- tiny utility files
- very small test modules

Keep headers short.

```python
"""
payment_settlement.py

Purpose:
    Settle validated payments and write an audit trail.

Depends on:
    - models.Payment
    - models.SettlementResult
    - services.settlement_log

Do not import from:
    - api layer
    - user data layer
"""
```

---

## Logic Style

### Prefer flat code

Guard clauses are easier to scan than nested branches.

```python
def validate_payment(payment: Payment) -> bool:
    if payment.amount <= 0:
        return False
    if payment.currency not in SUPPORTED_CURRENCIES:
        return False
    return True
```

Avoid one-line guard clauses when they hurt readability.

### Use LBYL or EAFP deliberately

Python supports both styles. Use the one that makes the control flow clearest.

- Prefer LBYL when the condition is cheap and expected
- Prefer EAFP when the operation is naturally exception-shaped
- Never use broad exceptions to hide ordinary bugs

```python
# Fine: expected membership check
if key in mapping:
    use(mapping[key])

# Also fine: narrow exception around a real boundary
try:
    return payload["id"]
except KeyError as exc:
    raise ValueError("payload is missing required key 'id'") from exc
```

### Exception handling

- Never use bare `except:`
- Catch the narrowest useful exception type
- Convert external/library errors into actionable domain errors at boundaries
- Never silently swallow exceptions

### Entry points should read like stories

Top-level functions should show the system in order.

```python
def run_end_of_day_settlement() -> None:
    unsettled_transactions = fetch_unsettled_transactions()
    validated_transactions = validate_all(unsettled_transactions)
    settled_transactions = settle_in_batches(validated_transactions)
    notify_finance_team(settled_transactions)
```

---

## Function Design

### Defaults

Functions should usually do one thing well.

- Small is good
- Cohesive is better than artificially tiny
- Split functions when the split improves naming, testing, or reuse
- Do not split just to satisfy a line count

### Mutation

- Avoid mutating inputs unless the name makes that explicit
- Prefer returning new values over hidden in-place updates
- If mutation is required, document it

### Side effects

Document side effects when they are not obvious from the name or call site.

Examples:
- writes to disk
- network calls
- database writes
- global state changes

---

## Arguments

Use keyword-only arguments when they improve readability or protect against
misordered calls.

Strongly prefer keyword-only arguments when:
- the function has 3 or more semantically important parameters
- several parameters share the same type
- the function accepts flags or tuning knobs

```python
def fetch_payments(
    account_id: str,
    *,
    start_date: date,
    end_date: date,
    include_pending: bool,
) -> list[Payment]: ...

fetch_payments(
    account_id,
    start_date=start,
    end_date=end,
    include_pending=True,
)
```

Do not force keyword-only arguments on tiny obvious helpers just for ceremony.

---

## Default Values

Defaults are good when they are stable, safe, and unsurprising.

Use a default when:
- it is the normal case
- it reduces noise without hiding intent
- changing it would rarely be necessary

Avoid a default when:
- it materially changes behavior
- the right value depends on context
- an explicit choice prevents bugs

```python
# Good: stable and conventional
def read_json(path: Path, *, encoding: str = "utf-8") -> dict[str, Any]: ...

# Better explicit
def reconcile_account(
    account_id: str,
    *,
    start_date: date,
    end_date: date,
) -> ReconciliationResult: ...
```

---

## Casts And Runtime Checks

`cast()` only changes the type checker view. It does not make values safe.

- Assert or validate before casting when crossing trust boundaries
- Avoid defensive `assert` noise when the type is already guaranteed locally

```python
assert isinstance(document, MutableMapping)
typed_document = cast(dict[str, Any], document)
```

---

## Performance

### Magic methods must stay cheap

If a class implements container-like magic methods, they should be O(1) unless
the type explicitly documents otherwise.

### Avoid expensive import-time side effects

Import time should stay light.

Avoid:
- network calls
- file I/O
- environment validation that breaks unrelated imports
- heavy computation

Acceptable:
- constant definitions
- logger creation
- lightweight registration
- cached lazy loaders

```python
from functools import cache

@cache
def get_config_path() -> Path:
    return Path("config/settings.yaml")
```

---

## Constants

Comment non-obvious constants, especially when they encode external constraints.

```python
# Telegram's documented limit for bot-side file downloads.
TELEGRAM_DOWNLOAD_LIMIT_BYTES: int = 20_000_000
```

Do not comment obvious constants just to satisfy the rule.

---

## What Agents Must Not Produce

- Bare `except:`
- Silent `pass` on exceptions
- Boilerplate comments that restate the code
- Fake abstraction layers with one caller and no real boundary
- Import-time network calls
- Hidden mutation of inputs
- Type annotations that lie about the real shape
- Copy-pasted docstrings that do not describe constraints
- Generic names in shared code when a specific name is available
- Style-only refactors that make the code longer without making it clearer

---

## Review Standard

Before finishing, ask:

- Can a fresh engineer explain this module after one read?
- Are inputs, outputs, and side effects obvious?
- Are names doing real work?
- Is the error behavior actionable?
- Does the code follow Python conventions, not just house style?

If not, keep editing.
