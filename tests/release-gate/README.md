# Release-gate cases

One file per case. Each declares a `stages:` block, whether it must be **rejected** or
**accepted**, and why. `tools/test_negative.py` runs them.

The release decision is the one guarantee this system makes unconditionally (ADR-0005), so
it is the one guarantee that gets tested from both directions:

- **`reject-*`** — a configuration that would remove the human decision to ship. Each must be
  refused by **both** `config/config.schema.json` *and* the independent check in
  `tools/validate.py`. Requiring both is the point: a permissive edit to either one alone
  cannot open the hole.
- **`accept-*`** — a configuration that must keep working. Without these the suite could pass
  by rejecting everything, which would prove the gate is unusable rather than sound.

Case files use placeholder repository identity. These are not fixtures of a real project and
`tools/check_identity.py` holds them to the same rule as the core.
