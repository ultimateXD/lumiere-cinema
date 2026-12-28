const $ = (selector) => document.querySelector(selector);

const escapeHtml = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch],
  );

const dom = {
  runBtn: $('#run-race-btn'),
  metaPill: $('#race-meta-pill'),
  alert: $('#race-alert'),
  created: $('#race-kpi-created'),
  winner: $('#race-kpi-winner'),
  conflicts: $('#race-kpi-conflicts'),
  doubleBookings: $('#race-kpi-double'),
  records: $('#race-kpi-records'),
  invariantVal: $('#race-kpi-invariant'),
  invariantBadge: $('#race-invariant-badge'),
  sandboxNote: $('#race-kpi-sandbox'),
  tbody: $('#race-results-body'),
};

let runCount = 0;

function statusBadge(item) {
  if (item.http_status === 201) {
    return '<span class="badge badge--emerald">201 CREATED</span>';
  }
  if (item.http_status === 409) {
    return '<span class="badge badge--amber">409 CONFLICT</span>';
  }
  return `<span class="badge badge--crimson">${escapeHtml(item.http_status)} ERROR</span>`;
}

function renderReport(data) {
  runCount += 1;
  const passed = Boolean(data.passed);
  const doubleCount = data.double_booking ? Math.max(1, Number(data.unique_booking_records || 0) - 1) : 0;

  dom.created.textContent = String(data.created ?? 0);
  dom.winner.textContent = data.winner_ticket_code
    ? `Winner: Client ${data.winner_client} (${data.winner_ticket_code})`
    : 'Winner: None';

  dom.conflicts.textContent = String(data.conflicts ?? 0);
  dom.doubleBookings.textContent = String(doubleCount);
  dom.records.textContent = `Persisted F11 records on disk: ${data.unique_booking_records}`;

  dom.invariantVal.textContent = passed ? 'PASS' : 'FAIL';
  dom.invariantBadge.className = passed ? 'badge badge--emerald' : 'badge badge--crimson';
  dom.invariantBadge.textContent = passed ? 'INVARIANT PASS' : 'INVARIANT FAIL';
  dom.sandboxNote.textContent = data.sandbox_cleaned_up
    ? 'Sandbox directory verified & cleaned up'
    : 'Sandbox isolated';

  dom.metaPill.textContent = `Run #${runCount} · ${data.attempts} threads · ${Number(
    data.total_elapsed_ms || 0,
  ).toFixed(1)} ms total`;

  const results = data.results || [];
  const maxMs = Math.max(1, ...results.map((r) => Number(r.elapsed_ms || 0)));

  dom.tbody.innerHTML = results
    .map((r) => {
      const isWinner = r.http_status === 201;
      const ms = Number(r.elapsed_ms || 0);
      const pct = Math.max(8, Math.round((ms / maxMs) * 100));
      const detail = isWinner
        ? `<span class="code-mono">${escapeHtml(r.ticket_code)}</span> · Reserved seat ${escapeHtml(
            data.target_seat,
          )}`
        : escapeHtml(r.message || 'Seat conflict rejected');

      return `
        <tr class="${isWinner ? 'is-winner' : ''}">
          <td><strong>${escapeHtml(r.client_label || `Client ${r.client_id}`)}</strong></td>
          <td>${statusBadge(r)}</td>
          <td>${detail}</td>
          <td>
            <div class="timing-cell">
              <span>${ms.toFixed(2)} ms</span>
              <span class="timing-bar" aria-hidden="true">
                <span class="timing-bar__fill" style="width:${pct}%"></span>
              </span>
            </div>
          </td>
        </tr>`;
    })
    .join('');
}

async function triggerRace() {
  dom.runBtn.disabled = true;
  dom.alert.hidden = true;
  const labelEl = dom.runBtn.querySelector('span');
  const prevText = labelEl.textContent;
  labelEl.textContent = 'Running 8-Thread Barrier…';

  try {
    const response = await fetch('/api/race-test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({}),
      cache: 'no-store',
    });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status} from /api/race-test`);
    }
    const report = await response.json();
    renderReport(report);
  } catch (err) {
    dom.alert.textContent = err.message || 'Race test request failed.';
    dom.alert.hidden = false;
  } finally {
    labelEl.textContent = prevText;
    dom.runBtn.disabled = false;
  }
}

dom.runBtn.addEventListener('click', triggerRace);
