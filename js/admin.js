const $ = (selector) => document.querySelector(selector);

const escapeHtml = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch],
  );

const dom = {
  refreshBtn: $('#refresh-metrics-btn'),
  updatedPill: $('#last-updated-pill'),
  alert: $('#admin-alert'),
  totalRev: $('#kpi-total-rev'),
  ticketRev: $('#kpi-ticket-rev'),
  extrasRev: $('#kpi-extras-rev'),
  occPct: $('#kpi-occ-pct'),
  occBar: $('#kpi-occ-bar'),
  occSeats: $('#kpi-occ-seats'),
  confirmedCount: $('#kpi-confirmed-count'),
  seatsSold: $('#kpi-seats-sold'),
  cancelledCount: $('#kpi-cancelled-count'),
  checkinRatio: $('#kpi-checkin-ratio'),
  checkinBar: $('#kpi-checkin-bar'),
  checkedIn: $('#kpi-checked-in'),
  unused: $('#kpi-unused'),
  showtimeList: $('#showtime-occupancy-list'),
  revenueSvgWrap: $('#revenue-svg-container'),
  showtimeSelect: $('#heatmap-showtime-select'),
  heatmapMount: $('#heatmap-svg-mount'),
  heatmapLegend: $('#heatmap-legend'),
  rowPopStrip: $('#row-popularity-strip'),
  tooltip: $('#heatmap-tooltip'),
  extrasList: $('#extras-sales-list'),
  ledgerBody: $('#bookings-ledger-body'),
};

let latestMetrics = null;
let selectedShowtimeScope = 'all';

function eur(value, symbol = '€') {
  return `${symbol}${Number(value || 0).toFixed(2)}`;
}

function renderKpis(data) {
  const sym = data.currency_symbol || '€';
  dom.totalRev.textContent = eur(data.total_revenue_eur, sym);
  dom.ticketRev.textContent = eur(data.ticket_revenue_eur, sym);
  dom.extrasRev.textContent = eur(data.extras_revenue_eur, sym);

  const occPct = Number(data.overall_occupancy_pct || 0);
  dom.occPct.textContent = `${occPct.toFixed(1)}%`;
  dom.occBar.style.width = `${Math.min(100, Math.max(0, occPct))}%`;
  dom.occSeats.textContent = `${Number(data.total_occupied_seats || 0).toLocaleString()} / ${Number(
    data.total_capacity_seats || 1320,
  ).toLocaleString()} seats occupied`;

  const confirmed = Number(data.confirmed_bookings || 0);
  const cancelled = Number(data.cancelled_bookings || 0);
  const checkedIn = Number(data.checked_in_tickets || 0);
  const unused = Number(data.unused_tickets || 0);

  dom.confirmedCount.textContent = `${confirmed} Confirmed`;
  dom.seatsSold.textContent = String(data.confirmed_seats_sold || 0);
  dom.cancelledCount.textContent = String(cancelled);

  dom.checkinRatio.textContent = `${checkedIn} / ${confirmed}`;
  const checkinPct = confirmed > 0 ? Math.round((checkedIn / confirmed) * 100) : 0;
  dom.checkinBar.style.width = `${checkinPct}%`;
  dom.checkedIn.textContent = String(checkedIn);
  dom.unused.textContent = String(unused);
}

function renderShowtimePerformance(data) {
  const sym = data.currency_symbol || '€';
  const list = data.showtimes || [];

  dom.showtimeList.innerHTML = list
    .map((st) => {
      const pct = Number(st.occupancy_pct || 0);
      const bookedCount = Array.isArray(st.booked_seat_ids) ? st.booked_seat_ids.length : 0;
      return `
        <div class="st-row">
          <div class="st-row__top">
            <span class="st-row__title">${escapeHtml(st.movie_short_title || st.movie_title)}</span>
            <span class="st-row__meta">
              <span class="badge badge--amber">${escapeHtml(st.format_label)}</span>
              <span>${escapeHtml(st.start_time)}</span>
            </span>
          </div>
          <div class="st-row__bar" aria-hidden="true">
            <span class="st-row__fill" style="width:${Math.min(100, Math.max(2, pct))}%"></span>
          </div>
          <div class="st-row__foot">
            <span>${st.occupied_seats} / ${st.total_seats} occupied (${pct.toFixed(1)}%) · ${bookedCount} live booked</span>
            <span class="st-row__rev">${eur(st.revenue_eur, sym)}</span>
          </div>
        </div>`;
    })
    .join('');

  renderRevenueSvgChart(list, sym);
}

function renderRevenueSvgChart(showtimes, sym) {
  const width = 540;
  const height = 270;
  const padLeft = 56;
  const padRight = 18;
  const padTop = 26;
  const padBottom = 56;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const maxRev = Math.max(20, ...showtimes.map((st) => Number(st.revenue_eur || 0)));
  const ticks = [0, 0.25, 0.5, 0.75, 1];

  const gridLines = ticks
    .map((t) => {
      const y = padTop + plotH * (1 - t);
      const labelVal = (maxRev * t).toFixed(0);
      return `
        <line x1="${padLeft}" y1="${y.toFixed(1)}" x2="${width - padRight}" y2="${y.toFixed(1)}"
          stroke="rgba(255,240,225,0.09)" stroke-dasharray="3 3" />
        <text x="${padLeft - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end"
          fill="rgba(245,239,232,0.46)" font-size="10.5">${escapeHtml(sym)}${labelVal}</text>`;
    })
    .join('');

  const slotW = showtimes.length ? plotW / showtimes.length : plotW;
  const barW = Math.min(54, slotW * 0.56);

  const bars = showtimes
    .map((st, idx) => {
      const rev = Number(st.revenue_eur || 0);
      const ratio = maxRev > 0 ? rev / maxRev : 0;
      const barH = rev > 0 ? Math.max(6, ratio * plotH) : 3;
      const cx = padLeft + slotW * (idx + 0.5);
      const x = cx - barW / 2;
      const y = padTop + plotH - barH;
      const shortName = String(st.movie_short_title || st.movie_title || st.showtime_id).slice(0, 14);
      const fill = rev > 0 ? 'url(#revBarGrad)' : 'rgba(255,240,225,0.14)';

      return `
        <g>
          <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${barH.toFixed(1)}"
            rx="6" fill="${fill}" />
          <text x="${cx.toFixed(1)}" y="${(y - 7).toFixed(1)}" text-anchor="middle"
            fill="#f6c76e" font-size="11" font-weight="700">${escapeHtml(eur(rev, sym))}</text>
          <text x="${cx.toFixed(1)}" y="${padTop + plotH + 18}" text-anchor="middle"
            fill="#f5efe8" font-size="10.5" font-weight="600">${escapeHtml(shortName)}</text>
          <text x="${cx.toFixed(1)}" y="${padTop + plotH + 33}" text-anchor="middle"
            fill="rgba(245,239,232,0.48)" font-size="9.5">${escapeHtml(st.start_time)} · ${escapeHtml(st.format_label)}</text>
        </g>`;
    })
    .join('');

  dom.revenueSvgWrap.innerHTML = `
    <svg class="revenue-svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="EUR revenue per showtime">
      <defs>
        <linearGradient id="revBarGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#ffbf6e" />
          <stop offset="100%" stop-color="#c89232" />
        </linearGradient>
      </defs>
      ${gridLines}
      ${bars}
    </svg>`;
}

function syncShowtimeDropdown(showtimes) {
  const existing = [...dom.showtimeSelect.options].map((o) => o.value);
  const desired = ['all', ...showtimes.map((s) => s.showtime_id)];
  if (existing.join('|') === desired.join('|')) return;

  dom.showtimeSelect.innerHTML = [
    '<option value="all">All Showtimes (5 Screenings)</option>',
    ...showtimes.map(
      (st) =>
        `<option value="${escapeHtml(st.showtime_id)}">${escapeHtml(st.start_time)} · ${escapeHtml(
          st.movie_short_title || st.movie_title,
        )} (${escapeHtml(st.format_label)})</option>`,
    ),
  ].join('');
  if (desired.includes(selectedShowtimeScope)) {
    dom.showtimeSelect.value = selectedShowtimeScope;
  } else {
    selectedShowtimeScope = 'all';
  }
}

function heatColorAll(occCount, maxShowtimes, bookedCount) {
  if (bookedCount > 0 && occCount >= maxShowtimes) return '#ffbf6e';
  const ratio = maxShowtimes > 0 ? occCount / maxShowtimes : 0;
  if (occCount === 0) return 'rgba(245, 239, 232, 0.11)';
  if (ratio <= 0.2) return '#4b3923';
  if (ratio <= 0.4) return '#7b5828';
  if (ratio <= 0.6) return '#ad7a2e';
  if (ratio <= 0.8) return '#db9d3e';
  return '#ffbf6e';
}

function renderSeatHeatmap(data) {
  const seats = data.seat_heatmap || [];
  const scope = selectedShowtimeScope;
  const perMap = data.per_showtime_seat_map?.[scope] || null;
  const occupiedSet = perMap ? new Set(perMap.occupied_seat_ids || []) : null;
  const bookedSet = perMap ? new Set(perMap.booked_seat_ids || []) : null;

  // Geometry: 12 rows A-L x 22 seats [4, 14, 4] with aisles after 4 and 18
  const svgW = 760;
  const svgH = 395;
  const startY = 74;
  const rowGap = 24.5;
  const seatW = 21;
  const seatH = 16.5;
  const pitch = 25.5;
  const aisleGap = 22;

  const colX = (number) => {
    const zeroIdx = number - 1;
    let offset = 78 + zeroIdx * pitch;
    if (number > 4) offset += aisleGap;
    if (number > 18) offset += aisleGap;
    return offset;
  };

  // Subtle curved row lift so the auditorium arc matches 0x7 Cinema's curved geometry
  const arcY = (rowIndex, number) => {
    const norm = (number - 11.5) / 10.5;
    return startY + rowIndex * rowGap + norm * norm * 6.5;
  };

  const rowLabels = Array.from({ length: 12 }, (_, rIdx) => {
    const letter = 'ABCDEFGHIJKL'[rIdx];
    const y = arcY(rIdx, 1) + 12;
    return `
      <text x="52" y="${y.toFixed(1)}" text-anchor="middle" fill="rgba(245,239,232,0.5)" font-size="11" font-weight="700">${letter}</text>
      <text x="${svgW - 34}" y="${y.toFixed(1)}" text-anchor="middle" fill="rgba(245,239,232,0.5)" font-size="11" font-weight="700">${letter}</text>`;
  }).join('');

  // Sweet-spot indicator box around F8..H15 (rows 5..7, seats 8..15)
  const sweetLeft = colX(8) - 5;
  const sweetRight = colX(15) + seatW + 5;
  const sweetTop = startY + 5 * rowGap - 5;
  const sweetBottom = startY + 7 * rowGap + seatH + 9;

  const seatRects = seats
    .map((seat) => {
      const x = colX(seat.number);
      const y = arcY(seat.row_index, seat.number);
      let fill;
      let stroke = 'rgba(255, 240, 225, 0.16)';
      let strokeW = '1';
      let stateLabel;

      if (scope === 'all') {
        fill = heatColorAll(seat.occupancy_count, seat.max_showtimes || 5, seat.booked_count);
        if (seat.booked_count > 0) {
          stroke = '#5fd394';
          strokeW = '1.6';
        }
        stateLabel = `Occupied in ${seat.occupancy_count} / ${seat.max_showtimes || 5} showtimes · ${seat.booked_count} confirmed booking${
          seat.booked_count === 1 ? '' : 's'
        }`;
      } else {
        const isBooked = bookedSet?.has(seat.seat_id);
        const isOccupied = occupiedSet?.has(seat.seat_id);
        if (isBooked) {
          fill = '#5fd394';
          stroke = '#b9f8d5';
          strokeW = '1.5';
          stateLabel = 'Confirmed Customer Booking (1)';
        } else if (isOccupied) {
          fill = '#d89b3c';
          stroke = 'rgba(246, 168, 76, 0.55)';
          stateLabel = 'Occupied (Pre-booked Seed)';
        } else {
          fill = 'rgba(245, 239, 232, 0.11)';
          stateLabel = 'Available (0 bookings)';
        }
      }

      return `<rect class="hm-seat" tabindex="0"
        x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${seatW}" height="${seatH}" rx="4.2"
        fill="${fill}" stroke="${stroke}" stroke-width="${strokeW}"
        data-seat-id="${escapeHtml(seat.seat_id)}"
        data-tier="${escapeHtml(seat.tier_label)}"
        data-score="${escapeHtml(seat.comfort_score)}"
        data-booked="${escapeHtml(seat.booked_count)}"
        data-occ="${escapeHtml(seat.occupancy_count)}"
        data-state="${escapeHtml(stateLabel)}"
        aria-label="Seat ${escapeHtml(seat.seat_id)}, ${escapeHtml(seat.tier_label)}, ${escapeHtml(stateLabel)}" />`;
    })
    .join('');

  dom.heatmapMount.innerHTML = `
    <svg class="heatmap-svg" viewBox="0 0 ${svgW} ${svgH}" role="group" aria-label="264-seat cinema occupancy heatmap">
      <path d="M 115 28 Q ${svgW / 2} 6 ${svgW - 97} 28" fill="none" stroke="rgba(246,168,76,0.38)" stroke-width="7" stroke-linecap="round" />
      <path d="M 115 28 Q ${svgW / 2} 6 ${svgW - 97} 28" fill="none" stroke="#f5efe8" stroke-width="2.2" stroke-linecap="round" />
      <text x="${svgW / 2 + 9}" y="44" text-anchor="middle" fill="rgba(245,239,232,0.48)" font-size="9.5" letter-spacing="4">12M CURVED LASER SCREEN</text>
      <rect x="${sweetLeft.toFixed(1)}" y="${sweetTop.toFixed(1)}"
        width="${(sweetRight - sweetLeft).toFixed(1)}" height="${(sweetBottom - sweetTop).toFixed(1)}"
        rx="8" fill="rgba(246,168,76,0.04)" stroke="rgba(246,168,76,0.4)" stroke-dasharray="4 3" />
      ${rowLabels}
      ${seatRects}
    </svg>`;

  if (scope === 'all') {
    dom.heatmapLegend.innerHTML = `
      <div class="heatmap-scale">
        <span class="scale-chip"><i class="scale-swatch" style="background:rgba(245,239,232,0.11)"></i>0/5 Free</span>
        <span class="scale-chip"><i class="scale-swatch" style="background:#4b3923"></i>1/5</span>
        <span class="scale-chip"><i class="scale-swatch" style="background:#7b5828"></i>2/5</span>
        <span class="scale-chip"><i class="scale-swatch" style="background:#ad7a2e"></i>3/5</span>
        <span class="scale-chip"><i class="scale-swatch" style="background:#db9d3e"></i>4/5</span>
        <span class="scale-chip"><i class="scale-swatch" style="background:#ffbf6e"></i>5/5 Peak</span>
        <span class="scale-chip"><i class="scale-swatch" style="background:#ad7a2e;border:2px solid #5fd394"></i>Live Confirmed Booking</span>
      </div>
      <span>Dashed gold zone: Sweet Spot (F8–H15)</span>`;
  } else {
    dom.heatmapLegend.innerHTML = `
      <div class="heatmap-scale">
        <span class="scale-chip"><i class="scale-swatch" style="background:rgba(245,239,232,0.11)"></i>Available</span>
        <span class="scale-chip"><i class="scale-swatch" style="background:#d89b3c"></i>Seeded Occupied</span>
        <span class="scale-chip"><i class="scale-swatch" style="background:#5fd394"></i>Confirmed Customer Booking</span>
      </div>
      <span>Showing: ${escapeHtml(perMap?.movie_title || scope)}</span>`;
  }

  dom.rowPopStrip.innerHTML = (data.row_popularity || [])
    .map(
      (r) => `
      <div class="row-pop-pill">
        <strong>Row ${escapeHtml(r.row)}</strong>
        <span>${Number(r.occupancy_pct || 0).toFixed(0)}%</span>
      </div>`,
    )
    .join('');

  wireHeatmapTooltips();
}

function wireHeatmapTooltips() {
  const showTip = (el, clientX, clientY) => {
    const sid = el.dataset.seatId;
    const tier = el.dataset.tier;
    const score = el.dataset.score;
    const stateDesc = el.dataset.state;
    const booked = el.dataset.booked;

    dom.tooltip.innerHTML = `
      <div class="heatmap-tooltip__id">Seat ${escapeHtml(sid)} · ${escapeHtml(tier)}</div>
      <div class="heatmap-tooltip__meta">Comfort score: ${escapeHtml(score)} / 99</div>
      <div>${escapeHtml(stateDesc)}</div>
      <div class="heatmap-tooltip__meta">Total confirmed bookings: ${escapeHtml(booked)}</div>`;
    dom.tooltip.hidden = false;

    const pad = 14;
    const rect = dom.tooltip.getBoundingClientRect();
    let left = clientX + pad;
    let top = clientY - rect.height - 10;
    if (left + rect.width > window.innerWidth - 10) left = window.innerWidth - rect.width - 10;
    if (top < 10) top = clientY + pad;
    dom.tooltip.style.left = `${Math.max(8, left)}px`;
    dom.tooltip.style.top = `${Math.max(8, top)}px`;
  };

  const hideTip = () => {
    dom.tooltip.hidden = true;
  };

  dom.heatmapMount.querySelectorAll('.hm-seat').forEach((seatEl) => {
    seatEl.addEventListener('pointerenter', (e) => showTip(seatEl, e.clientX, e.clientY));
    seatEl.addEventListener('pointermove', (e) => showTip(seatEl, e.clientX, e.clientY));
    seatEl.addEventListener('pointerleave', hideTip);
    seatEl.addEventListener('focus', () => {
      const box = seatEl.getBoundingClientRect();
      showTip(seatEl, box.left + box.width / 2, box.top);
    });
    seatEl.addEventListener('blur', hideTip);
  });
}

function renderExtrasSales(data) {
  const sym = data.currency_symbol || '€';
  const items = data.extras_sales || [];
  const maxQty = Math.max(1, ...items.map((i) => Number(i.quantity_sold || 0)));

  dom.extrasList.innerHTML = items
    .map((item) => {
      const qty = Number(item.quantity_sold || 0);
      const pct = qty > 0 ? Math.max(6, Math.round((qty / maxQty) * 100)) : 0;
      const catLabel = item.category === 'drink' ? 'Cold Drink' : 'Snack Combo';
      return `
        <div class="extra-stat">
          <div class="extra-stat__top">
            <span class="extra-stat__name">${escapeHtml(item.name)}</span>
            <span class="extra-stat__rev">${eur(item.revenue_eur, sym)}</span>
          </div>
          <div class="extra-stat__sub">
            <span>${catLabel} · ${eur(item.unit_price_eur, sym)} each</span>
            <span><strong>${qty}</strong> sold</span>
          </div>
          <div class="kpi-meter" aria-hidden="true">
            <span class="kpi-meter__fill" style="width:${pct}%"></span>
          </div>
        </div>`;
    })
    .join('');
}

function gateBadgeHtml(booking) {
  if (booking.status === 'cancelled') {
    return '<span class="badge badge--violet">CANCELLED</span>';
  }
  if (booking.ticket_status === 'used') {
    return '<span class="badge badge--emerald">CHECKED IN</span>';
  }
  return '<span class="badge badge--amber">UNUSED</span>';
}

function bookingStatusBadgeHtml(booking) {
  if (booking.status === 'cancelled') {
    return '<span class="badge badge--slate">CANCELLED</span>';
  }
  return '<span class="badge badge--emerald">CONFIRMED</span>';
}

function renderBookingsLedger(data) {
  const sym = data.currency_symbol || '€';
  const rows = data.recent_bookings || [];

  if (!rows.length) {
    dom.ledgerBody.innerHTML = `
      <tr>
        <td colspan="8" class="empty-cell">
          No customer bookings recorded yet — reserve seats in the <a href="/auditorium" style="color:var(--amber);text-decoration:underline">3D Hall</a> to populate live telemetry.
        </td>
      </tr>`;
    return;
  }

  dom.ledgerBody.innerHTML = rows
    .map((b) => {
      const seatsText = Array.isArray(b.seats) ? b.seats.join(', ') : '';
      const verifyHref = b.verify_url || '/verify';
      return `
        <tr>
          <td><span class="code-mono">${escapeHtml(b.ticket_code)}</span></td>
          <td>${escapeHtml(b.customer_name)}</td>
          <td>
            <div>${escapeHtml(b.movie_title)}</div>
            <div style="font-size:0.75rem;color:var(--text-muted)">${escapeHtml(b.start_time)} · ${escapeHtml(b.format_label)}</div>
          </td>
          <td><strong>${escapeHtml(seatsText)}</strong></td>
          <td><strong>${eur(b.total_eur, sym)}</strong></td>
          <td>${bookingStatusBadgeHtml(b)}</td>
          <td>${gateBadgeHtml(b)}</td>
          <td>
            <a class="table-btn" href="${escapeHtml(verifyHref)}">Verify →</a>
          </td>
        </tr>`;
    })
    .join('');
}

async function fetchAndRenderMetrics() {
  dom.refreshBtn.disabled = true;
  dom.alert.hidden = true;
  try {
    const response = await fetch('/api/admin/metrics', { cache: 'no-store' });
    if (response.status === 401) {
      window.location.href = '/admin/login';
      return;
    }
    if (!response.ok) {
      throw new Error(`HTTP ${response.status} while loading /api/admin/metrics`);
    }
    const data = await response.json();
    latestMetrics = data;

    renderKpis(data);
    renderShowtimePerformance(data);
    syncShowtimeDropdown(data.showtimes || []);
    renderSeatHeatmap(data);
    renderExtrasSales(data);
    renderBookingsLedger(data);

    const ts = data.generated_at ? new Date(data.generated_at).toLocaleTimeString() : new Date().toLocaleTimeString();
    dom.updatedPill.textContent = `Live snapshot · ${ts}`;
  } catch (err) {
    dom.alert.textContent = err.message || 'Unable to load box office metrics.';
    dom.alert.hidden = false;
  } finally {
    dom.refreshBtn.disabled = false;
  }
}

dom.refreshBtn.addEventListener('click', () => fetchAndRenderMetrics());
dom.showtimeSelect.addEventListener('change', () => {
  selectedShowtimeScope = dom.showtimeSelect.value || 'all';
  if (latestMetrics) renderSeatHeatmap(latestMetrics);
});

fetchAndRenderMetrics();
