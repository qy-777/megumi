# Resources and declared citations in 2.3.0

Use megumi.worldkit.compile_resources with format megumi-resources/1.
resources replaces stock with id, usage (asset or budget), start and
target per seat. It lowers to existing goods or supply. No duplicate
balances. Use the original compile_world for unextended documents.

assetFee on an immediate single-owner task declares asset, amount and to
(person ID). Present the price and recipient from the compiled menu before
submission. The action authorizes a transfer to that account. Fees do not
destroy assets. No other debit rule may use the same source. One slot,
integer quantities and bounded initial stock keep total supply below the
account bound. Do not infer holds, refunds or escrow.

relayActions lists eligible directed task IDs. EvidenceHost.observe is
the only player-facing method. Bind seats outside this SDK. Pass references
as a role-to-event-ID map to advance or advance_async. Only visible prior
content qualifies. Never send another seat's errors or the audit to clients.

After completion call audit(authorized=True) in trusted code. Retain digest
separately in a trusted record. Verify the returned object against the
original compiled world using EvidenceHost.verify(world, evidence,
trusted_digest=anchor, authorized=True) or verify_async. A digest from
the same untrusted submission is not an anchor. The native export has no
sidecar. Never infer a causal parent from a declared chain or equal values.
Host authorization is the caller's responsibility.
