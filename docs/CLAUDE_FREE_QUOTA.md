# Claude Free: observed remaining allowance

Implemented 2026-11-15 as an experimental local observer. It is not an official
Claude quota API, nor an invented fixed message budget.

Claude's official Free policy describes a five-hour session reset with variable
capacity. The Free desktop account inspected during research had no Usage page.
Its authenticated `/usage` response can contain no windows. A useful alternative
exists in ordinary message responses: `message_limit.windows` can report `5h` and
`7d` utilization fractions and reset timestamps, including on Free.

The optional [Chrome observer](../plugins/progress-pet/hud-companion/claude-free-observer/README.md)
reads legacy SSE, quota-refusal JSON and uncompressed/gzip Connect StreamTimeline
metadata. It validates current Free-plan organization metadata and, when needed,
refreshes only same-origin account metadata. It never sends a chat message. Only
organization ID, Free-plan marker, percentages, reset and observation timestamps
reach its local Native Messaging host. Prompts, answers and cookies are not saved.
There is no Firebase sync, paid API or third-party upload.

The HUD reader uses these records only when its freshly authenticated desktop
organization is Free and its normal usage endpoint supplies no windows. Paid and
unknown plans do not inherit them. Same-window usage never decreases; a new reset
allows a new observation. Expired windows disappear instead of being reset to an
assumed 100% balance. Both account and allowance freshness remain separate.

Account limits show **last observed** remaining percentage, observation time and
an updating reset countdown. Other-device activity can make that balance lower.
A fresh browser message is needed for the next actual quota observation. Messages
sent only through Claude desktop do not feed this Chrome observer. API changes,
failed plan verification or absent fields leave the allowance unavailable.

## Verification and activation

Fixture tests cover both wire formats, exceeded status, bounds, paid/unknown plan
rejection, same-window monotonicity, expired records, account scoping, response
preservation and account metadata refresh. No test sent a real prompt or consumed
quota. The user explicitly approved activation on 2026-11-16. Chrome shows the local
extension enabled and its exact native-host origin is registered. The host’s
framing and invalid-payload rejection pass. Claude’s new browser tab encountered
a human-verification check; successful browser-native delivery and a quota reading
from the user’s next normal message remain necessary for live acceptance. Native Claude is not patched or relaunched.

## Research

- [Official Free policy](https://support.claude.com/en/articles/8114491-get-started-with-claude)
- [Official usage guidance](https://support.claude.com/en/articles/9797557-usage-limit-best-practices)
- [Claude Usage Extension](https://github.com/lugia19/Claude-Usage-Extension), examined at `052c75b4d6834ea6249f6f5f8ab0af822bc66559`.
- [claude-ext-common](https://github.com/lugia19/claude-ext-common), examined at `7d81bfd0c7468641f98764e764a9f62546a5cf8a`.

The research projects are GPL-3.0. Their code is not bundled or copied; Motchi's
small decoder independently implements the observed protocol fields. This is a
private provider format and can change without notice.
