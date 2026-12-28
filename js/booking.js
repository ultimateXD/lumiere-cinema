import { api } from './api.js';

// The 3-step booking UI inside the 3D auditorium:
// Step 1 (3D Seats panel) -> Step 2 (Drinks & Extras modal) -> Step 3 (Signed E-Ticket modal),
// plus the showtime bar and "My bookings" drawer.

const $ = (selector) => document.querySelector(selector);

export const escapeHtml = (value) =>
  String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

// Fallback catalog matching modules/pricing.py until GET /api/pricing responds.
const DEFAULT_EXTRAS = [
  {
    id: 'cola_large',
    name: 'Large Soft Drink',
    description: 'Ice-cold 750ml dark cola served over crystal ice',
    price: 4.0,
    category: 'drink',
    image_url: '/assets/extras/cola.jpg',
  },
  {
    id: 'slush_berry',
    name: 'Frozen Berry Slush',
    description: 'Sub-zero wild berry & blackcurrant crushed ice slush',
    price: 5.0,
    category: 'drink',
    image_url: '/assets/extras/slush.jpg',
  },
  {
    id: 'mineral_water',
    name: 'Chilled Mineral Water',
    description: '500ml still alpine spring water served chilled',
    price: 2.5,
    category: 'drink',
    image_url: '/assets/extras/water.jpg',
  },
  {
    id: 'popcorn_drink',
    name: 'Popcorn & Drink',
    description: 'Large buttered popcorn + 500ml craft soda',
    price: 7.5,
    category: 'combo',
    image_url: '/assets/extras/popcorn.jpg',
  },
  {
    id: 'nachos_deluxe',
    name: 'Nachos Deluxe',
    description: 'Warm tortilla chips with aged cheddar, salsa & jalapeños',
    price: 8.5,
    category: 'combo',
    image_url: '/assets/extras/nachos.jpg',
  },
  {
    id: 'couple_combo',
    name: 'Couple Combo',
    description: 'Jumbo shared popcorn + 2 large drinks + chocolate bites',
    price: 14.0,
    category: 'combo',
    image_url: '/assets/extras/couple.jpg',
  },
];

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const MAX_EXTRA_QTY = 10;

export class Booking {
  constructor({ onSubmit, onOpenBookings, onCancel }) {
    this.handlers = { onSubmit, onOpenBookings, onCancel };
    this.symbol = '€';
    this.catalogItems = DEFAULT_EXTRAS;
    this.quantities = new Map();
    this.selection = { showtimeId: null, seatIds: [] };
    this.quote = null;
    this.loading = false;
    this.busy = false;
    this.quoteToken = 0;
    this.quoteTimer = null;
    this.focusBack = new Map();

    this.dom = {
      bar: $('.showtimes'),
      activeShowtime: $('.showtimes__active'),
      mine: $('.showtimes__mine'),
      seatEmpty: $('.seatinfo__empty'),
      seatBody: $('.seatinfo__body'),
      seatName: $('.seatinfo__name'),
      seatStatus: $('.seatinfo__status'),
      seatTier: $('.seatinfo__tier'),
      seatPrice: $('.seatinfo__price'),
      seatScore: $('.seatinfo__score'),
      seatLabel: $('.seatinfo__label'),
      seatBar: $('.seatinfo__bar i'),
      count: $('.tickets__count'),
      total: $('.tickets__total'),
      continueBtn: $('.tickets__continue'),
      panelAlert: $('.tickets__panel-alert'),
      extras: $('.extras-modal'),
      extrasClose: $('.extras-modal__close'),
      extrasBack: $('.extras-btn--back'),
      extrasSkip: $('.extras-btn--skip'),
      drinksGrid: $('.extras-cards--drinks'),
      combosGrid: $('.extras-cards--combos'),
      quote: $('.quote'),
      form: $('.checkout'),
      name: $('.checkout__name'),
      email: $('.checkout__email'),
      modalAlert: $('.extras-modal__alert'),
      book: $('.tickets__book'),
      ticket: $('.eticket'),
      ticketBody: $('.eticket__body'),
      ticketClose: $('.eticket__close'),
      drawer: $('.drawer'),
      drawerScrim: $('.drawer-scrim'),
      drawerList: $('.drawer__list'),
      drawerState: $('.drawer__state'),
      drawerClose: $('.drawer__close'),
    };

    this.dom.continueBtn.addEventListener('click', () => this.openExtras());
    this.dom.extrasClose.addEventListener('click', () => this.closeExtras());
    this.dom.extrasBack.addEventListener('click', () => this.closeExtras());
    this.dom.extras.addEventListener('click', (event) => {
      if (event.target === this.dom.extras && !this.busy) this.closeExtras();
    });

    this.dom.extrasSkip.addEventListener('click', () => {
      if (this.busy || !this.selection.showtimeId || !this.selection.seatIds.length) return;
      const hadExtras = this.hasSelectedExtras();
      this.clearSnacks();
      const viewer = this.readForm();
      if (!viewer) {
        if (hadExtras) this.requestQuote();
        if (!this.dom.name.value.trim()) {
          this.showAlert(
            hadExtras
              ? 'Extras cleared to €0.00 — enter customer name above to issue your e-ticket.'
              : 'Extras skipped — enter customer name above to issue your e-ticket.',
          );
        }
        return;
      }
      clearTimeout(this.quoteTimer);
      this.quoteToken += 1;
      this.loading = false;
      if (this.quote && hadExtras) {
        this.quote = {
          ...this.quote,
          snack_items: [],
          snacks_subtotal: 0,
          subtotal: this.quote.seats_subtotal,
          total: this.quote.seats_subtotal,
        };
      }
      this.renderQuote();
      this.handlers.onSubmit();
    });

    this.dom.form.addEventListener('submit', (event) => {
      event.preventDefault();
      if (!this.dom.book.disabled) this.handlers.onSubmit();
    });

    this.dom.mine.addEventListener('click', () => this.handlers.onOpenBookings());
    this.dom.ticketClose.addEventListener('click', () => this.close(this.dom.ticket));
    this.dom.ticket.addEventListener('click', (event) => event.target === this.dom.ticket && this.close(this.dom.ticket));
    this.dom.drawerClose.addEventListener('click', () => this.closeDrawer());
    this.dom.drawerScrim.addEventListener('click', () => this.closeDrawer());

    this.mountDrawerToolsNav();
    this.setSnacks(DEFAULT_EXTRAS);
    this.renderQuote();
  }

  mountDrawerToolsNav() {
    const drawerHead = this.dom.drawer?.querySelector('.drawer__head');
    if (!drawerHead || drawerHead.querySelector('.drawer__nav')) return;
    const titleEl = drawerHead.querySelector('.drawer__title');
    const wrap = document.createElement('div');
    wrap.className = 'drawer__title-group';
    if (titleEl) {
      drawerHead.insertBefore(wrap, titleEl);
      wrap.appendChild(titleEl);
    } else {
      drawerHead.prepend(wrap);
    }
    const nav = document.createElement('nav');
    nav.className = 'drawer__nav';
    nav.setAttribute('aria-label', 'Cinema operations links');
    nav.innerHTML = `
      <a class="drawer__nav-link" href="/admin">Ops Dashboard</a>
      <span class="drawer__nav-sep" aria-hidden="true">·</span>
      <a class="drawer__nav-link" href="/demo/race">Race Test</a>
      <span class="drawer__nav-sep" aria-hidden="true">·</span>
      <a class="drawer__nav-link" href="/verify" target="_blank" rel="noopener">Gate Verifier</a>`;
    wrap.appendChild(nav);
  }

  hasSelectedExtras() {
    for (const qty of this.quantities.values()) {
      if (qty > 0) return true;
    }
    return false;
  }

  syncSkipButtonLabel() {
    if (!this.dom.extrasSkip) return;
    const active = this.hasSelectedExtras();
    this.dom.extrasSkip.textContent = active ? 'Clear & Skip Extras' : 'Skip Extras';
    this.dom.extrasSkip.classList.toggle('has-extras', active);
  }

  money(value, symbol = this.symbol) {
    return `${symbol}${Number(value).toFixed(2)}`;
  }

  // ---- Active screening badge ----

  setActiveScreening(showtime) {
    const el = this.dom.activeShowtime;
    if (!el) return;
    if (!showtime) {
      el.hidden = true;
      el.replaceChildren();
      delete el.dataset.id;
      el.removeAttribute('title');
      return;
    }
    el.hidden = false;
    el.dataset.id = showtime.id;
    el.title = `${showtime.movie_title} · ${showtime.date_label} ${showtime.start_time} · ${showtime.hall_name}`;
    const title = showtime.movie_short_title || showtime.movie_title;
    el.innerHTML = `
      <span class="showtime__time">${escapeHtml(showtime.start_time)}</span>
      <span class="showtime__sep" aria-hidden="true">·</span>
      <span class="showtime__title">${escapeHtml(title)}</span>
      <span class="showtime__sep" aria-hidden="true">·</span>
      <span class="showtime__format${showtime.supports_4d ? ' is-4d' : ''}">${escapeHtml(showtime.format)}</span>
      <span class="showtime__sep" aria-hidden="true">·</span>
      <span class="showtime__seats"></span>`;
    if (showtime.availability) {
      this.setAvailability(showtime.id, showtime.availability.available_seats_count);
    }
  }

  setAvailability(id, available) {
    const el = this.dom.activeShowtime;
    if (!el || (id && el.dataset.id !== id)) return;
    const seats = el.querySelector('.showtime__seats');
    if (seats) seats.textContent = `${available} left`;
  }

  // ---- Seat hover / selection details ----

  showSeat(details) {
    this.dom.seatEmpty.hidden = !!details;
    this.dom.seatBody.hidden = !details;
    if (!details) return;
    this.dom.seatName.textContent = details.name;
    this.dom.seatStatus.textContent = details.status;
    this.dom.seatStatus.dataset.state = details.state;
    this.dom.seatTier.textContent = details.tier;
    this.dom.seatPrice.textContent = this.money(details.price);
    const scored = Number.isFinite(details.score);
    this.dom.seatScore.textContent = scored ? details.score : '–';
    this.dom.seatLabel.textContent = details.comfort || 'View score';
    this.dom.seatBar.style.transform = `scaleX(${scored ? details.score / 100 : 0})`;
  }

  // ---- Step 2: Drinks & Combos Catalog ----

  setSnacks(list, symbol) {
    if (symbol) this.symbol = symbol;
    this.catalogItems = list?.length ? list : DEFAULT_EXTRAS;
    const drinks = this.catalogItems.filter((item) => item.category === 'drink');
    const combos = this.catalogItems.filter((item) => item.category !== 'drink');

    this.dom.drinksGrid.replaceChildren(...drinks.map((item) => this.buildExtraCard(item)));
    this.dom.combosGrid.replaceChildren(...combos.map((item) => this.buildExtraCard(item)));
    this.syncSkipButtonLabel();
  }

  buildExtraCard(item) {
    const card = document.createElement('div');
    const qty = this.quantities.get(item.id) || 0;
    card.className = `extra-card${qty > 0 ? ' is-selected' : ''}`;
    card.dataset.id = item.id;
    const imgSrc = item.image_url || '/assets/extras/popcorn.jpg';

    card.innerHTML = `
      <div class="extra-card__photo">
        <img src="${escapeHtml(imgSrc)}" alt="${escapeHtml(item.name)}" loading="lazy" />
      </div>
      <div class="extra-card__body">
        <div class="extra-card__top">
          <h4 class="extra-card__name">${escapeHtml(item.name)}</h4>
          <span class="extra-card__price">${this.money(item.price)}</span>
        </div>
        <p class="extra-card__desc">${escapeHtml(item.description || '')}</p>
        <div class="extra-stepper" role="group" aria-label="Quantity for ${escapeHtml(item.name)}">
          <button class="extra-stepper__btn extra-stepper__dec" type="button" aria-label="Remove one ${escapeHtml(item.name)}" ${qty === 0 ? 'disabled' : ''}>−</button>
          <span class="extra-stepper__qty" aria-live="polite">${qty}</span>
          <button class="extra-stepper__btn extra-stepper__inc" type="button" aria-label="Add one ${escapeHtml(item.name)}" ${qty >= MAX_EXTRA_QTY ? 'disabled' : ''}>+</button>
        </div>
      </div>`;

    const decBtn = card.querySelector('.extra-stepper__dec');
    const incBtn = card.querySelector('.extra-stepper__inc');

    decBtn.addEventListener('click', () => this.adjustQuantity(item.id, -1));
    incBtn.addEventListener('click', () => this.adjustQuantity(item.id, 1));
    return card;
  }

  adjustQuantity(id, delta) {
    const current = this.quantities.get(id) || 0;
    const next = Math.max(0, Math.min(MAX_EXTRA_QTY, current + delta));
    if (next === current) return;
    if (next === 0) this.quantities.delete(id);
    else this.quantities.set(id, next);
    this.syncExtraCardUI(id);
    this.syncSkipButtonLabel();
    this.requestQuote();
  }

  syncExtraCardUI(id) {
    const card = this.dom.extras.querySelector(`.extra-card[data-id="${CSS.escape(id)}"]`);
    if (!card) return;
    const qty = this.quantities.get(id) || 0;
    card.classList.toggle('is-selected', qty > 0);
    const qtyEl = card.querySelector('.extra-stepper__qty');
    const decBtn = card.querySelector('.extra-stepper__dec');
    const incBtn = card.querySelector('.extra-stepper__inc');
    if (qtyEl) qtyEl.textContent = String(qty);
    if (decBtn) decBtn.disabled = qty === 0;
    if (incBtn) incBtn.disabled = qty >= MAX_EXTRA_QTY;
  }

  snackIds() {
    const payload = [];
    for (const [id, quantity] of this.quantities.entries()) {
      if (quantity > 0) payload.push({ id, quantity });
    }
    return payload;
  }

  clearSnacks() {
    this.quantities.clear();
    this.dom.extras?.querySelectorAll('.extra-card').forEach((card) => {
      card.classList.remove('is-selected');
      const qtyEl = card.querySelector('.extra-stepper__qty');
      const decBtn = card.querySelector('.extra-stepper__dec');
      const incBtn = card.querySelector('.extra-stepper__inc');
      if (qtyEl) qtyEl.textContent = '0';
      if (decBtn) decBtn.disabled = true;
      if (incBtn) incBtn.disabled = false;
    });
    this.syncSkipButtonLabel();
  }

  openExtras() {
    if (!this.selection.seatIds.length || !this.selection.showtimeId) return;
    this.hideAlert();
    this.open(this.dom.extras, this.dom.name);
  }

  closeExtras() {
    if (this.busy) return;
    this.close(this.dom.extras);
  }

  // ---- Live Server Quote (POST /api/quote) ----

  setSelection(showtimeId, seatIds) {
    const same = showtimeId === this.selection.showtimeId && seatIds.join() === this.selection.seatIds.join();
    this.selection = { showtimeId, seatIds };
    if (!seatIds.length && this.isOpen(this.dom.extras)) {
      this.close(this.dom.extras);
    }
    if (!same) this.requestQuote();
  }

  requestQuote() {
    clearTimeout(this.quoteTimer);
    const token = ++this.quoteToken;
    const { showtimeId, seatIds } = this.selection;
    if (!showtimeId || !seatIds.length) {
      this.quote = null;
      this.loading = false;
      this.renderQuote();
      return;
    }
    this.loading = true;
    this.renderQuote();
    this.quoteTimer = setTimeout(async () => {
      try {
        const quote = await api.quote({
          showtime_id: showtimeId,
          seat_ids: seatIds,
          snacks: this.snackIds(),
        });
        if (token !== this.quoteToken) return;
        this.quote = quote;
        if (quote.currency_symbol) this.symbol = quote.currency_symbol;
      } catch (error) {
        if (token !== this.quoteToken) return;
        this.quote = null;
        this.showAlert(`Couldn't price your selection: ${error.message}`);
      }
      this.loading = false;
      this.renderQuote();
    }, 90);
  }

  renderQuote() {
    const count = this.selection.seatIds.length;
    const quote = this.quote;

    // Step 1 panel summary: selected seat count + seat subtotal
    this.dom.count.textContent = count ? `${count} seat${count > 1 ? 's' : ''} selected` : 'No seats selected';
    this.dom.total.textContent = count
      ? (quote && !this.loading ? this.money(quote.seats_subtotal) : 'Pricing…')
      : this.money(0);

    // Step 2 live itemized server quote
    if (quote) {
      const row = (label, value, extra = '') =>
        `<div class="quote__row${extra}"><dt>${label}</dt><dd>${value}</dd></div>`;
      this.dom.quote.innerHTML = [
        ...quote.seat_items.map((s) => row(`Seat ${escapeHtml(s.seat_id)} · ${escapeHtml(s.tier_label)}`, this.money(s.base_price))),
        quote.format_surcharge_total > 0
          ? row(`${escapeHtml(quote.format)} surcharge × ${quote.seat_count}`, this.money(quote.format_surcharge_total))
          : '',
        row('Seats subtotal', this.money(quote.seats_subtotal), ' quote__row--subtotal'),
        ...(quote.snack_items.length
          ? quote.snack_items.map((s) => row(`${escapeHtml(s.name)} × ${s.quantity}`, this.money(s.line_total), ' quote__row--snack'))
          : [row('Drinks & extras', 'None added', ' quote__row--muted')]),
        row('Total due', this.money(quote.total), ' quote__row--total'),
      ].join('');
    } else {
      this.dom.quote.innerHTML = count
        ? '<div class="quote__row"><dt>Calculating server quote…</dt><dd>…</dd></div>'
        : '<div class="quote__row"><dt>Select seats first</dt><dd>—</dd></div>';
    }

    this.updateButtons();
  }

  setBusy(busy) {
    this.busy = busy;
    this.dom.book.textContent = busy ? 'Issuing Ticket…' : 'Confirm & Get Ticket';
    this.updateButtons();
  }

  updateButtons() {
    const { showtimeId, seatIds } = this.selection;
    const hasSeats = Boolean(showtimeId && seatIds.length);
    this.dom.continueBtn.disabled = !hasSeats || this.busy;
    this.dom.book.disabled = !hasSeats || this.busy || this.loading;
    this.dom.extrasSkip.disabled = !hasSeats || this.busy;
    this.syncSkipButtonLabel();
  }

  // ---- Checkout Form Validation ----

  readForm() {
    const name = this.dom.name.value.trim();
    const email = this.dom.email.value.trim();
    if (!name) {
      this.showAlert('Enter customer name for the e-ticket.');
      this.dom.name.focus();
      return null;
    }
    if (email && !EMAIL.test(email)) {
      this.showAlert('Enter a valid email address or leave email blank.');
      this.dom.email.focus();
      return null;
    }
    this.hideAlert();
    return { name, email };
  }

  showAlert(text, kind = 'error') {
    const target = this.isOpen(this.dom.extras) ? this.dom.modalAlert : this.dom.panelAlert;
    target.textContent = text;
    target.dataset.kind = kind;
    target.hidden = false;
    if (kind === 'conflict') {
      this.dom.panelAlert.textContent = text;
      this.dom.panelAlert.dataset.kind = kind;
      this.dom.panelAlert.hidden = false;
    }
  }

  hideAlert() {
    this.dom.panelAlert.hidden = true;
    this.dom.panelAlert.textContent = '';
    this.dom.modalAlert.hidden = true;
    this.dom.modalAlert.textContent = '';
  }

  // ---- Overlays: Step 2 Extras, Step 3 E-Ticket, and My Bookings Drawer ----

  get overlayOpen() {
    return this.isOpen(this.dom.ticket) || this.isOpen(this.dom.extras) || this.isOpen(this.dom.drawer);
  }

  isOpen(element) {
    return Boolean(element?.classList.contains('is-open'));
  }

  open(element, focus) {
    if (!this.isOpen(element)) this.focusBack.set(element, document.activeElement);
    element.classList.add('is-open');
    element.setAttribute('aria-hidden', 'false');
    focus?.focus({ preventScroll: true });
  }

  close(element) {
    if (!this.isOpen(element)) return;
    element.classList.remove('is-open');
    element.setAttribute('aria-hidden', 'true');
    const back = this.focusBack.get(element);
    this.focusBack.delete(element);
    if (back?.isConnected) back.focus({ preventScroll: true });
    else document.activeElement?.blur?.();
  }

  closeOverlay() {
    if (this.isOpen(this.dom.ticket)) return this.close(this.dom.ticket), true;
    if (this.isOpen(this.dom.extras)) return this.closeExtras(), true;
    if (this.isOpen(this.dom.drawer)) return this.closeDrawer(), true;
    return false;
  }

  openTicket(booking) {
    if (this.isOpen(this.dom.extras)) {
      this.dom.extras.classList.remove('is-open');
      this.dom.extras.setAttribute('aria-hidden', 'true');
    }
    const symbol = booking.pricing?.currency_symbol || this.symbol;
    const snacks = booking.snacks?.length
      ? booking.snacks.map((s) => `${escapeHtml(s.name)} × ${s.quantity}`).join(', ')
      : 'None';
    const cancelled = booking.status === 'cancelled';
    const signedPayload = booking.signed_payload || booking.qr_payload || '';
    const verifyUrl = booking.verify_url || (signedPayload ? `/verify?payload=${encodeURIComponent(signedPayload)}` : '/verify');
    this.dom.ticketBody.innerHTML = `
      <div class="eticket__top">
        <span class="eticket__brand"><img class="eticket__logo" src="/assets/lumiere-mark.png" alt="" width="26" height="26" /><span>Lumière Cinema</span></span>
        <span class="eticket__kind${cancelled ? ' is-cancelled' : ''}">${cancelled ? 'Cancelled' : 'E-Ticket'}</span>
      </div>
      <h2 class="eticket__movie" id="eticket-title">${escapeHtml(booking.movie_title)}</h2>
      <dl class="eticket__grid">
        <div><dt>Hall</dt><dd>${escapeHtml(booking.hall_name)}</dd></div>
        <div><dt>Showtime</dt><dd>${escapeHtml(booking.date_label)} · ${escapeHtml(booking.start_time)}</dd></div>
        <div><dt>Format</dt><dd>${escapeHtml(booking.format)}</dd></div>
        <div><dt>Viewer</dt><dd>${escapeHtml(booking.customer_name)}</dd></div>
        <div class="eticket__wide"><dt>Seats</dt><dd class="eticket__seats">${escapeHtml(booking.seats.join(', '))}</dd></div>
        <div class="eticket__wide"><dt>Drinks &amp; Extras</dt><dd>${snacks}</dd></div>
      </dl>
      <div class="eticket__stub">
        <div class="eticket__qr">${booking.qr_svg || ''}</div>
        <div class="eticket__code">
          <span>Booking code</span>
          <strong>${escapeHtml(booking.ticket_code)}</strong>
          <span>Total paid</span>
          <strong class="eticket__total">${this.money(booking.pricing?.total ?? 0, symbol)}</strong>
        </div>
      </div>
      <div class="eticket__gate">
        <a class="eticket__verify" href="${escapeHtml(verifyUrl)}" target="_blank" rel="noopener">Open Gate Verifier</a>
        ${signedPayload ? '<button class="eticket__copy" type="button">Copy Payload</button>' : ''}
      </div>`;
    const copyBtn = this.dom.ticketBody.querySelector('.eticket__copy');
    copyBtn?.addEventListener('click', async () => {
      try {
        if (navigator.clipboard?.writeText) {
          await navigator.clipboard.writeText(signedPayload);
        } else {
          const temp = document.createElement('textarea');
          temp.value = signedPayload;
          temp.setAttribute('readonly', '');
          temp.style.position = 'fixed';
          temp.style.opacity = '0';
          document.body.appendChild(temp);
          temp.select();
          document.execCommand('copy');
          temp.remove();
        }
        copyBtn.textContent = 'Copied';
        setTimeout(() => {
          copyBtn.textContent = 'Copy Payload';
        }, 1600);
      } catch {
        copyBtn.textContent = 'Copy failed';
      }
    });
    this.open(this.dom.ticket, this.dom.ticketClose);
  }

  openDrawer() {
    this.open(this.dom.drawer, this.dom.drawerClose);
    this.dom.drawerScrim.classList.add('is-open');
  }

  closeDrawer() {
    this.close(this.dom.drawer);
    this.dom.drawerScrim.classList.remove('is-open');
  }

  setDrawerState(text) {
    this.dom.drawerState.textContent = text;
    this.dom.drawerState.hidden = !text;
  }

  renderBookings(list) {
    this.setDrawerState(list.length ? '' : 'No bookings yet. Pick seats and confirm to get an e-ticket.');
    this.dom.drawerList.replaceChildren(
      ...list.map((booking) => {
        const item = document.createElement('li');
        const cancelled = booking.status === 'cancelled';
        const symbol = booking.pricing?.currency_symbol || this.symbol;
        item.className = `booking${cancelled ? ' is-cancelled' : ''}`;
        item.innerHTML = `
          <div class="booking__head">
            <strong class="booking__code">${escapeHtml(booking.ticket_code)}</strong>
            <span class="booking__status">${cancelled ? 'Cancelled' : 'Confirmed'}</span>
          </div>
          <p class="booking__movie">${escapeHtml(booking.movie_title)}</p>
          <p class="booking__meta">${escapeHtml(booking.date_label)} ${escapeHtml(booking.start_time)} · ${escapeHtml(booking.hall_name)}</p>
          <p class="booking__meta">Seats ${escapeHtml(booking.seats.join(', '))} · ${this.money(booking.pricing?.total ?? 0, symbol)}</p>
          <div class="booking__actions">
            <button class="booking__view" type="button">Ticket</button>
            ${cancelled ? '' : '<button class="booking__cancel" type="button">Cancel</button>'}
          </div>`;
        item.querySelector('.booking__view').addEventListener('click', () => this.openTicket(booking));
        const cancel = item.querySelector('.booking__cancel');
        cancel?.addEventListener('click', async () => {
          cancel.disabled = true;
          cancel.textContent = 'Cancelling…';
          const ok = await this.handlers.onCancel(booking.ticket_code);
          if (!ok) {
            cancel.disabled = false;
            cancel.textContent = 'Cancel';
          }
        });
        return item;
      }),
    );
  }
}
