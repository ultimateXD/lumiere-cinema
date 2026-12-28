"""Movie catalog and showtime schedule across 0x7 Cinema halls (100% offline)."""

from __future__ import annotations

from modules.halls import get_hall

MOVIES = [
    {
        "id": "charge",
        "title": "Charge (4D Special Screening)",
        "short_title": "Charge",
        "studio": "Blender Studio · 2022",
        "genre": "Sci-Fi / Action",
        "duration_min": 55,
        "rating": "PG-13",
        "description": (
            "An energy-scarce dystopian heist cued with full 4D environmental "
            "effects: fog, drizzle, embers, strobes, and synchronized seat motion."
        ),
        "poster_url": "/assets/posters/charge.jpg",
        "video_url": "/assets/charge.mp4",
        "cue_track": "charge",
        "has_4d_cues": True,
        "featured": True,
    },
    {
        "id": "doomsday",
        "title": "Avengers: Doomsday",
        "short_title": "Avengers: Doomsday",
        "studio": "Marvel Studios",
        "genre": "Action / Sci-Fi",
        "duration_min": 151,
        "rating": "PG-13",
        "description": (
            "Earth's mightiest heroes unite across fractured timelines to "
            "confront Doctor Doom in a multiverse-shattering showdown."
        ),
        "poster_url": "/assets/posters/doomsday.jpg",
        "video_url": "/assets/doomsday.mp4",
        "cue_track": "doomsday",
        "has_4d_cues": True,
        "featured": False,
    },
    {
        "id": "dune3",
        "title": "Dune: Part Three",
        "short_title": "Dune: Part Three",
        "studio": "Legendary · Warner Bros.",
        "genre": "Sci-Fi / Epic",
        "duration_min": 150,
        "rating": "PG-13",
        "description": (
            "Twelve years into Paul Atreides' imperial reign, conspiracy and "
            "prophecy converge across Arrakis in 64-channel Dolby Atmos."
        ),
        "poster_url": "/assets/posters/dune3.jpg",
        "video_url": "/assets/dune3.mp4",
        "cue_track": "dune3",
        "has_4d_cues": True,
        "featured": False,
    },
    {
        "id": "godzilla",
        "title": "Godzilla Minus Zero",
        "short_title": "Godzilla Minus Zero",
        "studio": "Toho Studios",
        "genre": "Action / Kaiju",
        "duration_min": 135,
        "rating": "PG-13",
        "description": (
            "A colossal atomic awakening rises from the Pacific trench, testing "
            "humanity's fragile reconstruction in thunderous Dolby Atmos."
        ),
        "poster_url": "/assets/posters/godzilla.jpg",
        "video_url": "/assets/godzilla.mp4",
        "cue_track": "godzilla",
        "has_4d_cues": True,
        "featured": False,
    },
    {
        "id": "reaping",
        "title": "The Hunger Games: Sunrise on the Reaping",
        "short_title": "Sunrise on the Reaping",
        "studio": "Lionsgate",
        "genre": "Action / Adventure",
        "duration_min": 158,
        "rating": "PG-13",
        "description": (
            "On the morning of the fiftieth Hunger Games Quarter Quell, young "
            "Haymitch Abernathy enters an arena with twice the tributes."
        ),
        "poster_url": "/assets/posters/reaping.jpg",
        "video_url": "/assets/reaping.mp4",
        "cue_track": "reaping",
        "has_4d_cues": True,
        "featured": False,
    },
]

SHOWTIMES = [
    {
        "id": "charge-4dx-2030",
        "movie_id": "charge",
        "hall_id": "hall-1",
        "date_label": "Tonight",
        "start_time": "20:30",
        "format": "4DX Laser",
        "effects_4d_default": True,
        "supports_4d": True,
        "has_4d_cues": True,
        "featured": True,
    },
    {
        "id": "doomsday-4dx-2130",
        "movie_id": "doomsday",
        "hall_id": "hall-1",
        "date_label": "Tonight",
        "start_time": "21:30",
        "format": "4DX Laser",
        "effects_4d_default": True,
        "supports_4d": True,
        "has_4d_cues": True,
        "featured": False,
    },
    {
        "id": "dune3-atmos-1915",
        "movie_id": "dune3",
        "hall_id": "hall-2",
        "date_label": "Tonight",
        "start_time": "19:15",
        "format": "Dolby Atmos",
        "effects_4d_default": False,
        "supports_4d": False,
        "has_4d_cues": True,
        "featured": False,
    },
    {
        "id": "godzilla-atmos-2245",
        "movie_id": "godzilla",
        "hall_id": "hall-2",
        "date_label": "Tonight",
        "start_time": "22:45",
        "format": "Dolby Atmos",
        "effects_4d_default": False,
        "supports_4d": False,
        "has_4d_cues": True,
        "featured": False,
    },
    {
        "id": "reaping-3d-1830",
        "movie_id": "reaping",
        "hall_id": "hall-3",
        "date_label": "Tonight",
        "start_time": "18:30",
        "format": "Standard 3D",
        "effects_4d_default": False,
        "supports_4d": False,
        "has_4d_cues": True,
        "featured": False,
    },
]

_MOVIES_BY_ID = {m["id"]: m for m in MOVIES}
_SHOWTIMES_BY_ID = {s["id"]: s for s in SHOWTIMES}


def _enrich_showtime(raw: dict) -> dict:
    movie = _MOVIES_BY_ID[raw["movie_id"]]
    hall = get_hall(raw["hall_id"])
    return {
        **raw,
        "movie_title": movie["title"],
        "movie_short_title": movie["short_title"],
        "studio": movie["studio"],
        "genre": movie["genre"],
        "duration_min": movie["duration_min"],
        "rating": movie["rating"],
        "description": movie["description"],
        "poster_url": movie["poster_url"],
        "video_url": movie["video_url"],
        "cue_track": raw.get("cue_track", movie.get("cue_track", movie["id"])),
        "has_4d_cues": bool(raw.get("has_4d_cues", movie.get("has_4d_cues", False))),
        "hall_name": hall["name"],
        "hall_short_name": hall["short_name"],
        "audio_system": hall["audio_system"],
        "screen_type": hall["screen_type"],
        "total_seats": hall["total_seats"],
    }


def list_movies() -> list[dict]:
    """Return all movies with their scheduled showtimes."""
    result: list[dict] = []
    for movie in MOVIES:
        movie_showtimes = [
            _enrich_showtime(s) for s in SHOWTIMES if s["movie_id"] == movie["id"]
        ]
        result.append({**movie, "showtimes": movie_showtimes})
    return result


def list_showtimes(hall_format: str | None = None) -> list[dict]:
    """Return all showtimes, optionally filtered by hall format."""
    items = [_enrich_showtime(s) for s in SHOWTIMES]
    if hall_format:
        target = hall_format.strip().lower()
        items = [s for s in items if s["format"].lower() == target]
    return items


def get_showtime(showtime_id: str) -> dict | None:
    """Return enriched showtime details, or None if not found."""
    raw = _SHOWTIMES_BY_ID.get(showtime_id)
    if raw is None:
        return None
    return _enrich_showtime(raw)


def get_default_showtime_id() -> str:
    """Return the lead featured screening ID."""
    return SHOWTIMES[0]["id"]
