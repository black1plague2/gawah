# Gawah Industry Template Library

Starter register templates under `server/studio/templates/` (6 core templates + 15 industry templates).

> **Important:** All numeric thresholds and rules in these templates are **examples only** (for example, Quality control `9.5–10.5 mm`, Batch weight `490–510 g` for a `500 g` pack). Every factory owner must review and set their own machine limits in **Studio** (`/studio`) before starting a pilot.  
> *(Note: `RegisterTemplate` forbids extra JSON properties, so `category` is tracked in this library table rather than inside each template JSON.)*

| Template | Industry | What it records | Example limits to change |
|---|---|---|---|
| `production` | Core / Manufacturing | Batch number, quantity, machine, temperature (°C + dial photo), rejects | Temp `170–190 °C`, rejects `> 5` |
| `safety_inspection` | Core / Safety | PPE & guards, fire exit clear, hazard check, notes, photo | Any hazard or failed check flags review |
| `maintenance` | Core / Maintenance | Machine, problem text, repair done, downtime minutes, parts replaced | Downtime `> 60 min`, repair pending |
| `inventory` | Core / Stores | Material name, received/used/remaining (kg), supplier note | Remaining stock `< 10 kg` |
| `quality_control` | Core / Quality | Batch, measurement (mm), defects, approved yes/no, main defect | Measurement `9.5–10.5 mm` (`10 ± 0.5 mm`), defects `> 3` |
| `shift_handover` | Core / Supervision | Shift (A/B/C), pending work, incident yes/no, incident notes, instructions | Any shift incident flags review |
| `mould_change` | Plastics / Moulding | Machine, mould/die number, changeover time (min), trial shots, first piece OK | Changeover `> 45 min`, first piece failed |
| `loom_production` | Textile / Handloom | Loom/machine, beam number, cloth woven (m), picks (PPI), thread breaks | Thread breaks `> 10` |
| `dyeing_batch` | Textile / Garments | Batch number, bath temperature (°C + dial photo), dyeing time (min), shade OK | Bath temp `90–130 °C`, shade mismatch |
| `stitching_output` | Textile / Garments | Line/table, style number, pieces stitched, alter pieces, reject pieces | Alter `> 15 pcs`, rejects `> 10 pcs` |
| `batch_weight` | Food Packaging | Batch number, target weight (g), measured weight (g), packet seal OK | Measured weight `490–510 g` (for `500 g` pack), bad seal |
| `cold_store_temp` | Food Packaging / Cold Chain | Chamber (Chiller 1/2, Freezer 1), temperature (°C + dial photo), door sealed, remarks | Chamber temp `0–6 °C`, door unsealed |
| `sanitation_check` | Food Packaging / Hygiene | Area/line, floor & table cleaned, sanitizer applied, pest signs, photo | Not cleaned, any pest sign |
| `reactor_batch` | Pharma / Chemicals (non-GMP) | Batch number, reactor temp (°C + dial photo), pressure (bar), hold time (min) | Reactor temp `60–95 °C`, pressure `> 6 bar` |
| `cnc_job_card` | Metal / CNC / Fabrication | CNC/machine, part number, total parts, OK parts, NG/reject parts | NG parts `> 5 pcs` |
| `welding_inspection` | Metal / CNC / Fabrication | Batch/lot number, welding current (A), weld joint OK, weld defect type | Current `120–180 A`, weld failed |
| `auto_dimension_check` | Auto Parts | Part number, samples checked, dimension (mm), Go / No-Go gauge | Dimension `24.8–25.2 mm`, No-Go fail |
| `print_run` | Printing / Packaging | Job/order number, sheets printed, waste sheets, colour & registration OK | Waste sheets `> 50`, colour issue |
| `generator_diesel` | General / Utilities | DG run hours, diesel filled (L), tank level left (%), oil & coolant OK | Tank level `< 20%`, coolant/oil issue |
| `boiler_compressor` | General / Utilities | Boiler/compressor unit, gauge pressure (bar + dial photo), temperature (°C), safety valve OK | Pressure `> 10 bar`, safety valve failed |
| `shift_attendance` | General / Shift Headcount | Shift (A/B/C), line/section, present headcount, absent headcount, short-staffed yes/no | Line short-staffed |
