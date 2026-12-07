# Gawah Pilot Runbook

Plain-English guide for Garv and the factory champion (the person on the floor who helps workers and checks records each day).

---

## Important notes before you start

> **Template limits are only examples.**
> Built-in templates come with sample limits — for example, Quality Control uses `10 ± 0.5 mm` (`9.5–10.5 mm`). The owner **must** open **Studio** (`/studio`), set the factory's real limits and rules, and publish before workers use them.

> **Spoken voice prompts are not generated yet.**
> `tools/make_prompts.py` exists to record the 5 short Hindi worker voice prompts (`boliye`, `phir_se_boliye`, `save_ho_gaya`, `abhi_nahi_bheja`, `photo_lijiye`), **but it hasn't been run yet; Garv approves the voices first.** Until then, the worker screen works fine using on-screen text.

> **Backup timing and crash window.**
> Backups to Google Cloud Storage run every 5 minutes and once on server shutdown. **A server crash can lose up to 5 minutes of saved entries until backups run more often.**

---

## 1. Set up a factory in 15 minutes

Do these steps once when onboarding a new factory:

1. **Create the owner account (`/signup`)**
   - On the pilot server, sign-up is closed by default (`GAWAH_SIGNUP_OPEN=0`). Garv turns sign-up on for a few minutes, then turns it back off once the owner account is created.
   - Open `/signup`, enter **Factory name**, **Your name**, **Email**, and **Password** (at least 8 characters), and click **खाता बनाएँ**.
   - This logs you in as the owner and opens `/team`.

2. **Run the 5-step setup wizard (`/setup`)**
   - **Step 1 — Factory name:** Confirm or update the factory name and click **Save & next**.
   - **Step 2 — Pick templates:** Tick the registers this factory uses (Production, Safety inspection, Maintenance, Inventory, Quality control, Shift handover) and click **Create & next**.
     - Remember: template limits are only examples — adjust the real limits in **Studio** (`/studio`) before going live.
   - **Step 3 — Stations and machines:** For each area or line:
     - Enter **Station name (English)** and **Station name (Hindi)** (optional).
     - Check the **Station ID** short code (used in the QR link `/s/<code>`, lowercase letters, numbers, `-`, or `_`).
     - **Type the machine names at each station** in **Machines at this station** (comma separated, for example: `Press 1, Press 2`). Workers and voice capture rely on these exact machine names.
     - Tick the registers attached to that station and click **+ Add station**.
   - **Step 4 — Workers and PINs:** Enter each worker's **Worker name** and a **4-digit PIN** (avoid easy PINs like `0000`, `1234`, `4321`), and click **+ Add worker**.
     - You can also add supervisors, change PINs, unlock locked workers, or deactivate people anytime on `/team`.
   - **Step 5 — Print the QR codes:** Click **Open QR sheet (A4)** (or go directly to `/setup/qr`).
     - Click **Print A4 sheet** (prints 8 stickers per A4 page).
     - Cut out each sticker and stick it near its station or machine.

---

## 2. Make a phone a shared station

Use this for shared factory phones kept on the floor:

1. On the shared phone, open `/signin` and sign in as the **owner** or a **supervisor**.
2. Open `/team`.
3. Under **Shared station phone** (`साझा फ़ोन`), tap **Make this phone a station** (`इस फ़ोन को स्टेशन बनाएँ`).
   - This saves a revocable 30-day station link on that phone. It lets the phone show worker names and accept PINs, nothing else.
4. Tap **Open worker screen** (`/worker`) or scan a machine QR sticker to open `/s/<station-id>`.
5. Each worker taps their name and enters their 4-digit PIN (valid for a 12-hour shift).
   - 5 wrong PIN tries lock that worker for 15 minutes (a supervisor can unlock them immediately on `/team`).
6. At the end of a shift, tap **शिफ्ट खत्म, साइन आउट** on `/worker` so the next worker signs in with their own name.

---

## 3. The champion's daily checklist

**Start of shift**
- Check that shared phones are charged, connected to Wi-Fi/4G, and still set up as a station (`/worker` shows the worker name list).
- Check that machine QR stickers are clean and scannable.
- If a new worker joined or forgot their PIN, add or reset them on `/team`.

**During and after each shift**
- Open the **Owner dashboard** (`/owner`) or **Dashboard** (`/dashboard`).
- Check **Pending reviews** (`जाँच बाकी`) and **Needs attention** (`ध्यान दें`) for out-of-limit readings or dial photo mismatches.
- In the **Review queue** (`जाँच बाकी कतार`), enter your reviewer name and tap **Approve** / **Reject** (or **Keep spoken** / **Use dial** for dial checks).

**End of day**
- On `/owner`, click **Write daily summary** (`सारांश लिखें`) if you want a 5-line summary to copy and share, or **Write shift handover** for the next supervisor.
- Open **Register** (`/audit`) to check that the seal chain is verified (`Chain verified`).
- Export Excel if needed for daily reporting (Section 5).

---

## 4. What to do when the internet drops

- **Keep working — do not close the tab or clear phone browser data.**
- On the worker screen (`/s/<station-id>`), the top status dot turns **red (`Offline` / `ऑफ़लाइन`)**.
- If voice is unavailable or stops, tap **Manual entry** (`हाथ से भरें`), fill in the fields, and tap **Save** (`सेव करें`).
- Every saved entry is stored safely on the phone first and shows **`Not sent yet, will send when online`** (`अभी नहीं भेजा, नेट आने पर भेज देंगे`).
- Once signal returns, the dot turns **amber (`Online · N waiting to send`)** while entries upload automatically. Each record uses a unique ID so retries never create duplicates.
- When all entries are sent, the dot returns to **green (`Online`)**.
- To check or push queued entries manually, tap the top status dot to open the **Not sent yet** list and tap **Send now** (`अभी भेजें`).

---

## 5. Export to Excel (and PDF)

- **Excel (`.xlsx`):**
  1. Sign in as owner or supervisor and open `/owner`.
  2. Click **Export Excel** in the top-right (downloads `/api/rows.xlsx`).
  3. The workbook contains **Records** (with seal hashes and supervisor reviews), **Downtime**, **Entries** (one column per register field), and **About**. Demo seed rows are excluded by default.
  4. To filter by dates or station, open:
     `/api/rows.xlsx?from=YYYY-MM-DD&to=YYYY-MM-DD&station=<station-id-or-all>`
- **Printable PDF:**
  - Click **Print PDF** on `/owner` (opens `/api/register.html` in landscape A4), or click **Print** on `/audit`, then choose **Save as PDF** in the browser print dialog.

---

## 6. Cost per record on the usage page

- Sign in as the **owner** and open `/api/usage` (defaults to the last 7 IST days; you can also filter with `/api/usage?from=YYYY-MM-DD&to=YYYY-MM-DD`).
- Key fields to check:
  - `cost_per_saved_record_inr`: estimated average ₹ per saved record (`null` when no records or AI calls were logged in that period).
  - `estimated_cost_inr`: total estimated AI cost in ₹ for the period.
  - `saved_records`: number of saved records in the period.
  - `calls` and `failed_calls`: total Gemini calls (Live voice, dial witness, analyst) and failures.
- **Note:** Costs shown here are **estimates** from the price table in `server/config.py` (`estimate, check current Vertex pricing`). Always verify against current Vertex AI billing before quoting a number.

---

## 7. Turn audio consent on and off

Audio clip storage is **off by default** and **never shared across factories**. Only the **owner** can change this setting.

1. Open `/accuracy`.
2. Scroll to **Audio retention (owner only)** (`ऑडियो सहमति`).
3. **To turn ON:**
   - Tick **Keep audio clips to improve accuracy**.
   - Set **Retention days (1–365)** (default is `30`).
   - Enter your name under **Agreed by (owner name)**.
   - Click **Save consent**.
4. **To turn OFF:**
   - Untick **Keep audio clips to improve accuracy** and click **Save consent**.
5. To delete expired clips right away, click **Purge expired audio**.

---

## 8. Approve learned phrases

When workers correct the same spoken phrase to the same field or value 2 or more times, Gawah suggests adding it as a learned phrase. Nothing changes automatically until a person approves it.

1. Open `/accuracy` (owner or supervisor).
2. Under **Learned phrases (approve or reject)** (`सीखे गए शब्द`), type your name in **Supervisor / owner name**.
3. Review each suggestion (for example, `"phrase" -> register.field`).
4. Click **Approve** to add it as a spoken phrase for that field (this creates a new register version) or **Reject** to ignore it.

---

## 9. Who to call

Fill in before handing this sheet to the factory champion:

- **Pilot lead (Garv):** `[Name — Garv Bansal]`
- **Phone / WhatsApp:** `[+91-XXXXXXXXXX]`
- **Backup support contact:** `[Name / Phone]`
- **Support hours:** `[e.g., 8:00 AM – 8:00 PM IST, Mon–Sat]`

**When reporting a problem, share:**
1. Factory name and station name (e.g., `Press Line 1`).
2. Whether the worker screen dot is green, amber, or red (and how many records are `waiting to send`).
3. A photo or screenshot of the error message and the time it happened.
