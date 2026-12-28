import * as THREE from 'three/webgpu';
import { filmColors, filmAverage, CELLS_X, CELLS_Y } from './light.js';

const toLinear = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const luminance = (v) => 0.2126 * v.x + 0.7152 * v.y + 0.0722 * v.z;
const PREVIEW_TIMES = [5, 8, 12];
const resolveUrl = (url) => new URL(url, window.location.href).href;

// The film on the screen, and the colours it throws into the room.
export class Film {
  constructor(video) {
    this.video = video;
    this.texture = new THREE.VideoTexture(video);
    this.texture.colorSpace = THREE.SRGBColorSpace;
    this.width = 0;
    this.height = 0;

    // The frame is shrunk in two steps (to 64x27, then to the 8x3 light patches),
    // so each patch is a real average of its part of the picture.
    this.small = Object.assign(document.createElement('canvas'), { width: 64, height: 27 });
    this.cells = Object.assign(document.createElement('canvas'), { width: CELLS_X, height: CELLS_Y });
    this.smallContext = this.small.getContext('2d');
    this.cellsContext = this.cells.getContext('2d', { willReadFrequently: true });
    this.targets = filmColors.map(() => new THREE.Vector3());

    this.playing = false;
    this.loadingPlay = false;
    this.atPreview = false;
    this.switchToken = 0;
    this.cleanupLoad = null;
    this.currentUrl = video.getAttribute('src') ? resolveUrl(video.getAttribute('src')) : '';
    this.hasFrameCallback = 'requestVideoFrameCallback' in video;
    if (this.hasFrameCallback) {
      const onFrame = () => {
        if (this.playing && video.readyState >= 2) {
          this.syncTextureSize();
          this.sample(video);
        }
        video.requestVideoFrameCallback(onFrame);
      };
      video.requestVideoFrameCallback(onFrame);
    }
  }

  // Trailers can have different pixel heights (1280x536 vs 1280x720). When the size changes,
  // release only the GPU texture so WebGPU allocates one at the new dimensions while keeping
  // the same VideoTexture object and <video> element wired.
  syncTextureSize() {
    const { videoWidth: w, videoHeight: h } = this.video;
    if (!w || !h) return;
    if (this.width && (w !== this.width || h !== this.height)) {
      this.texture.dispatchEvent({ type: 'dispose' });
      this.texture.needsUpdate = true;
    }
    this.width = w;
    this.height = h;
  }

  async loadPoster(url) {
    const image = new Image();
    image.src = url;
    await image.decode();
    this.posterImage = image;
    this.poster = new THREE.Texture(image);
    this.poster.colorSpace = THREE.SRGBColorSpace;
    this.poster.needsUpdate = true;
    this.sample(image, true);
  }

  sample(source, instant = false) {
    if (source === this.video && (this.video.readyState < 2 || !this.video.videoWidth)) return;
    this.smallContext.drawImage(source, 0, 0, this.small.width, this.small.height);
    this.cellsContext.drawImage(this.small, 0, 0, CELLS_X, CELLS_Y);
    const data = this.cellsContext.getImageData(0, 0, CELLS_X, CELLS_Y).data;
    for (let y = 0; y < CELLS_Y; y++) {
      for (let x = 0; x < CELLS_X; x++) {
        const k = (y * CELLS_X + x) * 4;
        // Canvas rows go top down, the light patches bottom up.
        const target = this.targets[(CELLS_Y - 1 - y) * CELLS_X + x];
        target.set(toLinear(data[k] / 255), toLinear(data[k + 1] / 255), toLinear(data[k + 2] / 255));
      }
    }
    if (instant) filmColors.forEach((c, i) => c.copy(this.targets[i]));
  }

  averageLuminance() {
    let sum = 0;
    for (const target of this.targets) sum += luminance(target);
    return sum / this.targets.length;
  }

  // Flashes reach the room at once, and fade out a little slower, like a real screen's light.
  update(dt) {
    if (this.playing && this.video.readyState >= 2) {
      this.syncTextureSize();
      if (!this.hasFrameCallback) this.sample(this.video);
    }
    const average = filmAverage.value.set(0, 0, 0);
    filmColors.forEach((color, i) => {
      const target = this.targets[i];
      const rate = luminance(target) > luminance(color) ? 40 : 14;
      color.lerp(target, 1 - Math.exp(-dt * rate));
      average.add(color);
    });
    average.multiplyScalar(1 / filmColors.length);
  }

  waitFor(eventName, token) {
    return new Promise((resolve) => {
      const done = (ok) => {
        this.video.removeEventListener(eventName, onReady);
        this.video.removeEventListener('error', onError);
        if (this.cleanupLoad === cancel) this.cleanupLoad = null;
        resolve(ok && token === this.switchToken);
      };
      const onReady = () => done(true);
      const onError = () => done(false);
      const cancel = () => done(false);
      this.cleanupLoad?.();
      this.cleanupLoad = cancel;
      this.video.addEventListener(eventName, onReady, { once: true });
      this.video.addEventListener('error', onError, { once: true });
    });
  }

  async seekTo(seconds, token) {
    const duration = this.video.duration;
    const target = Number.isFinite(duration) && duration > 0
      ? Math.min(seconds, Math.max(0, duration - 0.5))
      : seconds;
    if (Math.abs(this.video.currentTime - target) < 0.05 && !this.video.seeking) {
      return token === this.switchToken;
    }
    const seeked = this.waitFor('seeked', token);
    try {
      this.video.currentTime = target;
    } catch {
      this.cleanupLoad?.();
      return false;
    }
    return seeked;
  }

  // Seek to a visible frame (~5s in) when paused and push its colours straight into the room.
  async seekPreview(token = this.switchToken) {
    for (const candidate of PREVIEW_TIMES) {
      const ok = await this.seekTo(candidate, token);
      if (!ok || token !== this.switchToken) return false;
      this.syncTextureSize();
      this.texture.needsUpdate = true;
      this.sample(this.video, true);
      this.atPreview = true;
      if (this.averageLuminance() >= 0.006) break;
    }
    return token === this.switchToken;
  }

  // Reuse the same <video> element across showtimes so VideoTexture and Web Audio stay intact.
  async setSource(url, { autoplay = false } = {}) {
    if (!url) return false;
    const token = ++this.switchToken;
    this.cleanupLoad?.();
    this.loadingPlay = autoplay;
    this.playing = false;
    this.atPreview = false;
    this.video.pause();

    const nextUrl = resolveUrl(url);
    const sameLoaded = nextUrl === this.currentUrl && this.video.readyState >= 2;
    this.currentUrl = nextUrl;

    if (!sameLoaded) {
      this.video.src = url;
      this.video.load();
      const loaded = await this.waitFor('loadeddata', token);
      if (!loaded || token !== this.switchToken) return false;
    }

    this.syncTextureSize();

    if (autoplay) {
      if (sameLoaded) this.video.currentTime = 0;
      this.video.muted = false;
      try {
        await this.video.play();
      } catch (error) {
        if (token === this.switchToken) {
          this.loadingPlay = false;
          if (error?.name !== 'AbortError') console.warn(error);
        }
        return false;
      }
      if (token !== this.switchToken) {
        this.video.pause();
        return false;
      }
      this.loadingPlay = false;
      this.playing = true;
      this.texture.needsUpdate = true;
      this.sample(this.video, true);
      return true;
    }

    this.loadingPlay = false;
    return this.seekPreview(token);
  }

  async play() {
    const token = ++this.switchToken;
    this.cleanupLoad?.();
    this.loadingPlay = true;
    if (this.atPreview) {
      this.video.currentTime = 0;
      this.atPreview = false;
    }
    this.video.muted = false;
    try {
      await this.video.play();
    } catch (error) {
      if (token === this.switchToken) this.loadingPlay = false;
      throw error;
    }
    if (token !== this.switchToken) return false;
    this.loadingPlay = false;
    this.playing = true;
    this.syncTextureSize();
    this.texture.needsUpdate = true;
    return true;
  }

  pause() {
    this.switchToken++;
    this.cleanupLoad?.();
    this.loadingPlay = false;
    this.video.pause();
    this.playing = false;
  }

  // The poster's light again, after the film stops.
  showPoster() {
    if (this.posterImage) this.sample(this.posterImage);
  }

  rewind() {
    this.atPreview = false;
    this.video.currentTime = 0;
  }
}
