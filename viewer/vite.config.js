import { defineConfig } from 'vite';
import fs from 'node:fs';
import path from 'node:path';

// The gameplay recordings (archive/recordings, ~3 GB) are served from disk at
// /recordings/ rather than copied into public/, with Range support for seeking.
const RECORDINGS = path.resolve(__dirname, '../archive/recordings');

// Seeking aborts the previous range request; close its file then, or a long
// detection run exhausts file handles (EMFILE) and the server dies.
function send(file, res, range) {
  const stream = fs.createReadStream(file, range);
  res.on('close', () => stream.destroy());
  stream.on('error', () => res.destroy());
  stream.pipe(res);
}

function recordings() {
  const setup = server => {
    server.middlewares.use('/recordings', (req, res, next) => {
      const file = path.join(RECORDINGS, decodeURIComponent(req.url.split('?')[0]));
      if (!file.startsWith(RECORDINGS) || !fs.existsSync(file)) return next();
      const size = fs.statSync(file).size;
      const range = /bytes=(\d*)-(\d*)/.exec(req.headers.range || '');
      if (!range) {
        res.writeHead(200, { 'Content-Length': size, 'Content-Type': 'video/mp4', 'Accept-Ranges': 'bytes' });
        return send(file, res);
      }
      const start = range[1] ? +range[1] : 0;
      const end = range[2] ? +range[2] : Math.min(start + 8 * 1024 * 1024, size - 1);
      res.writeHead(206, {
        'Content-Range': `bytes ${start}-${end}/${size}`, 'Accept-Ranges': 'bytes',
        'Content-Length': end - start + 1, 'Content-Type': 'video/mp4',
      });
      send(file, res, { start, end });
    });
  };
  return { name: 'recordings', configureServer: setup, configurePreviewServer: setup };
}

// GET /frames/<video>?t=<seconds>: the recording's frame at t from the frame store (analysis/scripts/frame_store.py,
// F4): a JPEG of the game panel, 404 when that frame is not stored (the caller seeks the video instead)
const FRAMES = path.resolve(__dirname, '../archive/frames');

function frames() {
  const setup = server => {
    const indexes = new Map();
    const index = video => {
      if (!indexes.has(video)) {
        const p = path.join(FRAMES, video + '.json');
        indexes.set(video, fs.existsSync(p) ? JSON.parse(fs.readFileSync(p, 'utf-8')) : null);
      }
      return indexes.get(video);
    };
    server.middlewares.use('/frames', (req, res, next) => {
      const u = new URL(req.url, 'http://x');
      const video = decodeURIComponent(u.pathname.slice(1)).replace(/[^\w.-]/g, '');
      const ix = index(video), t = +u.searchParams.get('t');
      // the frame shown at t (frame_store.frame_index)
      const hit = ix && Number.isFinite(t) && ix.frames[Math.floor(t * ix.fps + 1e-6)];
      if (!hit) { res.statusCode = 404; return res.end(); }
      const [start, len] = hit;
      res.writeHead(200, { 'Content-Type': 'image/jpeg', 'Content-Length': len, 'X-Crop': ix.crop.join(',') });
      send(path.join(FRAMES, video + '.pack'), res, { start, end: start + len - 1 });
    });
  };
  return { name: 'frames', configureServer: setup, configurePreviewServer: setup };
}

// POST /__snap?name=x with a PNG body saves it to ../archive/snaps/x.png
// (full-resolution frames for checking the viewer against the recordings);
// POST /__save?name=x.json saves detection results to ../archive/detect/.
const SNAPS = path.resolve(__dirname, '../archive/snaps');
const DETECT = path.resolve(__dirname, '../archive/detect');

function snaps() {
  const setup = server => {
    const save = (dir, ext) => (req, res) => {
      const name = new URL(req.url, 'http://x').searchParams.get('name').replace(/[^\w.-]/g, '_');
      const chunks = [];
      req.on('data', c => chunks.push(c));
      req.on('end', () => {
        fs.mkdirSync(dir, { recursive: true });
        fs.writeFileSync(path.join(dir, name + ext), Buffer.concat(chunks));
        res.end('ok');
      });
    };
    server.middlewares.use('/__snap', save(SNAPS, '.png'));
    server.middlewares.use('/__save', save(DETECT, ''));
  };
  return { name: 'snaps', configureServer: setup, configurePreviewServer: setup };
}

// `vite preview` of a build (e.g. a long detection run, isolated from source edits):
// public/ (~1 GB) is served from disk instead of being copied into the build.
const PUBLIC = path.resolve(__dirname, 'public');
const TYPES = { '.json': 'application/json', '.png': 'image/png', '.ogg': 'audio/ogg', '.webm': 'video/webm',
                '.js': 'text/javascript', '.fnt': 'text/xml', '.moc3': 'application/octet-stream' };

function publicFromDisk() {
  return {
    name: 'public-from-disk',
    configurePreviewServer(server) {
      server.middlewares.use((req, res, next) => {
        const file = path.join(PUBLIC, decodeURIComponent(req.url.split('?')[0]));
        if (!file.startsWith(PUBLIC) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) return next();
        res.setHeader('Content-Type', TYPES[path.extname(file)] || 'application/octet-stream');
        send(file, res);
      });
    },
  };
}

// Linear-light Live2D (renderer fidelity, 2026-11-17): the client's shader (Stella/Live2D Cubism/Rigel-Unlit) outputs
// premultiplied LINEAR colour per drawable, and the project renders in linear colour space, so drawables blend in linear
// light. pixi-live2d-display blends the sRGB texture values as they are. With ?l2dlinear=1 (index.html sets
// globalThis.__L2D_LINEAR before the modules load) the three drawing shaders convert each texture sample to linear
// premultiplied colour; stage.js then renders the card layer into a half-float buffer and converts back in its filter.
function linearLive2D() {
  const NAMES = ['fragmentShaderSrcPremultipliedAlpha', 'fragmentShaderSrcMaskPremultipliedAlpha', 'fragmentShaderSrcMaskInvertedPremultipliedAlpha'];
  const LIN = 'vec4 l2dLin(vec4 c){if(c.a<=0.0)return c;vec3 s=clamp(c.rgb/c.a,0.0,1.0);'
    + 'vec3 l=mix(s/12.92,pow((s+0.055)/1.055,vec3(2.4)),step(0.04045,s));return vec4(l*c.a,c.a);}';
  return {
    name: 'linear-live2d',
    transform(code, id) {
      if (!/pixi-live2d-display[\\/]dist[\\/]cubism4\.es\.js$/.test(id)) return null;
      let out = code, n = 0;
      for (const name of NAMES) {
        const re = new RegExp(`const ${name} = ("(?:[^"\\\\]|\\\\.)*");`);
        const m = re.exec(out);
        if (!m) continue;
        const src = JSON.parse(m[1]);
        const lin = src.replace(/precision mediump float;/, `precision mediump float;${LIN}`)
          .replace(/texture2D\(s_texture0\s*,\s*v_texCoord\)/g, 'l2dLin(texture2D(s_texture0, v_texCoord))');
        out = out.replace(m[0], `const ${name} = globalThis.__L2D_LINEAR ? ${JSON.stringify(lin)} : ${m[1]};`);
        n++;
      }
      if (n !== NAMES.length) this.warn(`linear-live2d: patched ${n} of ${NAMES.length} shaders`);
      return { code: out, map: null };
    },
  };
}

export default defineConfig({
  plugins: [recordings(), frames(), snaps(), publicFromDisk(), linearLive2D()],
  server: { port: 5180 },
  build: { copyPublicDir: false },
  preview: { port: 5181 },
});
