// The 0x7 Cinema backend (app.py). Every call is same-origin, so the app stays fully offline.

async function request(method, path, body) {
  const response = await fetch(path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
    cache: 'no-store',
  });
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const error = new Error(data?.message || `Request failed (${response.status})`);
    error.status = response.status;
    error.data = data;
    throw error;
  }
  return data;
}

export const api = {
  movies: () => request('GET', '/api/movies'),
  pricing: () => request('GET', '/api/pricing'),
  seats: (showtimeId) => request('GET', `/api/showtimes/${encodeURIComponent(showtimeId)}/seats`),
  quote: (body) => request('POST', '/api/quote', body),
  pricePreview: (body) => request('POST', '/api/quote', body),
  bookings: () => request('GET', '/api/bookings'),
  book: (body) => request('POST', '/api/bookings', body),
  cancel: (code) => request('DELETE', `/api/bookings/${encodeURIComponent(code)}`),
};
