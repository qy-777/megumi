# MEGUMI Engine 2.0.0rc9

Local acceptance candidate. Verify SHA256SUMS and manifest.json. Install the
wheel in a separate environment. Use the matching browser archive, JS module
and manifest together. Refresh world.schema.json and player_view.schema.json.
Replay schemas and legacy physical fixtures are unchanged. Keep old sources
for old replays. New physical rules change the configuration hash.

* Run `python -I exchange_probe.py` in the sandbox. It covers exchanges,
  receipts, checkpoints, receiver modes and host decisions without network.
  In Pyodide await the module's verify(), reception() and host() functions.
* Run `python -I valuation_probe.py` in an isolated native environment with
  httpx installed. This uses an in-process MockTransport exclusively. Live
  providers are optional and remain prohibited in the sandbox.
* Downstream hosts own authentication, seat assignment, storage and release
  pins. Never give an untrusted caller the session, full report or world state.

## Atomic settlement

The following is a runtime.systems fragment. Define these state keys in
runtime.initial_state. Start done at zero. Declare work actions pay and ship
with real costs and assign them to the corresponding seats.

```json
{
  "accounts": {
    "cash_a":{"owner":"a","asset":"cash"},
    "cash_b":{"owner":"b","asset":"cash"},
    "goods_a":{"owner":"a","asset":"goods"},
    "goods_b":{"owner":"b","asset":"goods"}
  },
  "exchanges": {
    "trade": {
      "consent":{"a":"pay","b":"ship"},
      "legs":[
        {"source":"cash_a","target":"cash_b","amount":3},
        {"source":"goods_b","target":"goods_a","amount":1}
      ],
      "priority":0,"completed":"done","receipts":true
    }
  }
}
```

Each leg moves positive stock between distinct accounts of the same asset.
All source owners must authorize. Additional consenting parties are allowed.
A gift requires a single leg and the source owner's consent. Assign a real
custodian to shared stock. Only declared accounts are transferable through
this mechanism. Author utility using objectives or payoffs. Owner identity
alone grants no balance visibility. Declare visible_fields explicitly.

* consent requires at least one current actor/action pair. To use the actual
  preceding physical step's offer, replace the above consent by
  `"consent":{"a":"pay"},"previous":{"b":"offer"}`. Each actor belongs to
  one time position. There is no carry past the next physical step. Delivery
  and model intent never substitute for actual executed action IDs.
* Each agreement can settle once per step, even if the same action is repeated.
  All submitted events still cost resources. A repeated submission cannot
  multiply a payment. Reuse of a seat/action authorization is rejected except
  for the same temporal position in the same explicit exclusive_group.
* For one offer to competing buyers use distinct exchange IDs, with the same
  `"exclusive_group":"offer"` and `"previous":{"seller":"offer"}`, and each
  buyer's own current consent, payment, goods legs and optional completion
  key. Each group settles at most once per step. A new offer is needed to
  compete again. Higher priority wins, then ascending exchange ID. Failed
  trials consume neither stock nor the group slot. Unrelated agreements also
  use this order when drawing on the same balance.
* Sum every debit from the same account before checking its remaining
  step-open balance. Credits become spendable next step. Each trial checks
  all resulting balances together. Decimal amounts use exact rational
  arithmetic on the parsed numbers. Unsupported balance range, field bounds
  or a failed decimal round trip prevent the whole agreement. Choose integer
  smallest units for predictable precision. Accounts are nonnegative and at
  most 2^53−1. Up to 128 accounts, 128 agreements and 32 legs per agreement.
* completed is an optional one-shot latch. Successful settlement sets it to
  one permanently, blocking a second settlement. To repeat omit this field.
  A score may read the latch directly. For later rules expose it only to the
  appropriate seats. Effects on work actions fire even when settlement fails.
  Keep conditional rewards tied to completion. Accounts and latches are
  reserved against effects, legacy transfers, process writes and imports.
  Existing independent systems.transfers retain their original semantics.
* receipts defaults to false. When enabled, participants who actually supplied
  their own current or previous authorization see an item such as
  `{"exchange":"trade","step":0,"settled":false}` in
  `world.observe(session, role).info.exchange_receipts` for the last settled
  step, subject to the observation window. Missing consent, competition and
  shortage are indistinguishable in this receipt. Separately visible state
  and public messages can still reveal consequences. Keep full journals private.
* Invalid and disabled model output fields trigger repair or fallback.
  A decision or parser fallback whose intent or final execution authorizes
  an exchange, prior offer or legacy transfer aborts the step with ValueError.
  No history, stock, valuation or action cost is committed. Requests already
  made stay metered. A normal failed exchange still consumes action costs.

## Receiver and policy options

Declare actors.<seat>.reception independently of policy and model sampling.
Default standard retains actor rates, theory matrices, edge noise, then edge
matrix overrides. identity replaces the final decoder only. faithful bypasses
speaker distortion and all three content layers on that receiver's edges.
These modes take final precedence over applicable matrices and conditional
modifiers. Omit actor.decoding when selecting a nonstandard mode. An explicit
custom channel conflicts with these modes. Shared expression must retain
consistent outgoing distributions. Use world.capabilities() to check masking.

Neither mode can reconstruct upstream erasure or bypass edge discovery,
routing, disclosure, contact-only or group restrictions. Both absence and
contact remain absorbing. These are authored world rules, never automatically
switched on by changing a seat or making an HTTP call.

For scripted strategies combine reactions[].budget_min (own named remaining
budget), sender with signals (previous delivered symbol), when (visible state)
and estimate_min (own estimate). The first matching row with a legal action
gets its weights renormalized on the legal choices.

## Private host and model valuations

```python
from megumi import ExternalSeat, LLMSeat
items = {"resale":{"description":"Expected proceeds in tokens","minimum":0,"maximum":80}}
buyer = ExternalSeat(valuation_keys=items)
model_buyer = LLMSeat(valuation_keys=items)
# Select one policy for the seat. Submit only host-controlled seats here.
payload = {"actions":["pay"], "valuations":{"resale":46.57}}
async for event in session.stream(actions={0:payload}):
    pass
# Only after the host has authorized access to this actor
rows = session.valuation_history("a", authorized=True)
```

ExternalSeat waits for a data payload. Use integer seat indexes in actions.
Only legal lists of action IDs plus optional valuations are allowed. The
host obtains the current private projection through World.observe and can
supply the previous private after map to its own chooser. It must validate
the requesting identity and turn. No callbacks or SDK network are involved.
Credential, dialogue, delegation and belief side inputs are rejected for
external seats. LLMSeat uses the same valuation validation, supplying the
definitions in valuation_items and prior values in private.valuations.
It accepts actions and optional updates without asking for reasoning.

Define up to 16 named numeric items. The short form is a list of keys.
Optional descriptions have at most 256 characters. Bounds are inclusive.
Missing items remain unknown until first supplied. Omitted updates retain
their previous values. No built-in psychology or default estimates apply.
Each authorized history read returns copies of step, before, updates, after
and actual action IDs. The authorized flag expresses a trusted host decision.
It does not authenticate end users. Never forward it directly from client input.

Memory is local to a session, seat index and seat instance. Create a new seat
when changing the person or model behind a role. A fresh session, takeover or
checkpoint restore starts with no private valuation history. The SDK does not
serialize these records into PlayerView, objective state, evaluation truth,
decision events, reports, checkpoints or replays. Host-side retention needs
separate explicit authorization. Deliberately submitted public dialogue or
choices can communicate information. The SDK cannot prevent a participant
from encoding a private fact in a permitted action or utterance.
