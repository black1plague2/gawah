// Owner dashboard frontend: loads /api/owner/summary, renders cards, CSS bars,
// attention alerts with dial photos, daily owner summary, handover selectors, and combined review queue.
const $ = id => document.getElementById(id);
const node = (tag, text, cls) => {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  return el;
};

let summaryLang = "en";
let summaryLines = [];
let summaryBusy = false;

async function fetchJson(url, options) {
  const res = await fetch(url, { cache: "no-store", ...options });
  if (res.status === 401) { location.href = "/signin"; throw new Error("Please sign in"); }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.message || `HTTP ${res.status}`);
  }
  return res.json();
}

function safePhotoUrl(url) {
  return typeof url === "string" && url.startsWith("/photos/") && !url.startsWith("//") ? url : null;
}

function renderCards(data) {
  const rec = $("kpi-records-today");
  if (data.records_today == null) {
    rec.textContent = "no data yet";
    $("kpi-records-sub").textContent = "Entries & rows today";
  } else {
    rec.textContent = String(data.records_today);
    $("kpi-records-sub").textContent = `Logged on ${data.date}`;
  }

  const rejEl = $("kpi-rejection-rate");
  if (!data.rejection_rate) {
    rejEl.textContent = "no data yet";
    $("kpi-rejection-sub").textContent = "Against template target";
  } else {
    const rr = data.rejection_rate;
    rejEl.textContent = `${rr.pct}%`;
    const targetTxt = rr.target_max != null ? `target ≤ ${rr.target_max}` : "no target rule";
    $("kpi-rejection-sub").textContent = `${rr.over_target_count}/${rr.records} over limit · ${targetTxt}`;
  }

  const downEl = $("kpi-downtime");
  if (data.downtime_minutes == null) {
    downEl.textContent = "no data yet";
    $("kpi-downtime-sub").textContent = "Minutes logged today";
  } else {
    downEl.textContent = `${data.downtime_minutes} min`;
    $("kpi-downtime-sub").textContent = "Recorded downtime today";
  }

  const pendEl = $("kpi-pending-reviews");
  if (data.pending_reviews == null) {
    pendEl.textContent = "no data yet";
    pendEl.classList.remove("is-hot");
    $("kpi-pending-sub").textContent = "Waiting for supervisor";
  } else {
    pendEl.textContent = String(data.pending_reviews);
    pendEl.classList.toggle("is-hot", data.pending_reviews > 0);
    $("kpi-pending-sub").textContent = data.pending_reviews > 0 ? "Needs supervisor review" : "All caught up";
  }

  const accEl = $("kpi-accuracy");
  const acc = data.accuracy;
  if (!acc || !acc.has_data || acc.first_try_accuracy == null) {
    accEl.textContent = "no data yet";
    $("kpi-accuracy-sub").textContent = "Open accuracy dashboard →";
  } else {
    accEl.textContent = `${(Number(acc.first_try_accuracy) * 100).toFixed(1)}%`;
    $("kpi-accuracy-sub").textContent = `${acc.first_try_count}/${acc.total_attempts} first try · details →`;
  }
}

function renderMachines(machines) {
  const host = $("by-machine-list");
  host.replaceChildren();
  if (!machines || !machines.length) {
    host.append(node("p", "no data yet", "empty-note"));
    return;
  }
  const maxWeek = Math.max(...machines.map(m => m.week), 1);
  const wrap = node("div", null, "machine-bars");
  for (const m of machines) {
    const row = node("div", null, "machine-row");
    const head = node("div", null, "machine-row-head");
    head.append(
      node("span", m.label, "machine-name"),
      node("span", `Today ${m.today} · Week ${m.week}`, "machine-counts"),
    );
    const pair = node("div", null, "bar-pair");

    const addBar = (label, value, cls) => {
      const item = node("div", null, "bar-item");
      item.append(node("span", label, "bar-lbl"));
      const prog = document.createElement("progress");
      prog.className = `bar-progress ${cls || ""}`.trim();
      prog.max = maxWeek;
      prog.value = value;
      prog.setAttribute("aria-label", `${m.label} ${label}: ${value}`);
      item.append(prog, node("span", String(value), "bar-num"));
      pair.append(item);
    };

    addBar("Today", m.today, "");
    addBar("Week", m.week, "bar-progress--week");
    row.append(head, pair);
    wrap.append(row);
  }
  host.append(wrap);
}

function renderAttention(items, hasData) {
  const host = $("attention-list");
  host.replaceChildren();
  if (!items || !items.length) {
    host.append(node("p", hasData ? "No out-of-limit or dial alerts today." : "no data yet", "empty-note"));
    return;
  }
  const list = node("div", null, "att-list");
  for (const item of items) {
    const card = node("div", null, "att-item");
    const head = node("div", null, "att-head");
    head.append(
      node("strong", `${item.machine} · ${item.station_name}`),
      node("span", item.register_label, "chip"),
    );
    const chips = node("div", null, "att-chips");
    for (const r of item.reasons || []) {
      chips.append(node("span", r.replaceAll("_", " "), "chip chip--danger"));
    }
    if (item.reviewed) {
      chips.append(node("span", "Reviewed", "chip chip--seal"));
    }
    const summary = node("p", item.summary, "muted");
    const links = node("div", null, "att-links");
    const entryLink = node("a", "View entry →");
    entryLink.href = item.entry_url || "/audit";
    links.append(entryLink);

    const photo = safePhotoUrl(item.photo_url);
    if (photo) {
      const img = node("img", null, "dial-thumb");
      img.src = photo;
      img.alt = `Dial photo for ${item.register_label}`;
      const photoLink = node("a", "Dial photo →");
      photoLink.href = photo;
      photoLink.target = "_blank";
      photoLink.rel = "noopener";
      links.append(img, photoLink);
    }
    card.append(head, chips, summary, links);
    list.append(card);
  }
  host.append(list);
}

function renderReviewQueue(queue, hasData) {
  const host = $("owner-review-list");
  host.replaceChildren();
  if (!queue || !queue.length) {
    host.append(node("p", hasData ? "No records waiting for review." : "no data yet", "empty-note"));
    return;
  }
  const wrap = node("div", null, "rev-list");
  for (const item of queue) {
    const row = node("div", null, "rev-item");
    const head = node("div", null, "rev-head");
    head.append(
      node("strong", `${item.register_label} · ${item.machine} (${item.station_name})`),
      node("span", "Needs review", "chip chip--warn"),
    );
    row.append(head, node("p", item.summary, "muted"));

    const photo = safePhotoUrl(item.photo_url);
    if (photo) {
      const links = node("div", null, "att-links");
      const img = node("img", null, "dial-thumb");
      img.src = photo;
      img.alt = `Dial photo for ${item.register_label}`;
      const photoLink = node("a", "View dial photo →");
      photoLink.href = photo;
      photoLink.target = "_blank";
      photoLink.rel = "noopener";
      links.append(img, photoLink);
      row.append(links);
    }

    const form = node("form", null, "rev-form");
    const label = node("label", "Reviewer name · सुपरवाइज़र नाम");
    const input = document.createElement("input");
    input.type = "text";
    input.name = "reviewer";
    input.required = true;
    input.maxLength = 60;
    input.placeholder = "e.g. Sunita";
    label.append(input);

    const acts = node("div", null, "rev-actions");
    const choices = item.has_dial
      ? [
          ["accept_spoken", item.spoken_value != null ? `Keep spoken (${item.spoken_value})` : "Keep spoken"],
          ...(item.dial_reading != null ? [["accept_dial", `Use dial (${item.dial_reading})`]] : []),
          ["reject", "Reject"],
        ]
      : [
          ["approve", "Approve · मंज़ूर"],
          ["reject", "Reject · अस्वीकार"],
        ];

    for (const [decision, text] of choices) {
      const btn = node("button", text, "btn btn--quiet");
      btn.type = "submit";
      btn.name = "decision";
      btn.value = decision;
      acts.append(btn);
    }

    const msg = node("p", "", "muted");
    msg.setAttribute("role", "status");

    form.addEventListener("submit", async event => {
      event.preventDefault();
      const reviewer = input.value.trim();
      if (!reviewer) {
        input.reportValidity();
        return;
      }
      const decision = event.submitter?.value;
      if (!decision) return;
      const buttons = [...form.querySelectorAll("button")];
      buttons.forEach(b => { b.disabled = true; });
      input.disabled = true;
      msg.textContent = "Saving review…";
      try {
        const endpoint = item.kind === "row"
          ? `/api/rows/${item.id}/review`
          : `/api/entries/${item.id}/review`;
        await fetchJson(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            decision,
            reviewer,
            ...(item.field_key ? { field_key: item.field_key } : {}),
          }),
        });
        await loadOwnerDashboard();
      } catch (err) {
        msg.textContent = err.message || "Could not save review.";
        buttons.forEach(b => { b.disabled = false; });
        input.disabled = false;
      }
    });

    form.append(label, acts, msg);
    row.append(form);
    wrap.append(row);
  }
  host.append(wrap);
}

function syncHandoverSelectors(data) {
  const stSel = $("handover-station");
  const regSel = $("handover-register");
  if (stSel) {
    const prev = stSel.value;
    stSel.replaceChildren();
    const allOpt = document.createElement("option");
    allOpt.value = "";
    allOpt.textContent = "All stations · सभी स्टेशन";
    stSel.append(allOpt);
    for (const s of data.stations || []) {
      const opt = document.createElement("option");
      opt.value = s.id;
      opt.textContent = s.name_hi ? `${s.name} · ${s.name_hi}` : s.name;
      stSel.append(opt);
    }
    if (prev && [...stSel.options].some(o => o.value === prev)) stSel.value = prev;
  }
  if (regSel) {
    const prev = regSel.value;
    regSel.replaceChildren();
    const allOpt = document.createElement("option");
    allOpt.value = "";
    allOpt.textContent = "All registers · सभी रजिस्टर";
    regSel.append(allOpt);
    for (const r of data.registers || []) {
      const opt = document.createElement("option");
      opt.value = r.id;
      opt.textContent = `${r.name_en} v${r.version}` + (r.name_hi ? ` · ${r.name_hi}` : "");
      regSel.append(opt);
    }
    if (prev && [...regSel.options].some(o => o.value === prev)) regSel.value = prev;
  }
}

async function loadOwnerDashboard() {
  $("owner-error").hidden = true;
  try {
    const [me, data] = await Promise.all([
      fetchJson("/api/auth/me").catch(() => null),
      fetchJson("/api/owner/summary"),
    ]);
    if (me?.factory?.name) {
      $("factory-label").textContent = me.factory.name;
    }
    renderCards(data);
    renderMachines(data.by_machine);
    renderAttention(data.needs_attention, data.has_data);
    renderReviewQueue(data.review_queue, data.has_data);
    syncHandoverSelectors(data);
    $("owner-status").textContent = `Updated · ${data.date}`;
  } catch (err) {
    $("owner-status").textContent = "Error";
    $("owner-error").textContent = err.message || "Could not load owner dashboard.";
    $("owner-error").hidden = false;
  }
}

// ---- Daily Owner Summary ----
const summaryLangBtns = Array.from(document.querySelectorAll("[data-summary-lang]"));
for (const btn of summaryLangBtns) {
  btn.addEventListener("click", () => {
    summaryLang = btn.dataset.summaryLang;
    for (const other of summaryLangBtns) other.setAttribute("aria-pressed", String(other === btn));
    summaryLines = [];
    $("daily-summary-result").hidden = true;
    $("daily-summary-lines").replaceChildren();
    $("daily-summary-source").textContent = "";
  });
}

$("daily-summary-btn").addEventListener("click", async () => {
  if (summaryBusy) return;
  summaryBusy = true;
  $("daily-summary-btn").disabled = true;
  $("daily-summary-result").hidden = true;
  $("daily-summary-lines").replaceChildren();
  $("daily-summary-status").textContent = "Writing daily summary…";
  try {
    const res = await fetchJson("/api/owner/daily-summary", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lang: summaryLang }),
    });
    summaryLines = res.lines || [];
    for (const line of summaryLines) {
      $("daily-summary-lines").append(node("li", line));
    }
    $("daily-summary-source").textContent = res.source === "model"
      ? "Numbers verified against today's combined factory records (model)."
      : "Built directly from today's combined factory records.";
    $("daily-summary-result").hidden = false;
    $("daily-summary-status").textContent = "Summary ready. Not sent anywhere automatically.";
  } catch (err) {
    $("daily-summary-status").textContent = err.message || "Could not write daily summary.";
  } finally {
    summaryBusy = false;
    $("daily-summary-btn").disabled = false;
  }
});

$("daily-summary-copy").addEventListener("click", async () => {
  if (!summaryLines.length) return;
  try {
    await navigator.clipboard.writeText(summaryLines.join("\n"));
    $("daily-summary-status").textContent = "Copied.";
  } catch {
    $("daily-summary-status").textContent = "Could not copy. Select the lines above.";
  }
});

$("refresh-owner").addEventListener("click", loadOwnerDashboard);

loadOwnerDashboard();
