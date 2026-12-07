# Paid AI and the $1 / $4 line

## R-31 The default Anthropic model is over your line — **Medium** · owner's choice
- **What could happen:** the default `claude-opus-5-5` costs $4 in / $20 out per million tokens, above your
  $1 / $4 rule. It's only used after your yes for paid AI.
- **Would close it:** a cheaper default (for example `claude-haiku-5-5`, $0.10 / $0.50). Your call.

## R-32 A model with no price card can't be checked — **Low** · leftover
- **What could happen:** switching to an OpenRouter model that has no model card has no known price, so the $1 / $4
  check (added 4 Dec) can't refuse it.

## R-33 The lead AI and heavy jobs skip the paid check — **Medium** · bug
- **What could happen:** a lead AI picked by hand and "heavy" model cards skip the ask-before-paid check
  (F30 leftover, `router.py`).

## Closed
- 4 Dec 2026 (c38ef4d): switching to a known model over $1 / $4 is refused, even after a yes.
