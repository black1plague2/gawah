const $ = id => document.getElementById(id);
const node = (tag, text, cls) => {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  return el;
};
const pct = v => (v == null ? "no data yet" : `${(Number(v) * 100).toFixed(1)}%`);

let currentData = null;

async function fetchJson(url, options) {
  const res = await fetch(url, { cache: "no-store", ...options });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.message || `HTTP ${res.status}`);
  }
  return res.json();
}

function renderTable(containerId, headers, rows, emptyText = "no data yet") {
  const host = $(containerId);
  host.replaceChildren();
  if (!rows.length) {
    host.append(node("p", emptyText, "empty-note"));
    return;
  }
  const table = node("table", null, "t");
  const thead = node("thead");
  const hr = node("tr");
  for (const h of headers) hr.append(node("th", h));
  thead.append(hr);
  const tbody = node("tbody");
  for (const r of rows) {
    const tr = node("tr");
    for (const cell of r) tr.append(node("td", String(cell ?? "—")));
    tbody.append(tr);
  }
  table.append(thead, tbody);
  host.append(table);
}

function renderMetrics(data) {
  const m = data.metrics;
  const d = data.dial;
  if (!m.has_data) {
    $("kpi-first-try").textContent = "no data yet";
    $("kpi-attempts").textContent = "";
    $("kpi-median-s").textContent = "no data yet";
    $("kpi-saved").textContent = "";
    $("kpi-wow").textContent = "no data yet";
    $("kpi-wow-detail").textContent = "";
  } else {
    $("kpi-first-try").textContent = pct(m.first_try_accuracy);
    $("kpi-attempts").textContent = `${m.first_try_count} / ${m.total_attempts} attempts (${m.discarded_count} discarded)`;
    $("kpi-median-s").textContent = m.median_seconds_per_entry == null ? "no data yet" : `${m.median_seconds_per_entry} s`;
    $("kpi-saved").textContent = `${m.saved_attempts} saved`;
    const wow = m.week_over_week;
    if (wow.delta == null) {
      $("kpi-wow").textContent = wow.current_week.first_try_accuracy == null ? "no data yet" : pct(wow.current_week.first_try_accuracy);
      $("kpi-wow-detail").textContent = "Need prior week for comparison";
    } else {
      const sign = wow.delta >= 0 ? "+" : "";
      $("kpi-wow").textContent = `${sign}${(wow.delta * 100).toFixed(1)} pp`;
      $("kpi-wow-detail").textContent = `This week ${pct(wow.current_week.first_try_accuracy)} vs last ${pct(wow.previous_week.first_try_accuracy)}`;
    }
  }

  if (!d.total_checks) {
    $("kpi-dial-agree").textContent = "no data yet";
    $("kpi-dial-counts").textContent = "";
    $("kpi-dial-unread").textContent = "no data yet";
    $("kpi-dial-disagree").textContent = "";
  } else {
    $("kpi-dial-agree").textContent = pct(d.agreement_rate);
    $("kpi-dial-counts").textContent = `${d.match_count} / ${d.total_checks} dial checks`;
    $("kpi-dial-unread").textContent = pct(d.unreadable_rate);
    $("kpi-dial-disagree").textContent = `Disagreements: ${pct(d.disagreement_rate)}`;
  }

  const warnSection = $("camera-warnings");
  const warnList = $("camera-warn-list");
  warnList.replaceChildren();
  if (d.notes && d.notes.length) {
    warnSection.hidden = false;
    for (const note of d.notes) {
      warnList.append(node("li", note.message));
    }
  } else {
    warnSection.hidden = true;
  }

  renderTable(
    "by-field",
    ["Field", "Corrections", "Attempts", "Rate"],
    (m.by_field || []).map(x => [x.field, x.corrections, x.attempts, pct(x.correction_rate)])
  );
  renderTable(
    "by-worker",
    ["Worker", "Attempts", "First-try", "Correction rate"],
    (m.by_worker || []).map(x => [x.worker_id, x.attempts, pct(x.first_try_accuracy), pct(x.correction_rate)])
  );
  renderTable(
    "by-machine",
    ["Machine", "Attempts", "First-try", "Correction rate"],
    (m.by_machine || []).map(x => [x.machine, x.attempts, pct(x.first_try_accuracy), pct(x.correction_rate)])
  );
  renderTable(
    "dial-by-machine",
    ["Machine", "Checks", "Agreement", "Disagreement", "Unreadable"],
    (d.by_machine || []).map(x => [x.machine, x.total, pct(x.agreement_rate), pct(x.disagreement_rate), pct(x.unreadable_rate)])
  );
}

function renderPhrases(data) {
  const host = $("phrases-list");
  host.replaceChildren();
  const list = data.phrases || [];
  if (!list.length) {
    host.append(node("p", "no data yet", "empty-note"));
    return;
  }
  for (const ph of list) {
    const row = node("div", null, "phrase-row");
    const meta = node("div", null, "phrase-meta");
    const title = node("strong", `"${ph.phrase}" → ${ph.register_id}.${ph.field_key}` + (ph.target_value && ph.target_value !== ph.field_key ? ` = ${ph.target_value}` : ""));
    const detail = node("span", `Occurrences: ${ph.occurrences} · Status: ${ph.status}` + (ph.applied_version ? ` · v${ph.applied_version}` : ""), "muted");
    meta.append(title, detail);
    row.append(meta);
    if (ph.status === "suggested" || ph.status === "candidate") {
      const acts = node("div", null, "phrase-actions");
      const approveBtn = node("button", "Approve", "btn btn--primary btn--quiet");
      approveBtn.type = "button";
      approveBtn.addEventListener("click", () => handlePhraseAction(ph.id, "approve"));
      const rejectBtn = node("button", "Reject", "btn btn--quiet");
      rejectBtn.type = "button";
      rejectBtn.addEventListener("click", () => handlePhraseAction(ph.id, "reject"));
      acts.append(approveBtn, rejectBtn);
      row.append(acts);
    } else {
      row.append(node("span", ph.status, ph.status === "approved" ? "chip chip--seal" : "chip"));
    }
    host.append(row);
  }
}

async function handlePhraseAction(id, action) {
  const reviewer = $("phrase-reviewer").value.trim() || "supervisor";
  await fetchJson(`/api/accuracy/phrases/${id}/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reviewer }),
  });
  await loadDashboard();
}

function renderConsent(data) {
  const c = data.consent;
  $("consent-enabled").checked = !!c.enabled;
  $("consent-days").value = c.retention_days || 30;
  $("consent-person").value = c.agreed_by || "";
  $("consent-meta").textContent = c.enabled
    ? `Enabled by ${c.agreed_by} on ${c.agreed_at} · retention ${c.retention_days} days`
    : "Off by default. Audio is never stored without owner consent.";
}

function renderDialKnowledge(data) {
  const select = $("dial-field-select");
  const prev = select.value;
  select.replaceChildren();
  for (const df of data.dial_fields || []) {
    const opt = document.createElement("option");
    opt.value = `${df.register_id}:${df.field_key}`;
    opt.textContent = `${df.register_name} · ${df.label_en} (${df.field_key})`;
    select.append(opt);
  }
  if (prev) select.value = prev;
  syncDialFormInputs();
}

function syncDialFormInputs() {
  if (!currentData) return;
  const val = $("dial-field-select").value;
  if (!val) return;
  const [regId, fieldKey] = val.split(":");
  const dk = (currentData.dial_knowledge || []).find(k => k.register_id === regId && k.field_key === fieldKey);
  const df = (currentData.dial_fields || []).find(f => f.register_id === regId && f.field_key === fieldKey);
  $("dial-unit").value = dk?.unit || df?.unit || "";
  $("dial-min").value = dk?.gauge_min ?? df?.min ?? "";
  $("dial-max").value = dk?.gauge_max ?? df?.max ?? "";
  $("dial-notes").value = dk?.notes || "";
  $("dial-ref-reading").value = dk?.reference_reading ?? "";
}

function renderDialExamples(data) {
  renderTable(
    "dial-examples-list",
    ["Time", "Register", "Machine", "Spoken", "Dial", "Decision", "Labelled", "Reviewer"],
    (data.dial_examples || []).map(e => [
      e.created_at,
      `${e.register_id}.${e.field_key}`,
      e.machine || e.station_id,
      e.spoken_value ?? "—",
      e.dial_reading ?? "—",
      e.decision,
      e.labelled_reading ?? "—",
      e.reviewer,
    ])
  );
}

async function loadDashboard() {
  try {
    const data = await fetchJson("/api/accuracy/dashboard");
    currentData = data;
    renderMetrics(data);
    renderPhrases(data);
    renderConsent(data);
    renderDialKnowledge(data);
    renderDialExamples(data);
    $("accuracy-status").textContent = "Live data";
  } catch (err) {
    $("accuracy-status").textContent = err.message;
  }
}

$("refresh-btn").addEventListener("click", loadDashboard);
$("dial-field-select").addEventListener("change", syncDialFormInputs);

$("consent-form").addEventListener("submit", async e => {
  e.preventDefault();
  $("consent-status").textContent = "Saving…";
  try {
    await fetchJson("/api/accuracy/consent", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        enabled: $("consent-enabled").checked,
        retention_days: Number($("consent-days").value || 30),
        agreed_by: $("consent-person").value.trim(),
      }),
    });
    $("consent-status").textContent = "Saved.";
    await loadDashboard();
  } catch (err) {
    $("consent-status").textContent = err.message;
  }
});

$("purge-btn").addEventListener("click", async () => {
  $("consent-status").textContent = "Purging…";
  try {
    const res = await fetchJson("/api/accuracy/audio/purge", { method: "POST" });
    $("consent-status").textContent = `Purged ${res.purged} expired clip(s).`;
  } catch (err) {
    $("consent-status").textContent = err.message;
  }
});

$("dial-form").addEventListener("submit", async e => {
  e.preventDefault();
  const val = $("dial-field-select").value;
  if (!val) return;
  const [regId, fieldKey] = val.split(":");
  $("dial-status").textContent = "Saving…";
  try {
    const minRaw = $("dial-min").value;
    const maxRaw = $("dial-max").value;
    const refRaw = $("dial-ref-reading").value;
    await fetchJson(`/api/accuracy/dial/${encodeURIComponent(regId)}/${encodeURIComponent(fieldKey)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        gauge_min: minRaw === "" ? null : Number(minRaw),
        gauge_max: maxRaw === "" ? null : Number(maxRaw),
        unit: $("dial-unit").value.trim(),
        reference_reading: refRaw === "" ? null : Number(refRaw),
        notes: $("dial-notes").value.trim(),
      }),
    });
    const fileInput = $("dial-ref-file");
    if (fileInput.files && fileInput.files[0]) {
      if (refRaw === "") throw new Error("Enter the reference photo's known reading first.");
      const form = new FormData();
      form.append("file", fileInput.files[0]);
      form.append("reading", refRaw);
      if (minRaw !== "") form.append("gauge_min", minRaw);
      if (maxRaw !== "") form.append("gauge_max", maxRaw);
      form.append("unit", $("dial-unit").value.trim());
      await fetchJson(`/api/accuracy/dial/${encodeURIComponent(regId)}/${encodeURIComponent(fieldKey)}/reference`, {
        method: "POST",
        body: form,
      });
      fileInput.value = "";
    }
    $("dial-status").textContent = "Saved dial settings.";
    await loadDashboard();
  } catch (err) {
    $("dial-status").textContent = err.message;
  }
});

loadDashboard();
