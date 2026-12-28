// Per-movie 4D cue tracks, like the effects track a 4D cinema runs with each film.
// Charge's handcrafted cues stay untouched as 'charge'; each trailer has its own timeline.
//
// Spans set a level while they last (fading in and out): fog, smoke, rain, embers,
// rumble (the seat shakes) and sway (the seat rocks, as in wind).
// Events fire once when the film passes them: a strobe flash, a jolt, a burst of sparks.
// Strobes never come faster than about three a second.

const SPANS = [
  // The misty factory, then the wet night approach to its fence.
  { from: 5.3, to: 12.7, fadeIn: 1.2, fadeOut: 2, fog: 0.85, sway: 0.6 },
  { from: 8.6, to: 12.7, fadeIn: 0.6, fadeOut: 0.8, rain: 1 },
  // The electric blast fills the hall with teal smoke.
  { from: 29.6, to: 34.4, fadeIn: 0.4, fadeOut: 1.6, smoke: 1 },
  { from: 29.4, to: 31.2, fadeIn: 0.1, fadeOut: 0.8, rumble: 1 },
  // The grinder against the droid.
  { from: 38.0, to: 39.8, fadeIn: 0.1, fadeOut: 0.3, rumble: 0.45 },
  // The burning hall, the walk away into the fog, the fireplace at home.
  { from: 40.75, to: 47.75, fadeIn: 0.8, fadeOut: 1.5, embers: 0.85 },
  { from: 43.75, to: 49.0, fadeIn: 1.2, fadeOut: 2, fog: 0.9 },
  { from: 47.75, to: 51.0, fadeIn: 0.5, fadeOut: 1.5, embers: 0.35 },
];

const WHITE = [0.8, 0.9, 1.0];
const BLUE = [0.35, 0.8, 1.0];
const PINK = [1.0, 0.25, 0.75];
const ORANGE = [1.0, 0.5, 0.15];

const EVENTS = [
  // The droid fires.
  { at: 22.5, flash: [WHITE, 0.5], jolt: 0.35 },
  { at: 22.85, flash: [WHITE, 0.4], jolt: 0.25 },
  { at: 23.5, burst: { speed: 6 }, jolt: 0.3 },
  // Sparks off the canister, then the pink explosion.
  { at: 24.3, burst: { speed: 3.5, distance: 3.5 } },
  { at: 25.3, flash: [PINK, 0.9], jolt: 1, burst: { speed: 8 } },
  { at: 26.3, flash: [BLUE, 0.4], jolt: 0.2 },
  // Sparks and fire off the wall.
  { at: 27.3, burst: { speed: 7 }, jolt: 0.4 },
  { at: 27.55, burst: { speed: 9, spread: 2 }, flash: [ORANGE, 0.6], jolt: 0.6 },
  { at: 28.5, flash: [ORANGE, 0.7], jolt: 0.4, burst: { speed: 5 } },
  // The electric blast: blue strobes.
  { at: 29.5, flash: [BLUE, 1], jolt: 0.8 },
  { at: 29.85, flash: [BLUE, 0.7] },
  { at: 30.2, flash: [BLUE, 0.9], jolt: 0.3 },
  { at: 30.55, flash: [BLUE, 0.6] },
  { at: 30.9, flash: [BLUE, 0.5] },
  // The droid's laser.
  { at: 35.75, flash: [BLUE, 0.6], jolt: 0.5 },
  // The grinder throws sparks straight at you.
  ...[38.0, 38.3, 38.6, 38.9, 39.2, 39.5].map((at) => ({ at, burst: { speed: 8, distance: 3.2, spread: 0.8 } })),
  // The burning hall.
  { at: 40.8, flash: [ORANGE, 0.5] },
];

// Additional strobe palettes for the four feature trailers.
const WARM = [1.0, 0.78, 0.42];
const COOL_BLUE = [0.4, 0.68, 1.0];
const ELECTRIC_BLUE = [0.3, 0.72, 1.0];
const CYAN_BLUE = [0.25, 0.9, 1.0];
const EMERALD = [0.18, 0.95, 0.48];
const GOLD = [1.0, 0.82, 0.25];
const RED_ORANGE = [1.0, 0.35, 0.1];
const RED = [1.0, 0.18, 0.15];

// Avengers: Doomsday (assets/doomsday.mp4)
const DOOMSDAY_SPANS = [
  // Ship spotlight mist.
  { from: 42.0, to: 46.0, fadeIn: 0.8, fadeOut: 1.5, fog: 0.85, sway: 0.35 },
  // Green mist reveal.
  { from: 80.0, to: 83.0, fadeIn: 0.6, fadeOut: 1.4, fog: 0.9 },
  // Lightning strike and Stormbreaker swing.
  { from: 95.0, to: 98.0, fadeIn: 0.2, fadeOut: 1.2, fog: 0.85, rumble: 0.85 },
  // Thor blasted back through smoke.
  { from: 102.0, to: 104.0, fadeIn: 0.2, fadeOut: 1.4, smoke: 0.95, rumble: 0.85 },
  // Golden ring embers.
  { from: 105.0, to: 107.0, fadeIn: 0.3, fadeOut: 1.2, embers: 0.85 },
  // Ship slam shockwave.
  { from: 135.0, to: 136.5, fadeIn: 0.15, fadeOut: 1.0, smoke: 0.9, fog: 0.75, rumble: 0.8 },
  // Sustained battlefield haze.
  { from: 137.0, to: 141.0, fadeIn: 0.6, fadeOut: 1.8, smoke: 0.85, fog: 0.8 },
  // Battlefield explosions.
  { from: 146.0, to: 148.0, fadeIn: 0.25, fadeOut: 1.4, smoke: 0.9, embers: 0.85, rumble: 0.55 },
  // Title reveal mist.
  { from: 164.0, to: 167.0, fadeIn: 0.4, fadeOut: 1.8, fog: 0.85, rumble: 0.45 },
];

const DOOMSDAY_EVENTS = [
  // Chandelier light shock.
  { at: 38.0, flash: [WARM, 0.65], jolt: 0.3 },
  // Ship spotlight mist strobes.
  { at: 42.2, flash: [COOL_BLUE, 0.55] },
  { at: 44.2, flash: [COOL_BLUE, 0.45] },
  // Green mist reveal strobes.
  { at: 80.2, flash: [EMERALD, 0.7] },
  { at: 81.8, flash: [EMERALD, 0.55] },
  // Lightning strike & Stormbreaker swing.
  { at: 95.0, flash: [ELECTRIC_BLUE, 1.0], jolt: 0.95, burst: { speed: 8.5, spread: 1.8, distance: 4.2 } },
  { at: 95.6, flash: [ELECTRIC_BLUE, 0.75], burst: { speed: 7, distance: 4.0 } },
  { at: 96.3, flash: [ELECTRIC_BLUE, 0.65], jolt: 0.4 },
  { at: 97.0, flash: [ELECTRIC_BLUE, 0.85], jolt: 0.6, burst: { speed: 8, spread: 1.5, distance: 3.6 } },
  { at: 97.7, flash: [ELECTRIC_BLUE, 0.55] },
  // Thor vs Doom clash.
  { at: 100.0, flash: [WHITE, 0.85], jolt: 0.6, burst: { speed: 8.5, spread: 1.6, distance: 3.8 } },
  // Thor blasted back.
  { at: 102.0, jolt: 0.95 },
  // Golden ring sparks.
  { at: 105.1, burst: { speed: 5.5, spread: 1.6, distance: 4.2 } },
  { at: 106.1, burst: { speed: 5, spread: 1.4, distance: 4.0 } },
  // Colossal golden lightning.
  { at: 133.0, flash: [GOLD, 1.0], jolt: 1.0, burst: { speed: 9, spread: 2.0, distance: 4.0 } },
  { at: 133.45, flash: [GOLD, 0.65] },
  // Ship slam shockwave.
  { at: 135.0, jolt: 0.95 },
  // Doom armored ground slam.
  { at: 136.0, flash: [EMERALD, 0.95], jolt: 0.95, burst: { speed: 8.5, spread: 1.8, distance: 3.8 } },
  // Battlefield explosions.
  { at: 146.0, jolt: 0.6 },
  { at: 147.1, jolt: 0.55 },
  // Bifrost strike.
  { at: 155.0, flash: [ELECTRIC_BLUE, 1.0], jolt: 0.95, burst: { speed: 9, spread: 1.8, distance: 4.0 } },
  { at: 155.45, flash: [ELECTRIC_BLUE, 0.6] },
  // Optic blast & beams.
  { at: 162.0, flash: [RED_ORANGE, 1.0], jolt: 0.95, burst: { speed: 9, spread: 1.9, distance: 3.8 } },
  { at: 162.45, flash: [ORANGE, 0.7] },
  // Title reveal.
  { at: 164.0, flash: [EMERALD, 0.85], jolt: 0.6 },
  { at: 165.4, flash: [EMERALD, 0.55] },
];

// Dune: Part Three (assets/dune3.mp4)
const DUNE3_SPANS = [
  // Transport ships descending in heavy fog.
  { from: 41.0, to: 44.0, fadeIn: 0.7, fadeOut: 1.5, fog: 0.95, smoke: 0.75, rumble: 0.3, sway: 0.35 },
  // Orbital strikes smoke & rumble.
  { from: 48.0, to: 53.0, fadeIn: 0.4, fadeOut: 1.5, smoke: 0.9, rumble: 0.5 },
  // Ornithopter swarm dust & buffeting.
  { from: 60.0, to: 62.0, fadeIn: 0.4, fadeOut: 1.2, fog: 0.8, smoke: 0.5, rumble: 0.35, sway: 0.45 },
  // Sandworm eruption dense dust & quake.
  { from: 70.0, to: 74.0, fadeIn: 0.3, fadeOut: 1.5, smoke: 1.0, fog: 0.95, rumble: 0.9 },
  // Burning forest embers & smoke.
  { from: 76.0, to: 78.0, fadeIn: 0.4, fadeOut: 1.0, embers: 0.9, smoke: 0.75 },
  // Three sandworms charging through dust.
  { from: 78.0, to: 80.0, fadeIn: 0.25, fadeOut: 1.4, smoke: 1.0, fog: 0.95, rumble: 0.95 },
  // Harvester fireball crash aftermath.
  { from: 84.0, to: 86.0, fadeIn: 0.2, fadeOut: 1.5, smoke: 0.95, embers: 0.9, rumble: 0.85 },
  // Desert fireball eruption.
  { from: 98.0, to: 100.0, fadeIn: 0.2, fadeOut: 1.4, embers: 0.95, smoke: 0.9, rumble: 0.85 },
  // Monolith black downpour.
  { from: 108.0, to: 110.0, fadeIn: 0.3, fadeOut: 1.0, rain: 1.0, rumble: 0.8 },
  // Shockwave dust blast.
  { from: 111.0, to: 113.0, fadeIn: 0.2, fadeOut: 1.4, smoke: 0.95, fog: 0.85, rumble: 0.9 },
  // Spacecraft landing slam dust.
  { from: 123.0, to: 124.4, fadeIn: 0.15, fadeOut: 1.0, smoke: 0.85, fog: 0.8, rumble: 0.75 },
  // Fireball eruption embers.
  { from: 125.0, to: 127.0, fadeIn: 0.2, fadeOut: 1.4, embers: 1.0, smoke: 0.8, rumble: 0.85 },
  // Sandstorm engulfing Paul & Chani.
  { from: 132.0, to: 139.0, fadeIn: 1.0, fadeOut: 2.0, fog: 1.0, smoke: 0.85, sway: 0.65, rumble: 0.3 },
  // Collapsing sand wall.
  { from: 144.0, to: 146.0, fadeIn: 0.2, fadeOut: 1.6, smoke: 1.0, fog: 0.95, rumble: 0.95 },
];

const DUNE3_EVENTS = [
  // Transport ships in fog.
  { at: 41.2, jolt: 0.3 },
  // Orbital strikes.
  { at: 48.2, flash: [RED_ORANGE, 0.75], burst: { speed: 7, spread: 1.6, distance: 4.5 } },
  { at: 49.8, flash: [RED_ORANGE, 0.7], burst: { speed: 7.5, spread: 1.7, distance: 4.2 } },
  { at: 51.2, flash: [RED_ORANGE, 0.65] },
  { at: 52.0, flash: [RED_ORANGE, 0.9], jolt: 0.65, burst: { speed: 8.5, spread: 1.8, distance: 3.8 } },
  // Ornithopter swarm.
  { at: 60.2, jolt: 0.3 },
  // Sandworm eruption hits.
  { at: 70.0, jolt: 0.95 },
  { at: 72.0, jolt: 0.95 },
  // Three sandworms quake.
  { at: 78.0, jolt: 0.95 },
  { at: 79.1, jolt: 0.8 },
  // Harvester sparks & fireball crash.
  { at: 83.0, flash: [WHITE, 0.75], jolt: 0.55, burst: { speed: 7.5, spread: 1.5, distance: 4.0 } },
  { at: 84.0, flash: [ORANGE, 1.0], jolt: 1.0, burst: { speed: 8.5, spread: 2.0, distance: 3.8 } },
  { at: 84.6, flash: [ORANGE, 0.65] },
  // Desert fireball.
  { at: 98.0, flash: [ORANGE, 1.0], jolt: 0.95 },
  { at: 98.55, flash: [RED_ORANGE, 0.75] },
  // Monolith black downpour impact.
  { at: 108.0, jolt: 0.9 },
  // Shockwave blast.
  { at: 111.0, jolt: 0.95 },
  // Spacecraft landing slam.
  { at: 123.0, jolt: 0.95 },
  // Fireball eruption.
  { at: 125.0, flash: [ORANGE, 1.0], jolt: 1.0 },
  { at: 125.55, flash: [RED_ORANGE, 0.75] },
  // Collapsing sand wall.
  { at: 144.0, jolt: 0.95 },
];

// Godzilla Minus Zero (assets/godzilla.mp4)
const GODZILLA_SPANS = [
  // Molten Godzilla looming.
  { from: 4.0, to: 6.0, fadeIn: 0.4, fadeOut: 1.2, embers: 0.8, smoke: 0.75, rumble: 0.35 },
  // Blue lightning storm smoke.
  { from: 14.0, to: 15.0, fadeIn: 0.15, fadeOut: 0.9, smoke: 0.85, rumble: 0.8 },
  // Flying house in storm mist.
  { from: 15.0, to: 16.0, fadeIn: 0.2, fadeOut: 0.9, fog: 0.85, sway: 0.5, rumble: 0.5 },
  // Atomic shockwave tremor.
  { from: 17.0, to: 19.0, fadeIn: 0.15, fadeOut: 1.2, fog: 0.5, rumble: 0.9 },
  // Capsizing ship & sea spray.
  { from: 22.0, to: 24.0, fadeIn: 0.3, fadeOut: 1.0, smoke: 0.75, rain: 1.0, sway: 0.65, rumble: 0.6 },
  // Godzilla roar in storm.
  { from: 25.0, to: 27.0, fadeIn: 0.3, fadeOut: 0.9, fog: 0.85, smoke: 0.8, rumble: 0.6 },
  // Rubble explosion embers & smoke.
  { from: 27.0, to: 28.0, fadeIn: 0.15, fadeOut: 1.2, embers: 0.9, smoke: 0.95, rumble: 0.85 },
  // Dorsal fins charging mist.
  { from: 33.0, to: 36.0, fadeIn: 0.5, fadeOut: 0.8, fog: 0.8, rumble: 0.45 },
  // Atomic breath beam roar.
  { from: 37.0, to: 38.0, fadeIn: 0.1, fadeOut: 0.9, rumble: 1.0 },
  // Ocean breach behind seaplane.
  { from: 39.0, to: 40.0, fadeIn: 0.2, fadeOut: 1.2, rain: 1.0, fog: 0.85, rumble: 0.8, sway: 0.5 },
  // Clock tower slam debris.
  { from: 44.0, to: 46.0, fadeIn: 0.2, fadeOut: 1.3, embers: 0.85, smoke: 0.95, rumble: 0.85 },
  // City tornado vortex.
  { from: 48.0, to: 49.0, fadeIn: 0.25, fadeOut: 1.0, smoke: 0.95, fog: 0.9, sway: 0.7, rumble: 0.3 },
  // Molten Godzilla roar.
  { from: 52.0, to: 54.0, fadeIn: 0.3, fadeOut: 1.0, embers: 0.9, smoke: 0.85, rumble: 0.75 },
  // Kaiju roar smoke.
  { from: 54.8, to: 55.6, fadeIn: 0.15, fadeOut: 0.6, smoke: 0.85, rumble: 0.55 },
  // Planes streaking through fireball.
  { from: 55.9, to: 56.8, fadeIn: 0.1, fadeOut: 1.0, embers: 1.0, smoke: 0.95, rumble: 0.9 },
];

const GODZILLA_EVENTS = [
  // Molten Godzilla looming step.
  { at: 4.2, jolt: 0.3 },
  // Blue lightning storm.
  { at: 14.0, flash: [ELECTRIC_BLUE, 1.0], jolt: 0.95, burst: { speed: 8.5, spread: 1.8, distance: 4.0 } },
  { at: 14.45, flash: [ELECTRIC_BLUE, 0.65] },
  // Flying house.
  { at: 15.1, jolt: 0.6 },
  // Atomic shockwave.
  { at: 17.0, flash: [BLUE, 1.0], jolt: 1.0, burst: { speed: 9, spread: 2.0, distance: 3.8 } },
  { at: 17.6, flash: [BLUE, 0.75], burst: { speed: 7.5, spread: 1.6, distance: 4.0 } },
  { at: 18.3, flash: [BLUE, 0.6], jolt: 0.5 },
  // Capsizing ship slam.
  { at: 23.0, jolt: 0.95 },
  // Godzilla roar in storm.
  { at: 25.1, jolt: 0.6 },
  // Rubble explosion.
  { at: 27.0, flash: [ORANGE, 0.95], jolt: 0.95 },
  // Dorsal fins charging pulses.
  { at: 33.2, flash: [BLUE, 0.55], burst: { speed: 5.5, spread: 1.4, distance: 4.5 } },
  { at: 34.2, flash: [BLUE, 0.7], burst: { speed: 6.5, spread: 1.5, distance: 4.2 } },
  { at: 35.2, flash: [ELECTRIC_BLUE, 0.85], burst: { speed: 7.5, spread: 1.6, distance: 4.0 } },
  // Atomic breath beam.
  { at: 37.0, flash: [CYAN_BLUE, 1.0], jolt: 1.0, burst: { speed: 9.5, spread: 2.0, distance: 3.6 } },
  { at: 37.5, flash: [CYAN_BLUE, 0.85], burst: { speed: 8.5, spread: 1.8, distance: 3.8 } },
  // Ocean breach behind seaplane.
  { at: 39.0, jolt: 0.95 },
  // Clock tower slam.
  { at: 44.0, jolt: 0.95 },
  // City tornado gust.
  { at: 48.1, jolt: 0.3 },
  // Golden lightning flash.
  { at: 51.0, flash: [GOLD, 1.0], jolt: 1.0, burst: { speed: 9, spread: 1.9, distance: 3.8 } },
  { at: 51.45, flash: [GOLD, 0.65] },
  // Molten Godzilla roar hit.
  { at: 53.0, jolt: 0.95 },
  // Kaiju roar.
  { at: 55.0, jolt: 0.6 },
  // Planes through fireball.
  { at: 56.0, flash: [ORANGE, 1.0], jolt: 1.0 },
  // Title slam.
  { at: 57.0, flash: [WHITE, 0.75], jolt: 0.65 },
];

// The Hunger Games: Sunrise on the Reaping (assets/reaping.mp4)
const REAPING_SPANS = [
  // Hovercraft stadium smoke plumes.
  { from: 0.0, to: 3.0, fadeIn: 0.4, fadeOut: 1.4, smoke: 0.85, fog: 0.8 },
  // Chariot stampede in dense smoke.
  { from: 9.0, to: 14.0, fadeIn: 0.5, fadeOut: 1.5, smoke: 0.95, fog: 0.9, rumble: 0.5 },
  // Furnace sparks & light smoke.
  { from: 22.0, to: 24.0, fadeIn: 0.4, fadeOut: 1.2, embers: 0.8, smoke: 0.4 },
  // Misty mountain ridge.
  { from: 39.0, to: 41.0, fadeIn: 0.6, fadeOut: 1.5, fog: 0.85, sway: 0.3 },
  // Burning house at night.
  { from: 68.0, to: 72.0, fadeIn: 0.5, fadeOut: 1.2, embers: 0.9, smoke: 0.85 },
  // Stadium fountains & smoke.
  { from: 73.0, to: 75.0, fadeIn: 0.4, fadeOut: 1.2, smoke: 0.8, fog: 0.75, rumble: 0.25 },
  // Chariot crash smoke & rumble.
  { from: 79.0, to: 80.0, fadeIn: 0.15, fadeOut: 0.9, smoke: 0.85, rumble: 0.8 },
  // Arena smoke haze.
  { from: 81.0, to: 83.0, fadeIn: 0.4, fadeOut: 1.4, smoke: 0.85, fog: 0.8 },
  // Volcano eruption.
  { from: 98.0, to: 100.0, fadeIn: 0.2, fadeOut: 0.8, embers: 0.95, smoke: 0.95, rumble: 0.9 },
  // Lava plume.
  { from: 100.0, to: 102.0, fadeIn: 0.3, fadeOut: 1.0, embers: 0.9, smoke: 0.85, rumble: 0.35 },
  // Hillside fireball.
  { from: 103.0, to: 104.0, fadeIn: 0.15, fadeOut: 0.6, embers: 1.0, smoke: 0.95, rumble: 0.9 },
  // Wildfire wall.
  { from: 104.0, to: 106.0, fadeIn: 0.25, fadeOut: 1.4, embers: 0.95, smoke: 1.0 },
  // Burning forest.
  { from: 119.0, to: 120.0, fadeIn: 0.25, fadeOut: 1.2, embers: 0.85, smoke: 0.8 },
  // Full-screen explosion.
  { from: 127.0, to: 128.0, fadeIn: 0.1, fadeOut: 1.4, embers: 1.0, smoke: 1.0, rumble: 0.95 },
  // Hovercraft crash smoke.
  { from: 131.0, to: 131.9, fadeIn: 0.1, fadeOut: 0.9, smoke: 0.9, rumble: 0.85 },
  // Title reveal embers.
  { from: 136.0, to: 139.0, fadeIn: 0.6, fadeOut: 1.8, embers: 0.45 },
];

const REAPING_EVENTS = [
  // Chariot stampede jolts.
  { at: 10.0, jolt: 0.6 },
  { at: 13.0, jolt: 0.6 },
  // Arena combat clash.
  { at: 53.0, jolt: 0.35 },
  // Burning house warm strobes.
  { at: 68.0, flash: [WARM, 0.7] },
  { at: 72.0, flash: [WARM, 0.7] },
  // Stadium fountains pulse.
  { at: 73.2, jolt: 0.3 },
  // Chariot crash sparks.
  { at: 79.0, jolt: 0.95, burst: { speed: 8.5, spread: 1.7, distance: 3.6 } },
  { at: 79.45, burst: { speed: 7.5, spread: 1.5, distance: 3.8 } },
  // Volcano eruption.
  { at: 98.0, flash: [ORANGE, 0.95], jolt: 1.0 },
  { at: 98.6, flash: [RED_ORANGE, 0.7] },
  // Hillside fireball.
  { at: 103.0, flash: [ORANGE, 1.0], jolt: 0.95 },
  // Capitol stage lights.
  { at: 108.2, flash: [WARM, 0.35] },
  { at: 109.4, flash: [WARM, 0.35] },
  // Bomb fuse sparking.
  { at: 126.0, burst: { speed: 5, spread: 0.9, distance: 3.5 } },
  { at: 126.4, burst: { speed: 5.5, spread: 1.0, distance: 3.5 } },
  // Full-screen explosion.
  { at: 127.0, flash: [ORANGE, 1.0], jolt: 1.0 },
  { at: 127.45, flash: [RED_ORANGE, 0.75] },
  // Hovercraft crash.
  { at: 131.0, flash: [WHITE, 0.85], jolt: 0.95, burst: { speed: 8.5, spread: 1.8, distance: 3.8 } },
  // Red corridor flash.
  { at: 132.0, flash: [RED, 0.75], jolt: 0.35 },
];

export const CUE_TRACKS = {
  charge: { spans: SPANS, events: EVENTS },
  doomsday: { spans: DOOMSDAY_SPANS, events: DOOMSDAY_EVENTS },
  dune3: { spans: DUNE3_SPANS, events: DUNE3_EVENTS },
  godzilla: { spans: GODZILLA_SPANS, events: GODZILLA_EVENTS },
  reaping: { spans: REAPING_SPANS, events: REAPING_EVENTS },
};

function resolveTrackKey(key) {
  if (!key || typeof key !== 'string') return null;
  const raw = key.trim().toLowerCase();
  if (CUE_TRACKS[raw]) return raw;
  const base = raw.split(/[?#]/)[0].split('/').pop().replace(/\.mp4$/, '');
  if (CUE_TRACKS[base]) return base;
  const prefix = base.split('-')[0];
  if (CUE_TRACKS[prefix]) return prefix;
  return null;
}

const envelope = (span, t) => {
  if (t < span.from || t > span.to + span.fadeOut) return 0;
  const up = Math.min(1, (t - span.from) / span.fadeIn);
  const down = t > span.to ? 1 - (t - span.to) / span.fadeOut : 1;
  return Math.max(0, Math.min(up, down));
};

const CHANNELS = ['fog', 'smoke', 'rain', 'embers', 'rumble', 'sway'];
const zeroLevels = () => Object.fromEntries(CHANNELS.map((name) => [name, 0]));

export class CueTrack {
  constructor(effects, rig, initialTrack = 'charge') {
    this.effects = effects;
    this.rig = rig;
    this.trackKey = resolveTrackKey(initialTrack) ?? 'charge';
    this.active = true;
    this.last = 0;
    this.justReset = true;
    this.fired = new Set();
  }

  // Switch the active cue track by movie ID, showtime ID, cue_track, or video path/filename.
  setTrack(trackKey) {
    this.trackKey = resolveTrackKey(trackKey);
    this.reset(0);
    return Boolean(this.trackKey);
  }

  setActive(active) {
    this.active = !!active;
    if (!this.active) this.reset(this.last);
  }

  reset(time = 0) {
    this.fired.clear();
    this.last = Number.isFinite(time) && time >= 0 ? time : 0;
    this.justReset = true;
    this.effects?.set(zeroLevels());
  }

  update(t, playing, camera) {
    const levels = zeroLevels();
    const time = Number.isFinite(t) && t >= 0 ? t : 0;
    const track = this.trackKey ? CUE_TRACKS[this.trackKey] : null;
    if (playing && this.active && track) {
      // Clear fired state after a backward rewind or a forward seek jump.
      if (time < this.last - 0.05 || time - this.last >= 0.5) {
        this.fired.clear();
        this.justReset = true;
      }
      for (const span of track.spans) {
        const k = envelope(span, time);
        for (const name of CHANNELS) if (span[name]) levels[name] = Math.max(levels[name], span[name] * k);
      }
      // Events between the last frame and this one (including exact seek targets once, never after a jump).
      if (time >= this.last && time - this.last < 0.5) {
        for (let i = 0; i < track.events.length; i++) {
          if (this.fired.has(i)) continue;
          const event = track.events[i];
          const crossed = this.justReset
            ? event.at >= this.last && event.at <= time
            : event.at > this.last && event.at <= time;
          if (!crossed) continue;
          this.fired.add(i);
          if (event.flash) this.effects?.flash(...event.flash);
          if (event.jolt && this.effects?.enabled) this.rig?.jolt(event.jolt);
          if (event.burst && camera) this.effects?.burst(camera, event.burst);
        }
        this.justReset = false;
      }
    }
    this.last = time;
    this.effects?.set(levels);
  }
}
