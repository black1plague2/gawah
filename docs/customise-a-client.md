# Customise Gawah for a new client (target: under one hour)

This is Garv's playbook for turning one site visit into a ready-to-use factory. You fill **one Excel workbook**, convert it into **one pack file**, and import it. No code changes.

```mermaid
flowchart LR
  A[Site visit<br/>photos + answers] --> B[intake.xlsx<br/>fill 7 sheets]
  B --> C[intake_to_pack.py<br/>checks it]
  C --> D[pack.json]
  D --> E[/setup/import<br/>preview then apply/]
  E --> F[Print QR + PIN sheets]
  F --> G[Hand-over]
```

| Step | Time |
|---|---|
| Fill the workbook (from your notes and photos) | 30 min |
| Convert, fix any errors | 5 min |
| Import: preview, apply | 5 min |
| Print QR and PIN sheets | 10 min |
| Check one entry on your own phone | 10 min |

## 1. During the visit

Use the paper site-visit checklist as usual. These are the extras that make the workbook quick to fill. The right-hand column says which sheet each answer lands in.

| Photograph or ask | Goes into |
|---|---|
| The factory's name (and how it is written in Hindi), the shifts and their names | **Factory** |
| Whether the owner allows voice recordings; how many days they want data kept | **Factory** (audio consent, keep data days) |
| A photo of each filled page of the register, one photo per register | **Registers**, **Fields** |
| Each column: its name, unit, normal range, whether it is a number, a choice or text | **Fields**, **Limits** |
| For choice columns: the exact list of options they write (for example Day / Night) | **Fields** (Choices) |
| What counts as "too high" or "too low", and who should be told | **Limits** (message to the supervisor) |
| Each station: its name, the machines at it, which register is filled there, a photo of where the QR sticker goes | **Stations** |
| Each person who fills registers: name. Each supervisor: name and email | **People** |
| How the floor says things: "pehla press", "dusra", "barrel". Ask a worker to read the register aloud | **Words**, and Extra spoken words on **Fields** |

Tip: ask the worker to read a filled page out loud while you note the words they use for the machines and columns. That is your Words sheet.

Never write a PIN or a password anywhere in the workbook. PINs are made when you import. Supervisors set their own password.

## 2. Fill the workbook

Start from `tools/intake/intake-template.xlsx`. Save a copy named after the client. Every sheet has an instruction line in row 1 and a grey italic EXAMPLE row. **Delete the example row** (or just overwrite it). The converter ignores any row marked EXAMPLE and any blank row.

Fill the sheets in this order, because later sheets point at earlier ones:

1. **Factory**: one row.
2. **Registers**: one row per register. Pick the closest of the 6 templates from the dropdown. The register id is a short name with small letters, digits and underscores (for example `moulding_log`).
3. **Fields**: only the columns that differ from the template.
   - To change a template column, write its key in "Field key or new" (for example `temperature_c`) and fill Label, Min, Max and extra spoken words.
   - To add a column, write `new` and give Label EN and Type. Choice columns also need Choices. Give a New field key, or leave it blank and one is made from the label.
4. **Limits**: normal-range rules. Use an existing rule id to change a template rule. A new rule id adds a rule. Min only means "flag below this", Max only means "flag above this", both means "flag outside". For yes/no rules fill Op (`is`) and Value (`no`).
5. **Stations**: one row per QR station. Machines are a comma list. Add `=Hindi name` after a machine if you want it (`Press 1A=प्रेस 1A`). Registers are the ids from step 2.
6. **People**: workers by name; supervisors with an email.
7. **Words**: register, field, the exact value (a machine name or a choice), and the phrase the worker says.

Limits you cannot change on an existing template field in this version: its unit, whether it is required, its type. If you need those, add the column as a new field instead. The converter prints a warning when it ignores a unit or required change.
Dial photo checks are not in the workbook; note them and set them in the Studio afterwards.

## 3. Convert

```
python tools/intake_to_pack.py acme.xlsx -o acme-pack.json
```

If something is wrong you get plain messages and no file, for example:

```
Sheet 'Stations', row 7: register(s) ghost_log not defined on the Registers sheet
Sheet 'People', row 6: supervisor 'Suresh' needs an email
```

Fix those rows in the workbook and run again. The converter checks template names, ids, duplicate stations, min above max, field types and supervisor emails before anything reaches the server.

## 4. Import

1. Log in as the **owner** of the client's factory (you apply a pack to the factory you are logged into, never to one named in the file).
2. Open `/setup/import` and choose `acme-pack.json`.
3. Read the **preview**: what will be created, what will change, and any errors with their place in the file. Nothing is written yet.
4. Click **Apply**. Applying the same file twice changes nothing the second time. It never deletes stations, people or entries.
5. The worker PINs are shown **once**. Print the PIN sheet now; they cannot be shown again.

## 5. Print and hand over

1. Print the **QR sheet** (one sticker per station) and the **PIN sheet**.
2. Stick each QR where you photographed the spot. Hand each worker their own PIN, privately.
3. Supervisors get a set-password link, or the owner sets it on `/team`.
4. Test one entry on your own phone at one station with the owner watching.
5. Leave a one-page guide and your number. Agree the review date and success numbers from the checklist (section 6).

## Checklist gaps

I compared the site-visit checklist with the workbook.

**On the checklist but not captured by the workbook** (by design these are about the visit or pilot, not setup; keep them on paper, or tell me if you want them in the workbook):
- People to meet, pilot champion, IT or compliance answers
- Entry frequency (per batch, hour or shift) and how many entries per day
- Who writes and who signs off a register; what happens and who is told when a reading is out of range (only the message text is captured)
- Dial or meter readings: gauge type, light, angle ("From a dial?" column), because dial checks are set in the Studio
- Noise samples and whether they were recorded; Wi-Fi and 4G per station; phone ownership and model; gloves and reading comfort; voice, manual or offline per station
- Each worker's shift and language (the workbook only takes the name)
- Baseline numbers: time per entry, missing entries, supervisor time, last costly error
- Cloud and data-residency rules, audits, existing tools (Excel, ERP, WhatsApp)
- Pilot scope, length, success numbers, start date, price discussion
- Owner's own words about the problem

**In the workbook but not asked on the checklist** (add these to the visit so the workbook is quick):
- Factory name in Hindi and the shift names
- Hindi names for registers, stations, machines and labels
- Machine names per station, as the floor says them (the checklist asks for station or machine only)
- The exact options of choice columns
- The floor's spoken words and phrases for machines, values and columns
- Supervisor email addresses
- How many days of data to keep
- Station ids (you can make them up on the spot, for example `press-1`)
