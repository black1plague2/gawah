# Gawah

Gawah is a witnessed production logbook for factory workers and owners. Its language distinguishes a worker's proposed values from a confirmed record and from an independent dial observation.

## Language

**Record**:
A saved account of one production batch, including its machine, temperature and rejects.
_Avoid_: Entry, row (except when naming the existing data contract)

**Draft**:
The current proposed values for a **Record**, awaiting missing information or the worker's confirmation.
_Avoid_: Record before it is saved

**Read-back**:
The spoken repetition of a **Draft** so the worker can check its values before saving.
_Avoid_: Summary, paraphrase

**Haan**:
The worker's affirmative confirmation of the current **Read-back**; a correction makes the earlier confirmation inapplicable.
_Avoid_: Consent inferred from silence

**Station**:
A named production setting with its own machines, operating limits and operator context.
_Avoid_: Machine, factory

**Machine**:
A named piece of equipment belonging to a **Station**.
_Avoid_: Station

**Limit**:
An expected operating range or maximum for a value at a **Station**.
_Avoid_: Absolute physical possibility

**Out-of-limit**:
A plausible value outside a **Limit**, which may be recorded with a flag.
_Avoid_: Impossible, invalid

**Impossible**:
A value that cannot be accepted as a production observation and needs correction before saving.
_Avoid_: Out-of-limit

**Witness check**:
An independent comparison of the worker's spoken temperature with a readable dial photo, yielding match, mismatch or unreadable.
_Avoid_: Proof that the whole record is correct

**Needs review**:
A **Record** flagged for a supervisor's attention, including a mismatched or unreadable **Witness check**. A **Review** clears that attention while preserving the original flag.
_Avoid_: Approved, rejected

**Review**:
A supervisor's sealed decision to keep a **Record**'s spoken temperature, use its dial reading, or reject it. The decision refers to the original **Record** and never changes it.
_Avoid_: Correction to the original record, undo

**Seal**:
A tamper-evident link between saved observations that allows later changes or breaks in their sequence to be detected.
_Avoid_: Proof of truth, blockchain

**Downtime**:
A recorded period, in minutes, when a **Machine** was unavailable, together with its **Reason code**.
_Avoid_: Rejects, lost production quantity

**Reason code**:
A shared category for **Downtime**: mould change, breakdown, no material, power cut, cleaning, no operator, quality hold or other.
_Avoid_: Unclassified free text

**Savings line**:
One estimate of monthly savings: A scrap avoided, B downtime recovered, C logging time, or D supervisor compiling time; every estimate has explicit inputs.
_Avoid_: Guaranteed saving, measured financial return

**Owner Analyst**:
A read-only text agent that answers the owner's questions only from saved records through fixed read tools, quoting each figure with its date range; it can never create, change or seal anything.
_Avoid_: Chatbot, advisor, root-cause finder
**Dial view**:
An opt-in rear-camera preview (flag `GAWAH_LIVE_VIDEO`) whose 1 fps frames only help Live guide the worker to show the dial clearly. A still taken while it is open goes through the normal **Witness check**; the frames are never evidence and never stored.
_Avoid_: Video witness, live dial reading
