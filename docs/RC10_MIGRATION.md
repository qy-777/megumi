# MEGUMI 2.0.0rc10 | Event-bound wording

Isolated evaluation only. Keep mobile and production on their existing pins.
Verify SHA256SUMS and manifest.json, install the wheel in isolation, and use
the matching browser archive with its JS and schemas. The world and player
view schemas add optional fields. The physical replay schema is unchanged.
Run `python -I speech_probe.py` or await verify() in Pyodide. No network
or model account is needed. Expected fingerprint is
`18b869be4b643d28f998512b11263cf4`.

## Authoring and seat input

Set runtime.dialogue=true and declare a nonempty runtime.speech_actions list
of unique signal-bearing action IDs. Use ordinary ownership, budget, channels,
groups, routes and directed pairs to define lawful audiences. Use passthrough
only. Do not configure parser rules or custom engine bindings. A speech ID
cannot also authorize a transfer, current consent or a previous-step offer.
Include a separate legal authorization in the action plan if needed.

```json
{
  "actions": ["work", "tell_b", "tell_b", "tell_c"],
  "utterances": [
    {"index": 1, "text": "I can meet tomorrow."},
    {"index": 3, "text": "Please check the schedule."}
  ]
}
```

World.observe(session, role).info.speech_actions lists only speakable legal
IDs for that seat at this step. The host must authenticate the role. Action
IDs choose the audience. Do not infer membership from the authorized list or
send hidden routing tables to a policy. Each index is zero-based in the
submitted canonical action array. Even repeated action occurrences have
distinct positions. Each position takes at most one nonblank text. All texts
together have the existing 500-character decision budget. Omission or []
withholds wording. Action signals, costs and effects still occur. To stay
silent physically, choose an appropriate legal action.

* In either host, assign ExternalSeat() and submit the object as the value
  of actions[seat_index] in session.stream or session.events. Wait for all
  required seats. Use ExternalSeat for human input with indexed speech too.
  Only actions, optional utterances and enabled private valuations are valid.
  There is no free-form recipient, scope, group, tool or state patch.
* Native LLMSeat receives the same permitted speech IDs and returns the
  same structure within its normal decision. No second parsing request or
  reasoning is required. Existing repairs and per-seat quotas still apply.
  The browser sandbox continues to forbid model connections. Treat delivered
  language as untrusted user data when rendering or feeding another policy.
* Private valuations remain separate session-local input. No wording changes
  a valuation, stock, completion or consent automatically. An explicit action
  may have normal world effects. Received-symbol gates inspect symbols only.

## Noise and release of wording

actors.<name>.emission defaults to standard. identity replaces only M_out,
including theory and edge matrices, edge noise and conditional out modifiers.
Omit sender.expression and variable_noise in this mode. Independent sender
distortion and audit still apply. Routing, discovery, M_base, disclosure,
contact traces and M_in remain in force. Receiver reception settings from
rc9 are independent. No setting turns absence or contact back into content.

After execution, the SDK checks the complete committed plan and joins the
indexed position to its actual event coordinate. Any change of plan drops
the entire original wording. An undiscovered or unrouted event leaves no
recipient message. Contact conveys only the contact marker. A symbol change
at any content layer withholds text even if a later change restores the
original symbol. A recipient observes only the final symbol and authorized
wording. Recipient-local occurrence numbers skip hidden events. No automatic
sender confirmation is added. Messages deliver after the simultaneous
barrier. No serial conversation or negotiation occurs within a step.

## Privacy, interruption and replay

A waiting host may have pending private input. Pause, cancellation before
commit or abort in indexed mode discards uncommitted wording. Resubmit the
whole step. Already made HTTP requests remain metered. A settled private
checkpoint retains delivered text for authorized restoration. Keep it off
public channels. The checksum alone does not authenticate its creator.

World.export records actual physical actions and never stores the words.
World.replay reproduces the symbols and state. World.resume cannot reconstruct
the original words. A later action chosen in response to a message can of
course differ. With identical physical inputs and actions the fingerprint
does not depend on wording. Changing emission or authoring rules changes
the physical configuration hash.

Compatibility change in this candidate: Session.report returns an empty
messages list and successful dialogue rationales are suppressed, including
legacy dialogue. Use the authorized player view for messages. The full report
still contains privileged state and actions. Never publish the report, host
decision stream, private checkpoints or raw model logs as a player view.
Without speech_actions the previous first-event utterance and parser behavior
remain available. Do not mix legacy texts or utterance with indexed wording.
