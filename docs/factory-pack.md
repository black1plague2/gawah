# Factory pack: set up a client in one file

A factory pack is one JSON file that holds a client's registers, stations, people, factory words and a few settings.
You make it after a site visit (by hand, or from the intake workbook), then load it into the client's fresh Gawah factory.
The full file format is in `FACTORY_PACK_SPEC.md`.

## How you use it

1. Sign in as the **owner** of the client's factory.
2. Open **Setup**, and under the factory name press **Have a factory pack? Import it** (or go to `/setup/import`).
3. Upload the file or paste it, and press **Preview**. You see, in English and Hindi, what will be created and every mistake
   with its place in the file (for example `registers[0].field_overrides.temperature_c`). Nothing is saved yet.
4. Fix the file until the preview shows no errors, then press **Apply to my factory**.
5. A **PIN sheet** appears: each worker's name and PIN, and a temporary password for each supervisor. Press **Print**.
   The PINs are shown once. They are not saved anywhere and are not in the export. If one is lost, set a new PIN on the Team page.
6. Print the QR stickers from `/setup/qr`.

**Download this factory's pack** (same page) writes the factory as a pack, without PINs or passwords. Use it as a backup,
or to copy one pilot to another.

## What Apply does and does not do

- It only adds or updates. It never deletes a register, station, person, entry or word.
- Applying the same pack twice changes nothing the second time, and gives no new PINs.
- Registers: a new version is saved only when the register differs from the latest one.
- A station that already exists with different details is left as it is (a note says so).
- People who already exist (same worker name, or same supervisor email) are left alone. A supervisor whose email already
  has an account in another factory is skipped, with a note: add them on the Team page.
- Audio recording: the pack can turn it on. It never turns it off, because that deletes saved clips; do that on the Accuracy page.
- It always goes into **your own factory**, whatever the file says.
- Limits: 50 registers, 500 stations, 500 people, 2,000 factory words, 1 MB per file.

## Notes

- Register ids must not be `production` (that one is built in). Use something like `moulding_log`.
- `factory.name_hi` and `factory.shifts` are accepted but not stored yet.
- The steps are saved one store at a time, not in a single transaction. If something fails half-way, fix the cause and
  Apply again: it carries on without repeating what was done.
