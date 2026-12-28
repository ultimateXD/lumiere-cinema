import { api } from './api.js';

const $ = (selector) => document.querySelector(selector);
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

const escapeHtml = (value) =>
  String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

const money = (value, symbol = '€') => `${symbol}${Number(value).toFixed(2)}`;

const dom = {
  heroSection: $('#hero-banner'),
  heroVideo: $('#hero-video'),
  heroEyebrow: $('#hero-eyebrow-text'),
  heroTitle: $('#hero-title'),
  heroDesc: $('#hero-desc'),
  heroFormat: $('#hero-format'),
  heroTime: $('#hero-time'),
  heroRuntime: $('#hero-runtime'),
  heroPrice: $('#hero-price'),
  heroSeats: $('#hero-seats'),
  heroCta: $('#hero-cta'),
  heroCounter: $('#hero-counter'),
  heroDots: $('#hero-dots'),
  heroPrev: $('#hero-prev'),
  heroNext: $('#hero-next'),
  grid: $('#movies-grid'),
  filters: [...document.querySelectorAll('.filter-chip')],
  openBookings: $('#open-bookings-btn'),
  bookingsBadge: $('#bookings-count-badge'),
  drawer: $('#bookings-drawer'),
  drawerScrim: $('#drawer-scrim'),
  closeDrawer: $('#close-drawer-btn'),
  drawerState: $('#drawer-state'),
  drawerList: $('#drawer-list'),
  eticket: $('#eticket-modal'),
  eticketBody: $('#eticket-body'),
  closeEticket: $('#close-eticket-btn'),
};

const state = {
  symbol: '€',
  movies: [],
  activeFilter: 'all',
  heroIndex: 0,
  heroSwapToken: 0,
};

function formatBadgeClass(format) {
  const lower = String(format || '').toLowerCase();
  if (lower.includes('4dx')) return 'format-badge format-badge--4dx';
  if (lower.includes('atmos')) return 'format-badge format-badge--atmos';
  return 'format-badge format-badge--3d';
}

function heroDisplayTitle(movie) {
  if (!movie) return '';
  if (movie.id === 'charge') return movie.short_title || 'Charge';
  return movie.title || movie.short_title || '';
}

function swapHeroVideoSource(videoUrl, { animate = true } = {}) {
  const video = dom.heroVideo;
  if (!video || !videoUrl) return;
  const targetSrc = `${videoUrl}#t=5`;
  const token = ++state.heroSwapToken;

  const revealAndPlay = () => {
    if (token !== state.heroSwapToken) return;
    if (reducedMotion) {
      video.pause();
      video.classList.add('is-ready');
      return;
    }
    video
      .play()
      .then(() => {
        if (token === state.heroSwapToken) video.classList.add('is-ready');
      })
      .catch(() => {
        if (token === state.heroSwapToken) video.classList.add('is-ready');
      });
  };

  if (video.dataset.activeSrc === targetSrc) {
    if (video.readyState >= 2) revealAndPlay();
    else video.addEventListener('loadeddata', revealAndPlay, { once: true });
    return;
  }

  const performLoad = () => {
    if (token !== state.heroSwapToken) return;
    video.dataset.activeSrc = targetSrc;
    video.src = targetSrc;
    video.load();
    if (video.readyState >= 2) revealAndPlay();
    else video.addEventListener('loadeddata', revealAndPlay, { once: true });
  };

  const hadActive = Boolean(video.dataset.activeSrc);
  video.classList.remove('is-ready');
  if (animate && hadActive && !reducedMotion) {
    setTimeout(performLoad, 170);
  } else {
    performLoad();
  }
}

function renderHeroDots() {
  if (!dom.heroDots) return;
  const count = state.movies.length;
  dom.heroDots.replaceChildren(
    ...state.movies.map((movie, index) => {
      const btn = document.createElement('button');
      const active = index === state.heroIndex;
      const label = heroDisplayTitle(movie);
      btn.type = 'button';
      btn.className = `hero__dot-btn${active ? ' is-active' : ''}`;
      btn.setAttribute('role', 'tab');
      btn.setAttribute('aria-selected', String(active));
      btn.setAttribute('aria-label', `Slide ${index + 1} of ${count}: ${label}`);
      btn.title = label;
      btn.addEventListener('click', () => setHeroSlide(index, { animate: true }));
      return btn;
    }),
  );
}

function setHeroSlide(nextIndex, { animate = true } = {}) {
  const count = state.movies.length;
  if (!count) return;
  const idx = ((nextIndex % count) + count) % count;
  state.heroIndex = idx;

  const movie = state.movies[idx];
  const st = movie.showtimes?.[0];
  if (!st) return;

  const openSeats = st.available_seats ?? st.availability?.available_seats_count ?? 0;
  const totalSeats = st.total_seats ?? st.availability?.total_seats ?? 264;
  const startPrice = st.starting_price ?? movie.starting_price ?? 15;
  const badgePrefix = movie.featured ? 'Flagship' : 'Featured';

  dom.heroEyebrow.textContent = `${badgePrefix} ${st.format} Screening · ${st.hall_short_name || st.hall_name}`;
  dom.heroTitle.textContent = heroDisplayTitle(movie);
  dom.heroDesc.textContent = movie.description;
  dom.heroFormat.textContent = st.format;
  dom.heroTime.textContent = `${st.date_label} · ${st.start_time}`;
  dom.heroRuntime.textContent = `${movie.duration_min} min · ${movie.rating}`;
  dom.heroPrice.textContent = `From ${money(startPrice, state.symbol)}`;
  dom.heroSeats.textContent = `${openSeats} / ${totalSeats} seats open`;
  dom.heroCta.href = `/auditorium?showtime=${encodeURIComponent(st.id)}`;

  if (dom.heroCounter) {
    dom.heroCounter.textContent = `${String(idx + 1).padStart(2, '0')} / ${String(count).padStart(2, '0')}`;
  }
  renderHeroDots();
  swapHeroVideoSource(movie.video_url, { animate });
}

function renderHero(movies, defaultShowtimeId) {
  if (!movies.length) return;
  const currentMovie = movies[state.heroIndex];
  let initialIndex = state.heroIndex;
  if (!currentMovie) {
    const foundIdx = movies.findIndex((m) => m.showtimes?.some((s) => s.id === defaultShowtimeId));
    initialIndex = foundIdx >= 0 ? foundIdx : Math.max(0, movies.findIndex((m) => m.featured));
  }
  setHeroSlide(initialIndex, { animate: false });
}

function attachHoverTrailer(card, video) {
  const startPreview = () => {
    if (reducedMotion || !video) return;
    if (video.currentTime < 2) {
      try {
        video.currentTime = 5;
      } catch {
        // Metadata not loaded yet; #t=5 fragment handles initial offset.
      }
    }
    video
      .play()
      .then(() => {
        if (card.matches(':hover, :focus-within')) {
          card.classList.add('is-playing-preview');
        }
      })
      .catch(() => {
        card.classList.remove('is-playing-preview');
      });
  };

  const stopPreview = () => {
    card.classList.remove('is-playing-preview');
    if (!video) return;
    video.pause();
  };

  card.addEventListener('mouseenter', startPreview);
  card.addEventListener('mouseleave', stopPreview);
  card.addEventListener('focusin', startPreview);
  card.addEventListener('focusout', (event) => {
    if (!card.contains(event.relatedTarget)) stopPreview();
  });
}

function renderMoviesGrid() {
  const filtered = state.movies.filter((movie) => {
    if (state.activeFilter === 'all') return true;
    return movie.showtimes?.some((st) => st.format === state.activeFilter);
  });

  dom.grid.replaceChildren(
    ...filtered.map((movie) => {
      const st =
        movie.showtimes?.find((s) => state.activeFilter === 'all' || s.format === state.activeFilter) ||
        movie.showtimes?.[0];
      const openSeats = st?.available_seats ?? st?.availability?.available_seats_count ?? 0;
      const totalSeats = st?.total_seats ?? st?.availability?.total_seats ?? 264;
      const openPct = totalSeats > 0 ? Math.max(4, Math.round((openSeats / totalSeats) * 100)) : 0;
      const startPrice = st?.starting_price ?? movie.starting_price ?? 12.5;
      const targetUrl = st ? `/auditorium?showtime=${encodeURIComponent(st.id)}` : '/auditorium';
      const videoSrc = `${movie.video_url}#t=5`;

      const card = document.createElement('article');
      card.className = 'movie-card';
      card.innerHTML = `
        <a class="movie-card__media" href="${escapeHtml(targetUrl)}" aria-label="Book ${escapeHtml(movie.title)} in 3D">
          <img
            class="movie-card__poster"
            src="${escapeHtml(movie.poster_url)}"
            alt="${escapeHtml(movie.title)} poster"
            loading="lazy"
          />
          <video
            class="movie-card__trailer"
            src="${escapeHtml(videoSrc)}"
            preload="metadata"
            muted
            loop
            playsinline
          ></video>
          <div class="movie-card__badges">
            <span class="${formatBadgeClass(st?.format)}">${escapeHtml(st?.format || '3D')}</span>
            <span class="preview-pill">
              <svg class="icon" style="width:0.8rem;height:0.8rem" viewBox="0 0 24 24" aria-hidden="true">
                <path d="M8 5.5v13l10.5-6.5z" fill="currentColor" stroke="none" />
              </svg>
              <span>Trailer</span>
            </span>
          </div>
          <div class="movie-card__price-tag">
            From <strong>${money(startPrice, state.symbol)}</strong>
          </div>
        </a>

        <div class="movie-card__body">
          <div class="movie-card__meta">
            <span class="movie-card__rating">${escapeHtml(movie.rating)}</span>
            <span>${escapeHtml(movie.duration_min)} min</span>
            <span>·</span>
            <span>${escapeHtml(movie.genre)}</span>
          </div>
          <h3 class="movie-card__title">${escapeHtml(movie.short_title || movie.title)}</h3>
          <p class="movie-card__studio">${escapeHtml(movie.studio)}</p>

          <div class="movie-card__seats">
            <div class="seats-meter__row">
              <span class="seats-meter__open">${openSeats} / ${totalSeats} seats open</span>
              <span class="seats-meter__time">${escapeHtml(st?.date_label || 'Tonight')} ${escapeHtml(st?.start_time || '')}</span>
            </div>
            <div class="seats-meter__bar" aria-hidden="true">
              <span class="seats-meter__fill" style="width:${openPct}%"></span>
            </div>
          </div>

          <a class="movie-card__cta" href="${escapeHtml(targetUrl)}">
            <span>Book in 3D →</span>
          </a>
        </div>`;

      attachHoverTrailer(card, card.querySelector('.movie-card__trailer'));
      return card;
    }),
  );
}

// ---- My Bookings Drawer & E-Ticket Modal ----

function openDrawer() {
  dom.drawer.classList.add('is-open');
  dom.drawer.setAttribute('aria-hidden', 'false');
  dom.drawerScrim.classList.add('is-open');
  dom.closeDrawer.focus({ preventScroll: true });
}

function closeDrawer() {
  dom.drawer.classList.remove('is-open');
  dom.drawer.setAttribute('aria-hidden', 'true');
  dom.drawerScrim.classList.remove('is-open');
}

function openEticket(booking) {
  const symbol = booking.pricing?.currency_symbol || state.symbol;
  const extras = booking.snacks?.length
    ? booking.snacks.map((s) => `${escapeHtml(s.name)} × ${s.quantity}`).join(', ')
    : 'None';
  const cancelled = booking.status === 'cancelled';
  const signedPayload = booking.signed_payload || booking.qr_payload || '';
  const verifyUrl = booking.verify_url || (signedPayload ? `/verify?payload=${encodeURIComponent(signedPayload)}` : '/verify');

  dom.eticketBody.innerHTML = `
    <div class="eticket__top">
      <span class="eticket__brand"><img class="eticket__logo" src="/assets/lumiere-mark.png" alt="" width="26" height="26" /><span>Lumière Cinema</span></span>
      <span>${cancelled ? 'Cancelled' : 'E-Ticket'}</span>
    </div>
    <h2 class="eticket__movie" id="eticket-title">${escapeHtml(booking.movie_title)}</h2>
    <dl class="eticket__grid">
      <div><dt>Hall</dt><dd>${escapeHtml(booking.hall_name)}</dd></div>
      <div><dt>Showtime</dt><dd>${escapeHtml(booking.date_label)} · ${escapeHtml(booking.start_time)}</dd></div>
      <div><dt>Format</dt><dd>${escapeHtml(booking.format)}</dd></div>
      <div><dt>Viewer</dt><dd>${escapeHtml(booking.customer_name)}</dd></div>
      <div class="eticket__wide"><dt>Seats</dt><dd class="eticket__seats">${escapeHtml(booking.seats.join(', '))}</dd></div>
      <div class="eticket__wide"><dt>Drinks &amp; Extras</dt><dd>${extras}</dd></div>
    </dl>
    <div class="eticket__stub">
      <div class="eticket__qr">${booking.qr_svg || ''}</div>
      <div class="eticket__code">
        <span>Booking code</span>
        <strong>${escapeHtml(booking.ticket_code)}</strong>
        <span>Total paid</span>
        <strong style="color:var(--text-primary)">${money(booking.pricing?.total ?? 0, symbol)}</strong>
      </div>
    </div>
    <div class="eticket__gate">
      <a class="eticket__verify" href="${escapeHtml(verifyUrl)}" target="_blank" rel="noopener">Open Gate Verifier</a>
      ${signedPayload ? '<button class="eticket__copy" type="button">Copy Payload</button>' : ''}
    </div>`;

  const copyBtn = dom.eticketBody.querySelector('.eticket__copy');
  copyBtn?.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(signedPayload);
      copyBtn.textContent = 'Copied';
      setTimeout(() => {
        copyBtn.textContent = 'Copy Payload';
      }, 1500);
    } catch {
      copyBtn.textContent = 'Failed';
    }
  });

  dom.eticket.classList.add('is-open');
  dom.eticket.setAttribute('aria-hidden', 'false');
  dom.closeEticket.focus({ preventScroll: true });
}

function closeEticket() {
  dom.eticket.classList.remove('is-open');
  dom.eticket.setAttribute('aria-hidden', 'true');
}

async function refreshBookingsBadge() {
  try {
    const { bookings } = await api.bookings();
    const activeCount = bookings.filter((b) => b.status === 'confirmed').length;
    dom.bookingsBadge.hidden = activeCount === 0;
    dom.bookingsBadge.textContent = String(activeCount);
    return bookings;
  } catch {
    return [];
  }
}

async function loadAndRenderBookings() {
  dom.drawerState.hidden = false;
  dom.drawerState.textContent = 'Loading your bookings…';
  dom.drawerList.replaceChildren();
  try {
    const { bookings } = await api.bookings();
    const activeCount = bookings.filter((b) => b.status === 'confirmed').length;
    dom.bookingsBadge.hidden = activeCount === 0;
    dom.bookingsBadge.textContent = String(activeCount);

    if (!bookings.length) {
      dom.drawerState.textContent = 'No bookings yet. Choose a screening below to book seats in 3D.';
      return;
    }
    dom.drawerState.hidden = true;
    dom.drawerList.replaceChildren(
      ...bookings.map((booking) => {
        const cancelled = booking.status === 'cancelled';
        const symbol = booking.pricing?.currency_symbol || state.symbol;
        const li = document.createElement('li');
        li.className = `booking-item${cancelled ? ' is-cancelled' : ''}`;
        li.innerHTML = `
          <div class="booking-item__head">
            <strong class="booking-item__code">${escapeHtml(booking.ticket_code)}</strong>
            <span class="booking-item__status">${cancelled ? 'Cancelled' : 'Confirmed'}</span>
          </div>
          <p class="booking-item__movie">${escapeHtml(booking.movie_title)}</p>
          <p class="booking-item__meta">${escapeHtml(booking.date_label)} ${escapeHtml(booking.start_time)} · ${escapeHtml(booking.hall_name)}</p>
          <p class="booking-item__meta">Seats ${escapeHtml(booking.seats.join(', '))} · ${money(booking.pricing?.total ?? 0, symbol)}</p>
          <div class="booking-item__actions">
            <button class="booking-item__btn booking-item__view" type="button">View E-Ticket</button>
            ${cancelled ? '' : '<button class="booking-item__btn booking-item__btn--cancel booking-item__cancel" type="button">Cancel</button>'}
          </div>`;
        li.querySelector('.booking-item__view').addEventListener('click', () => openEticket(booking));
        const cancelBtn = li.querySelector('.booking-item__cancel');
        cancelBtn?.addEventListener('click', async () => {
          cancelBtn.disabled = true;
          cancelBtn.textContent = 'Cancelling…';
          try {
            await api.cancel(booking.ticket_code);
            await Promise.all([loadCatalog(), loadAndRenderBookings()]);
          } catch {
            cancelBtn.disabled = false;
            cancelBtn.textContent = 'Cancel';
          }
        });
        return li;
      }),
    );
  } catch (error) {
    dom.drawerState.textContent = `Couldn't load bookings: ${error.message}`;
  }
}

async function loadCatalog() {
  const data = await api.movies();
  if (data.currency_symbol) state.symbol = data.currency_symbol;
  state.movies = data.movies || [];
  renderHero(state.movies, data.default_showtime_id);
  renderMoviesGrid();
}

function initEvents() {
  dom.filters.forEach((btn) => {
    btn.addEventListener('click', () => {
      state.activeFilter = btn.dataset.filter || 'all';
      dom.filters.forEach((b) => b.classList.toggle('is-active', b === btn));
      renderMoviesGrid();
    });
  });

  dom.openBookings.addEventListener('click', () => {
    openDrawer();
    loadAndRenderBookings();
  });
  dom.closeDrawer.addEventListener('click', closeDrawer);
  dom.drawerScrim.addEventListener('click', closeDrawer);
  dom.closeEticket.addEventListener('click', closeEticket);
  dom.eticket.addEventListener('click', (e) => {
    if (e.target === dom.eticket) closeEticket();
  });

  dom.heroPrev?.addEventListener('click', () => setHeroSlide(state.heroIndex - 1, { animate: true }));
  dom.heroNext?.addEventListener('click', () => setHeroSlide(state.heroIndex + 1, { animate: true }));

  dom.heroSection?.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowLeft') {
      e.preventDefault();
      setHeroSlide(state.heroIndex - 1, { animate: true });
    } else if (e.key === 'ArrowRight') {
      e.preventDefault();
      setHeroSlide(state.heroIndex + 1, { animate: true });
    }
  });

  window.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (dom.eticket.classList.contains('is-open')) closeEticket();
      else if (dom.drawer.classList.contains('is-open')) closeDrawer();
    }
  });
}

initEvents();
if (dom.heroVideo) {
  dom.heroVideo.dataset.activeSrc = '/assets/charge.mp4#t=5';
  swapHeroVideoSource('/assets/charge.mp4', { animate: false });
}
loadCatalog().catch((err) => console.error('Failed to load movie catalog:', err));
refreshBookingsBadge();
