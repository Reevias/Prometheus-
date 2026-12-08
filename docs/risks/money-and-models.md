# Paid AI and the $1 / $4 line

## R-31 The default Anthropic model is over your line — **Medium** · owner's choice
- **What could happen:** the default `claude-opus-5-5` costs $4 in / $20 out per million tokens, above your
  $1 / $4 rule. It's only used after your yes for paid AI.
- **Would close it:** a cheaper default (for example `claude-haiku-5-5`, $0.10 / $0.50). Your call.

## R-32 A model with no price card can't be checked — **Low** · leftover
- **What could happen:** switching to an OpenRouter model that has no model card has no known price, so the $1 / $4
  check (added 4 Dec) can't refuse it.

## R-33 The lead AI and heavy jobs skip the paid check — **Low** (was Medium) · partly fixed 7 Dec
- **What could happen:** a lead AI picked by hand skips the ask-before-paid check (the owner's rule: picking it is the
  yes). Since round 4 (A16) that no longer holds for a lead AI whose price is known to be over $1 in / $4 out (its
  model card, or Anthropic's price list; an unknown Anthropic model counts as the dearest): it waits for a yes.
- **Still open:** a hand-picked paid lead AI with no price known anywhere (an OpenRouter model without a card) still
  counts as a yes. Heavy cards only skip the ask when the owner's Features switch is on and the card is cheap.
- **Checked 8 Dec (reviewer, Q13):** the rest holds; the no-price leftover stays open as the owner's choice ("picking
  it is the yes"). To close it, the owner decides whether a picked model with no known price should ask.

## Closed
- 4 Dec 2026 (c38ef4d): switching to a known model over $1 / $4 is refused, even after a yes.
