# The register engine

A **register** is the sheet a worker fills in: batch, temperature, rejects, or a safety check, or a shift handover.
Until now that sheet was fixed in code. Now it is a small piece of JSON (a **template**), so a new kind of factory
needs no new code.

```mermaid
flowchart LR
  T[Register template<br/>fields + rules] --> E[Check the values]
  V[Voice or typed form] --> E
  E --> R[Run the rules<br/>saved or needs_review]
  R --> S[Seal into the chain]
  S --> D[(entries table)]
```

## The pieces

| File | What it does |
|---|---|
| `template.py` | The template model and its validation. The only definition of what a template may say. |
| `builtin.py` | Template #1, the production log (batch, machine, temperature, rejects). |
| `engine.py` | Checks an entry's values against a template and runs the rules. No database. |
| `voice.py` | Turns spoken words into values, using the same Hindi number reader as before. No AI model. |
| `entries.py` | Saves one entry: check, dial photos, rules, seal. The route and the Live tool both call it. |
| `store.py`, `schema.py` | The tables: `registers`, `stations`, `entries`, `idempotency`. |
| `idempotency.py` | The `Idempotency-Key` rule. |

## Decisions, in plain English

- **A template is versioned and never edited.** Publishing a change makes version 2. Every entry remembers the
  version it was made under and is checked against that version, so old records never change meaning. A phone that
  still shows version 1 can say so and is still accepted.
- **Hard limits and rules are different.** `min` / `max` on a field are for impossible values (a 900 degree oven):
  the value is refused. A **rule** is for "possible but worth a look" (outside 170 to 190): it is recorded on the
  entry, and if the rule says `needs_review` the entry waits for a supervisor. A dial photo that disagrees with the
  number, or cannot be read, also holds the entry.
- **The voice never invents.** The AI model only passes on the worker's exact words. `voice.py` finds numbers and
  matches names with each field's `spoken_aliases` (the words that name the field) and `spoken_units` (the words
  said after a number, like "degree"). Anything it cannot match is asked for, one field at a time. Saving still needs
  the worker's own Haan; the model has no way to say it for them.
- **Photos and QR codes come from the camera**, not the voice. A required photo field leaves the draft in
  `need_attachment` until one is attached.
- **Any number field can have `witness: "dial"`.** The photo is read in that field's unit and compared with the
  number within that field's `tolerance`. The reading must be a whole number.
- **One chain per factory.** Each factory's rows, downtime, reviews and entries form one SHA-256 chain, so checking
  one factory's seal never touches another's records. Entries hash every stored column except the two hashes
  themselves. The older tables keep their old hashes; `factory_id` is not part of those hashes.
- **Every query filters by factory.** `server/tenancy.py` gives `current_factory_id(request)`: the signed-in
  factory, else `"default"`. The original stations in `stations.json` belong to the default factory only, so the
  older routes (`/api/rows`, stats, downtime, export, savings, analyst) answer "unknown station" for any other
  factory.
- **Idempotency.** Send `Idempotency-Key` (8 to 128 letters, digits or `. _ : -`) on `POST /api/entries` or
  `POST /api/rows`. The first save stores its answer under (factory, endpoint, key) in the same transaction as the
  record. A repeat gets that answer, with `Idempotent-Replay: true`, and nothing new is saved. Only successes are
  remembered, and the key names the attempt, not the content. Two requests at the same instant are safe because the
  database lets one writer in at a time.
- **The production register is built in.** `/api/rows` still stores to the `rows` table and everything that reads it
  (dashboard, analyst, reviews, export) is unchanged. A factory that uses `production` through `/api/entries`
  stores to `entries` instead.

## Not done yet

- Supervisor review of `needs_review` entries (the review queue still works on `rows` only).
- The dashboard, export and analyst reading entries.
- Choices that are not text (images), and number fields with decimals under a dial photo check.
