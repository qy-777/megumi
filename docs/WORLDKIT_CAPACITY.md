# WorldKit action declarations in 2.3.0

Read authoring_spec()["counts"]["actions"] for the inclusive declaration
range (1 to 256). Keep existing action IDs stable. Additional declarations
can expand into several menu entries for each owner, target or reply.
For ordinary extended worlds the limits remain 64 choices per seat
including idle and 64 possible delivery edges. Bounded mode has its own
registry and ownership limits. Channel matrices and session work are
checked separately. Compile the complete world and validate it in the
intended runtime before accepting a configuration. HostSession can reject
a compiled world even for a trusted local caller.

Keep the old SDK and its original world and saves together for rollback.
Do not truncate new worlds or open new saves with an older SDK.
