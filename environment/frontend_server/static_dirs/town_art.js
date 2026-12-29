// ============================================================
// Illustrated art, painted onto canvases at runtime. No image assets.
// Coordinates are world pixels: 140 x 100 tiles of 32px.
// ============================================================
const TownArt = (() => {
  const TILE = 32, WORLD_W = 140 * TILE, WORLD_H = 100 * TILE;

  function rng(seed) {
    let s = 0;
    for (const c of String(seed)) s = (s * 31 + c.charCodeAt(0)) >>> 0;
    return () => {
      s = (s + 0x6D2B79F5) >>> 0;
      let t = Math.imul(s ^ (s >>> 15), 1 | s);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function canvas(w, h) {
    const c = document.createElement('canvas');
    c.width = Math.ceil(w); c.height = Math.ceil(h);
    return c;
  }

  function shade(hex, f) {
    const n = parseInt(hex.slice(1), 16);
    const ch = v => Math.max(0, Math.min(255, Math.round(f < 0 ? v * (1 + f) : v + (255 - v) * f)));
    return '#' + [n >> 16, (n >> 8) & 255, n & 255].map(v => ch(v).toString(16).padStart(2, '0')).join('');
  }

  const NAMED = {
    black: '#2b2422', brown: '#6b4128', auburn: '#8c3b2a', blonde: '#e3c172', red: '#b5482f', ginger: '#c8662d',
    grey: '#a8a5a0', gray: '#a8a5a0', silver: '#c9c9cf', white: '#f1eee8', blue: '#4f7cac', navy: '#2f4266',
    green: '#5b8a5a', olive: '#7d7a42', teal: '#3e8f8a', purple: '#7b5ea7', violet: '#7b5ea7', pink: '#e08fa6',
    yellow: '#e8c24a', gold: '#d9a93a', orange: '#e0823d', cream: '#eee2c4', tan: '#cfa77a', beige: '#d9c3a0',
    hazel: '#8a6a32', amber: '#b9802f', maroon: '#7d2f36', charcoal: '#454449', lavender: '#b3a1d6',
    fair: '#f3cfae', pale: '#f6d9c0', light: '#efc6a0', medium: '#c98f62', dark: '#7a4a2b', deep: '#5c3620',
  };
  function color(value, fallback) {
    const v = String(value || '').trim().toLowerCase();
    if (/^#[0-9a-f]{6}$/.test(v)) return v;
    if (NAMED[v]) return NAMED[v];
    const word = v.split(/[\s-]+/).reverse().find(w => NAMED[w]);
    return word ? NAMED[word] : fallback;
  }

  function blob(ctx, x, y, rx, ry, fill, rot) {
    ctx.fillStyle = fill;
    ctx.beginPath(); ctx.ellipse(x, y, rx, ry, rot || 0, 0, Math.PI * 2); ctx.fill();
  }
  function box(ctx, x, y, w, h, r, fill, stroke) {
    r = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (stroke) { ctx.strokeStyle = stroke; ctx.stroke(); }
  }
  function poly(ctx, pts, fill) {
    ctx.fillStyle = fill; ctx.beginPath();
    pts.forEach((p, i) => i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]));
    ctx.closePath(); ctx.fill();
  }

  // ---------- terrain ----------
  const GROUND = {
    spring: { base: ['#9cc96b', '#86bb62'], patch: ['#b3d97c', '#77ab55', '#a5cf6c'], flower: ['#fff3f6', '#f7b9cc', '#ffe27a', '#cdb7f2'] },
    summer: { base: ['#93bf5c', '#7cae52'], patch: ['#b4cf6a', '#6b9c45', '#a9c862'], flower: ['#ffe27a', '#ffffff', '#f48a5f'] },
    autumn: { base: ['#b9ad62', '#a29a55'], patch: ['#cdb266', '#8f8a48', '#c59a52'], flower: ['#d9772f', '#b9472c', '#e8b64a'] },
    winter: { base: ['#e6ecef', '#d3dee6'], patch: ['#f7fafb', '#c6d3de', '#eef2f4'], flower: ['#ffffff', '#b9cbd9'] },
  };

  // Roads in tile coordinates: [start, control, end] curves.
  const PATHS = [
    // main street and park
    [[22, 47], [34, 43], [47, 46]], [[47, 46], [52, 33], [64, 34]], [[64, 34], [86, 37], [104, 32]],
    [[104, 32], [110, 30], [112, 23]], [[104, 32], [118, 30], [121, 23]], [[104, 32], [106, 46], [119, 40]],
    [[47, 46], [50, 61], [62, 59]], [[62, 59], [80, 56], [97, 60]],
    // shops
    [[57, 34], [55, 28], [57, 23]], [[75, 35], [79, 29], [77, 22]], [[64, 34], [60, 40], [63, 46]],
    [[75, 35], [81, 39], [78, 46]], [[88, 35], [92, 40], [90, 46]], [[47, 46], [45, 43], [47, 41]],
    // homes
    [[50, 57], [30, 54], [22, 64]], [[30, 56], [28, 60], [30, 64]], [[40, 55], [40, 60], [38, 64]],
    [[58, 59], [54, 65], [56, 72]], [[74, 58], [77, 65], [74, 72]], [[90, 59], [95, 65], [92, 72]],
    [[36, 45], [24, 36], [28, 23]],
  ];
  const POND = { x: 24, y: 50, rx: 4.6, ry: 2.6 };
  // A stream down the east side, as points in tiles.
  const STREAM = [[139, 44], [131, 52], [134, 62], [122, 70], [118, 80], [104, 85], [96, 100]];

  function strokeStream(ctx, width, style) {
    ctx.strokeStyle = style; ctx.lineWidth = width; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    ctx.beginPath();
    ctx.moveTo(STREAM[0][0] * TILE, STREAM[0][1] * TILE);
    for (let i = 1; i < STREAM.length - 1; i++) {
      const [x, y] = STREAM[i], [nx, ny] = STREAM[i + 1];
      ctx.quadraticCurveTo(x * TILE, y * TILE, (x + nx) / 2 * TILE, (y + ny) / 2 * TILE);
    }
    const end = STREAM[STREAM.length - 1];
    ctx.lineTo(end[0] * TILE, end[1] * TILE);
    ctx.stroke();
  }

  /** A small tile of light and dark speckle, repeated over the ground as paper-like grain. */
  let grainTile = null;
  function grain() {
    if (grainTile) return grainTile;
    grainTile = canvas(160, 160);
    const ctx = grainTile.getContext('2d'), image = ctx.createImageData(160, 160), random = rng('grain');
    for (let i = 0; i < image.data.length; i += 4) {
      const v = random() < 0.5 ? 30 : 250;
      image.data.set([v, v, v * 0.9, random() * 34], i);
    }
    ctx.putImageData(image, 0, 0);
    return grainTile;
  }

  /** Thick clumps of longer grass, so the meadow is not one flat green. */
  function meadow(ctx, g, random, winter) {
    for (let i = 0; i < 150; i++) {
      const cx = random() * WORLD_W, cy = random() * WORLD_H, rx = 40 + random() * 110;
      const tone = shade(g.base[random() < 0.5 ? 0 : 1], random() < 0.55 ? -0.2 : 0.16);
      blob(ctx, cx, cy, rx, rx * 0.55, tone + (winter ? '18' : '30'), random() - 0.5);
      for (let k = 0; k < rx; k++) {
        const a = random() * Math.PI * 2, d = Math.sqrt(random());
        const x = cx + Math.cos(a) * d * rx, y = cy + Math.sin(a) * d * rx * 0.55;
        line(ctx, [[x, y], [x + (random() - 0.5) * 6, y - 5 - random() * 8]], shade(tone, (random() - 0.5) * 0.3), 1.6);
      }
    }
  }

  /** Dirt trodden between doorways that are near each other, plus a bald patch at each step. */
  function desirePaths(ctx, doors, winter) {
    const random = rng('desire'), walked = new Set();
    const dirt = winter ? ['#b9ac9a', '#a99c8a'] : ['#b28c58', '#9c7848', '#c3a06a'];
    const scuff = (x, y, r, alpha) => blob(ctx, x, y, r, r * 0.6, dirt[Math.floor(random() * dirt.length)] + alpha);
    doors.forEach(([x, y], i) => {
      for (let k = 0; k < 46; k++) scuff(x + (random() - 0.5) * 90, y + 8 + random() * 30, 6 + random() * 12, '55');
      doors.map(([ox, oy], j) => ({ j, d: Math.hypot(ox - x, oy - y) })).filter(o => o.j !== i && o.d < 900)
        .sort((a, b) => a.d - b.d).slice(0, 2).forEach(({ j, d }) => {
          const key = Math.min(i, j) + '-' + Math.max(i, j);
          if (walked.has(key)) return;
          walked.add(key);
          const [ox, oy] = doors[j], mx = (x + ox) / 2 + (random() - 0.5) * 120, my = Math.max(y, oy) + 46 + random() * 60;
          for (let t = 0; t <= 1; t += 7 / Math.max(120, d)) {
            const u = 1 - t;
            const px = u * u * x + 2 * u * t * mx + t * t * ox, py = u * u * (y + 14) + 2 * u * t * my + t * t * (oy + 14);
            scuff(px + (random() - 0.5) * 12, py + (random() - 0.5) * 9, 5 + random() * 7, '48');
            if (random() < 0.12) scuff(px + (random() - 0.5) * 34, py + (random() - 0.5) * 24, 2 + random() * 2, 'aa');
          }
        });
    });
  }

  /** Set stones edging both sides of the main street. */
  function curbing(ctx, winter) {
    const random = rng('curb');
    for (const [a, c, b] of PATHS.slice(0, 9)) {
      const length = Math.hypot(b[0] - a[0], b[1] - a[1]) * TILE;
      for (let t = 0; t <= 1; t += 17 / length) {
        const u = 1 - t;
        const x = (u * u * a[0] + 2 * u * t * c[0] + t * t * b[0]) * TILE, y = (u * u * a[1] + 2 * u * t * c[1] + t * t * b[1]) * TILE;
        const tx = u * (c[0] - a[0]) + t * (b[0] - c[0]), ty = u * (c[1] - a[1]) + t * (b[1] - c[1]);
        const n = Math.hypot(tx, ty) || 1, angle = Math.atan2(ty, tx);
        for (const side of [-39, 39]) {
          const px = x - ty / n * side, py = y + tx / n * side;
          blob(ctx, px + 1, py + 3, 9, 5, '#3a2f2038', angle);
          blob(ctx, px, py, 8.5, 5, shade(winter ? '#cdd2d4' : '#aaa493', (random() - 0.5) * 0.24), angle);
          blob(ctx, px - 1, py - 1.5, 5, 2, '#ffffff40', angle);
        }
      }
    }
  }

  /** Paint the whole ground for a season at half resolution. doors are [x, y] world pixels. */
  function terrain(target, season, doors = []) {
    const g = GROUND[season] || GROUND.spring;
    const ctx = target.getContext('2d');
    const random = rng('ground');
    ctx.save();
    ctx.setTransform(0.5, 0, 0, 0.5, 0, 0);

    const grad = ctx.createLinearGradient(0, 0, WORLD_W, WORLD_H);
    grad.addColorStop(0, g.base[0]); grad.addColorStop(1, g.base[1]);
    ctx.fillStyle = grad; ctx.fillRect(0, 0, WORLD_W, WORLD_H);

    for (let i = 0; i < 520; i++) {
      const x = random() * WORLD_W, y = random() * WORLD_H, r = 60 + random() * 200;
      const tone = g.patch[Math.floor(random() * g.patch.length)];
      const soft = ctx.createRadialGradient(x, y, 0, x, y, r);
      soft.addColorStop(0, tone + 'a0'); soft.addColorStop(1, tone + '00');
      ctx.fillStyle = soft; ctx.fillRect(x - r, y - r, r * 2, r * 2);
    }
    ctx.lineCap = 'round';
    for (let i = 0; i < 5200; i++) { // grass tufts
      const x = random() * WORLD_W, y = random() * WORLD_H;
      ctx.strokeStyle = shade(g.base[1], random() < 0.5 ? -0.18 : 0.22);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(x - 4, y - 6); ctx.quadraticCurveTo(x - 1, y - 2, x, y);
      ctx.quadraticCurveTo(x + 1, y - 4, x + 5, y - 8); ctx.stroke();
    }

    meadow(ctx, g, rng('meadow'), season === 'winter');

    // layered texture: soil speckle, clover and pebbles
    for (let i = 0; i < 9000; i++) {
      blob(ctx, random() * WORLD_W, random() * WORLD_H, 2 + random() * 2, 2 + random() * 1.5,
        shade(g.base[1], (random() - 0.55) * 0.42) + '99');
    }
    for (let i = 0; i < 420; i++) {
      const x = random() * WORLD_W, y = random() * WORLD_H;
      if (i % 5) for (const [dx, dy] of [[0, -5], [-5, 3], [5, 3]]) blob(ctx, x + dx, y + dy, 5, 5, shade(g.base[1], season === 'winter' ? 0.5 : -0.14));
      else { blob(ctx, x + 2, y + 3, 9, 5, '#00000022'); blob(ctx, x, y, 8, 6, '#b7b3a8'); blob(ctx, x - 2, y - 2, 4, 3, '#d9d5cb'); }
    }

    // water with a sandy bank
    strokeStream(ctx, 96, season === 'winter' ? '#c2ccd2' : '#d9c68f');
    strokeStream(ctx, 70, season === 'winter' ? '#a9cbdd' : '#63aac4');
    strokeStream(ctx, 34, season === 'winter' ? '#bedae8' : '#4f97b8');
    blob(ctx, POND.x * TILE, POND.y * TILE, POND.rx * TILE + 14, POND.ry * TILE + 14, season === 'winter' ? '#c2ccd2' : '#d9c68f');
    const water = ctx.createRadialGradient(POND.x * TILE, POND.y * TILE, 10, POND.x * TILE, POND.y * TILE, POND.rx * TILE);
    water.addColorStop(0, season === 'winter' ? '#c9e2ee' : '#3f87ab'); water.addColorStop(1, season === 'winter' ? '#a9cbdd' : '#77bdd0');
    blob(ctx, POND.x * TILE, POND.y * TILE, POND.rx * TILE, POND.ry * TILE, water);
    // reflections of the bank and sky, lily pads, stones and reeds
    ctx.save();
    ctx.beginPath(); ctx.ellipse(POND.x * TILE, POND.y * TILE, POND.rx * TILE, POND.ry * TILE, 0, 0, Math.PI * 2); ctx.clip();
    blob(ctx, POND.x * TILE, (POND.y - POND.ry) * TILE, POND.rx * TILE, 30, 'rgba(35,80,50,0.28)');
    for (let i = 0; i < 26; i++) {
      const x = (POND.x + (random() - 0.5) * POND.rx * 1.7) * TILE, y = (POND.y + (random() - 0.5) * POND.ry * 1.6) * TILE;
      blob(ctx, x, y, 14 + random() * 26, 2.2, 'rgba(255,255,255,0.22)');
    }
    ctx.restore();
    for (let i = 0; i < 44; i++) {
      const t = i / 44 * Math.PI * 2, x = POND.x * TILE + Math.cos(t) * (POND.rx * TILE + 8), y = POND.y * TILE + Math.sin(t) * (POND.ry * TILE + 8);
      if (i % 3) { blob(ctx, x, y, 7 + random() * 5, 5 + random() * 3, '#a39d8f'); blob(ctx, x - 2, y - 2, 4, 2.5, '#d3cdbd'); }
      else for (let k = -2; k <= 2; k++) line(ctx, [[x + k * 4, y], [x + k * 6, y - 22 - random() * 14]], season === 'winter' ? '#9a9b86' : '#4f7f3f', 3);
    }
    if (season !== 'winter') for (const [dx, dy] of [[-2.2, 0.6], [-1.6, 1.1], [2.1, -0.7], [1.2, 1.3]]) {
      blob(ctx, (POND.x + dx) * TILE, (POND.y + dy) * TILE, 14, 8, '#4f8a45');
      blob(ctx, (POND.x + dx) * TILE + 3, (POND.y + dy) * TILE - 3, 4, 4, '#f7b9cc');
    }

    // curved paths: soft verge, packed earth, then pebbles
    const snowy = season === 'winter';
    const layers = [[82, snowy ? '#bfc6c955' : '#8a7a4a44'], [66, snowy ? '#cbbfae' : '#cfb47c'], [50, snowy ? '#d8cfc0' : '#e2ca93']];
    for (const [width, style] of layers) {
      ctx.strokeStyle = style; ctx.lineWidth = width;
      for (const [a, c, b] of PATHS) {
        ctx.beginPath(); ctx.moveTo(a[0] * TILE, a[1] * TILE);
        ctx.quadraticCurveTo(c[0] * TILE, c[1] * TILE, b[0] * TILE, b[1] * TILE); ctx.stroke();
      }
    }
    for (const [a, c, b] of PATHS) {
      for (let i = 0; i < 60; i++) {
        const t = random(), u = 1 - t;
        const x = (u * u * a[0] + 2 * u * t * c[0] + t * t * b[0]) * TILE + (random() - 0.5) * 36;
        const y = (u * u * a[1] + 2 * u * t * c[1] + t * t * b[1]) * TILE + (random() - 0.5) * 36;
        blob(ctx, x, y, 2 + random() * 3, 2 + random() * 2, random() < 0.5 ? '#b99d6a88' : '#f1dfb288');
      }
    }
    curbing(ctx, snowy);
    desirePaths(ctx, doors, snowy);
    // town square
    blob(ctx, 47 * TILE, 46 * TILE, 150, 104, snowy ? '#d8cfc0' : '#e2ca93');
    ctx.strokeStyle = '#b99d6a'; ctx.lineWidth = 3;
    for (const r of [30, 62, 96]) { ctx.beginPath(); ctx.ellipse(47 * TILE, 46 * TILE, r * 1.35, r * 0.92, 0, 0, Math.PI * 2); ctx.stroke(); }

    for (let i = 0; i < 1700; i++) {
      const x = random() * WORLD_W, y = random() * WORLD_H;
      blob(ctx, x, y, 3.5, 3.5, g.flower[Math.floor(random() * g.flower.length)]);
      blob(ctx, x, y, 1.3, 1.3, '#d99a2b');
    }
    ctx.restore();
    ctx.save();
    ctx.fillStyle = ctx.createPattern(grain(), 'repeat');
    ctx.fillRect(0, 0, target.width, target.height);
    ctx.restore();
  }

  // ---------- trees ----------
  const LEAVES = {
    spring: ['#5f9e58', '#79b867', '#f2b8cc'], summer: ['#3f7f47', '#589a52', '#7ab45c'],
    autumn: ['#b8632c', '#d68a33', '#e6b445'], winter: ['#6d8b80', '#8aa79c', '#f4f8fa'],
  };
  function tree(season, variant) {
    const c = canvas(128, 160), ctx = c.getContext('2d');
    const [dark, mid, light] = LEAVES[season] || LEAVES.spring;
    const random = rng('tree' + variant);
    box(ctx, 57, 100, 14, 46, 5, '#7a5236');
    if (variant === 2) { // fir
      [[64, 8, 62, 34], [64, 34, 92, 46], [64, 62, 122, 56]].reverse().forEach(([x, y, w, h], i) => {
        poly(ctx, [[x, y], [x + w / 2, y + h + 12], [x - w / 2, y + h + 12]], i % 2 ? mid : dark);
        if (season === 'winter') poly(ctx, [[x, y], [x + w / 5, y + 18], [x - w / 5, y + 18]], light);
      });
    } else {
      for (const [x, y, r] of [[40, 80, 32], [88, 80, 32], [64, 90, 34]]) blob(ctx, x, y, r, r, dark);
      for (const [x, y, r] of [[46, 58, 32], [82, 56, 30], [64, 40, 32]]) blob(ctx, x, y, r, r, mid);
      for (let i = 0; i < 26; i++) blob(ctx, 30 + random() * 66, 22 + random() * 60, 3 + random() * 6, 3 + random() * 5, light + 'cc');
    }
    return c;
  }

  // ---------- buildings ----------
  const STYLE = {
    house: { wall: '#efdcb8', roof: '#b4553d', w: 208, h: 176 },
    grocery: { wall: '#f1e3c2', roof: '#4f7f5a', w: 272, h: 192, awning: '#c84d45' },
    shop: { wall: '#e9d2ae', roof: '#8a5a86', w: 240, h: 184, awning: '#3f7f8a' },
    school: { wall: '#d9a27c', roof: '#47597a', w: 288, h: 204 },
    library: { wall: '#e8e0ce', roof: '#6f4b3c', w: 272, h: 200 },
    clinic: { wall: '#f4f1ea', roof: '#4f8fa0', w: 256, h: 184 },
    watchtower: { wall: '#b9a58a', roof: '#8d3f35', w: 128, h: 288 },
    workshop: { wall: '#c99b6a', roof: '#59636b', w: 224, h: 176 },
    hall_extension: { wall: '#e6d3ad', roof: '#7a4d6a', w: 272, h: 192 },
    market_stall: { wall: '#caa06c', roof: '#d0563f', w: 144, h: 128 },
    bridge: { wall: '#a8784c', roof: '#8a5f3b', w: 224, h: 112 },
    garden: { wall: '#8a6a47', roof: '#6f9c52', w: 224, h: 152 },
    monument: { wall: '#cfd0cc', roof: '#a9aaa6', w: 112, h: 176 },
    porch: { wall: '#b98758', roof: '#7a5236', w: 176, h: 112 },
    bench: { wall: '#a8784c', roof: '#7a5236', w: 112, h: 72 },
    field: { wall: '#8cbf5a', roof: '#6f9c52', w: 224, h: 128 },
  };
  const LABEL = { house: '', grocery: 'GROCERY', shop: 'SHOP', school: 'SCHOOL', library: 'LIBRARY', clinic: 'CLINIC', workshop: 'WORKSHOP', hall_extension: 'HALL' };
  const HOUSE_ROOFS = ['#b4553d', '#8c6a9a', '#4f7896', '#a8743c', '#5e8a63', '#a14b5c'];

  function size(kind) { const s = STYLE[kind] || STYLE.house; return { w: s.w, h: s.h }; }

  /** The front wall sits left of a narrow side wall that recedes up and to the right. */
  function frame(kind) {
    const { w, h } = size(kind);
    const side = Math.min(30, Math.round(w * 0.13)), x0 = 12, x1 = w - 10 - side, base = h - 13;
    return { w, h, side, rise: Math.round(side * 0.6), x0, x1, base, wallTop: Math.round(h * 0.47), ridge: 28, door: Math.round((x0 + x1) / 2) };
  }

  const FLAT = ['bridge', 'garden', 'monument', 'market_stall', 'porch', 'bench', 'field'];

  /** Window rectangles, shared by the building and its lit-window layer. */
  function windows(kind) {
    const { w, x0, x1, wallTop } = frame(kind);
    if (kind === 'watchtower') return [[w / 2 - 14, 76, 28, 30], [w / 2 - 9, 160, 18, 28]];
    if (FLAT.includes(kind)) return [];
    const y = wallTop + 27, out = [[x0 + 12, y, 32, 36], [x1 - 44, y, 32, 36]];
    if (w >= 250) out.push([x0 + 54, y, 28, 36], [x1 - 82, y, 28, 36]);
    return out;
  }

  /** Where smoke leaves the chimney, in canvas pixels; null for things without one. */
  function chimney(kind) {
    if (FLAT.includes(kind)) return null;
    const { w, ridge } = frame(kind);
    return kind === 'watchtower' ? { x: w / 2 + 24, y: 22 } : { x: Math.round(w * 0.66) + 10, y: ridge - 22 };
  }

  /** Where the front door meets the ground, relative to the sprite's bottom centre. */
  function doorOffset(kind) {
    const f = frame(kind);
    return { x: (kind === 'watchtower' ? f.w / 2 : f.door) - f.w / 2, y: f.h - f.base };
  }

  const CURTAINS = ['#c65f54', '#5b8a5a', '#4f7cac', '#d9a93a', '#8c6a9a'];

  /** A framed window with six panes and a pair of tied-back curtains; lit ones glow from inside. */
  function pane(ctx, x, y, w, h, curtain, lit) {
    box(ctx, x - 4, y - 5, w + 8, h + 9, 3, '#f4ead4');
    const g = ctx.createLinearGradient(x, y, x + w * 0.4, y + h);
    g.addColorStop(0, lit ? '#fff0b8' : '#b9dbe6'); g.addColorStop(1, lit ? '#f4a440' : '#4d7488');
    box(ctx, x, y, w, h, 2, g);
    if (!lit) poly(ctx, [[x + w * 0.55, y], [x + w * 0.8, y], [x + w * 0.35, y + h], [x + w * 0.1, y + h]], 'rgba(255,255,255,0.2)');
    const cloth = lit ? shade(curtain, 0.18) : curtain;
    for (const [edge, d] of [[x, 1], [x + w, -1]]) {
      ctx.fillStyle = cloth; ctx.beginPath();
      ctx.moveTo(edge, y); ctx.lineTo(edge + d * w * 0.42, y);
      ctx.quadraticCurveTo(edge + d * w * 0.32, y + h * 0.45, edge + d * w * 0.1, y + h * 0.62);
      ctx.quadraticCurveTo(edge + d * w * 0.24, y + h * 0.82, edge + d * w * 0.2, y + h);
      ctx.lineTo(edge, y + h); ctx.fill();
      line(ctx, [[edge + d * 2, y + h * 0.62], [edge + d * w * 0.14, y + h * 0.62]], shade(cloth, -0.35), 2);
    }
    ctx.lineWidth = 2; ctx.strokeStyle = '#6e4a2e';
    ctx.strokeRect(x, y, w, h);
    line(ctx, [[x + w / 2, y], [x + w / 2, y + h]], '#6e4a2e', 2);
    for (const t of [1 / 3, 2 / 3]) line(ctx, [[x, y + h * t], [x + w, y + h * t]], '#6e4a2e', 1.5);
    box(ctx, x - 6, y + h + 2, w + 12, 6, 2, '#8a5f3b');
    box(ctx, x - 6, y + h + 2, w + 12, 2, 1, '#c8955a');
  }

  /** Siding, brick, ashlar or stucco inside a rectangle that is already painted. */
  function masonry(ctx, kind, x, y, w, h, wall, random) {
    ctx.save(); ctx.beginPath(); ctx.rect(x, y, w, h); ctx.clip();
    if (['school', 'library', 'watchtower'].includes(kind)) {
      const bh = kind === 'school' ? 8 : 13, bw = kind === 'school' ? 18 : 27;
      for (let row = 0, yy = y; yy < y + h; yy += bh, row++) for (let xx = x - (row % 2 ? bw / 2 : 0); xx < x + w; xx += bw) {
        box(ctx, xx + 1, yy + 1, bw - 1.5, bh - 1.5, 2, shade(wall, (random() - 0.55) * 0.26));
        line(ctx, [[xx + 2, yy + 1.5], [xx + bw - 2, yy + 1.5]], 'rgba(255,255,255,0.22)', 1);
      }
    } else if (kind === 'clinic') {
      for (let i = 0; i < w * h / 24; i++) blob(ctx, x + random() * w, y + random() * h, 1.3, 1.3, random() < 0.5 ? '#8a7a5a22' : '#ffffff66');
    } else {
      for (let yy = y; yy < y + h; yy += 9) {
        ctx.fillStyle = shade(wall, (random() - 0.5) * 0.1); ctx.fillRect(x, yy, w, 8);
        line(ctx, [[x, yy + 8.5], [x + w, yy + 8.5]], 'rgba(80,50,25,0.3)', 1.5);
        line(ctx, [[x, yy + 1], [x + w, yy + 1]], 'rgba(255,255,255,0.25)', 1);
        for (let k = 0; k < w / 30; k++) { const gx = x + random() * w; line(ctx, [[gx, yy + 4], [gx + 8, yy + 4]], 'rgba(90,60,30,0.14)', 1); }
      }
    }
    ctx.restore();
  }

  function brickChimney(ctx, x, top, height) {
    box(ctx, x, top, 20, height, 1, '#9a5a45');
    for (let y = top + 4, row = 0; y < top + height; y += 6, row++) {
      line(ctx, [[x, y], [x + 20, y]], '#e2c9ac88', 1);
      for (let xx = x + (row % 2 ? 5 : 10); xx < x + 20; xx += 10) line(ctx, [[xx, y - 6], [xx, y]], '#e2c9ac88', 1);
    }
    ctx.fillStyle = 'rgba(40,20,20,0.22)'; ctx.fillRect(x + 13, top, 7, height);
    box(ctx, x - 3, top - 5, 26, 7, 2, '#6b6560'); box(ctx, x + 5, top - 9, 10, 5, 1, '#4a4440');
  }

  function steps(ctx, cx, top, wide) {
    for (let i = 0; i < 3; i++) {
      const w = wide + i * 12, y = top + i * 4.3;
      box(ctx, cx - w / 2, y, w, 4.5, 1, i % 2 ? '#a7a195' : '#bcb6a8');
      line(ctx, [[cx - w / 2 + 1, y + 0.7], [cx + w / 2 - 1, y + 0.7]], '#e6e1d2', 1);
    }
  }

  /** A door set back into the wall, with panels and a brass knob. */
  function doorway(ctx, cx, base, wall, paint) {
    box(ctx, cx - 23, base - 58, 46, 58, 6, shade(wall, 0.35));
    box(ctx, cx - 19, base - 54, 38, 54, 4, '#35241a');
    box(ctx, cx - 16, base - 50, 33, 50, 3, paint);
    for (const [y, h] of [[base - 45, 15], [base - 25, 19]]) for (const x of [cx - 12, cx + 3]) box(ctx, x, y, 11, h, 2, shade(paint, -0.18), shade(paint, 0.2));
    ctx.fillStyle = 'rgba(0,0,0,0.3)'; ctx.fillRect(cx - 19, base - 54, 5, 54);
    blob(ctx, cx + 11, base - 23, 3.2, 3.2, '#e8c24a'); blob(ctx, cx + 10, base - 24, 1.1, 1.1, '#fff6c8');
  }

  function building(s) {
    const st = STYLE[s.kind] || STYLE.house;
    const c = canvas(st.w, st.h), ctx = c.getContext('2d');
    const { w, h } = st;
    const roof = s.kind === 'house' ? HOUSE_ROOFS[s.structure_id % HOUSE_ROOFS.length] : st.roof;
    const f = frame(s.kind), random = rng('wall' + s.structure_id);

    if (s.kind === 'bridge') {
      box(ctx, 4, 34, w - 8, 60, 14, st.wall);
      for (let x = 12; x < w - 16; x += 18) box(ctx, x, 38, 14, 52, 3, x % 36 < 18 ? '#b98758' : '#9c6f45');
      for (const y of [22, 90]) {
        for (let x = 12; x < w; x += 40) box(ctx, x, y - 8, 8, 26, 3, '#6e4a2e');
        box(ctx, 8, y - 4, w - 16, 7, 3, '#8a5f3b');
      }
    } else if (s.kind === 'garden') {
      box(ctx, 6, 26, w - 12, h - 34, 22, '#6f9c52');
      for (let row = 0; row < 4; row++) {
        box(ctx, 22, 40 + row * 26, w - 44, 16, 8, st.wall);
        for (let x = 32; x < w - 30; x += 18) {
          blob(ctx, x, 46 + row * 26, 7, 6, '#4f8a45');
          blob(ctx, x + 2, 43 + row * 26, 3, 3, ['#f7b9cc', '#ffe27a', '#e9704f', '#ffffff'][Math.floor(random() * 4)]);
        }
      }
    } else if (s.kind === 'porch') {
      box(ctx, 8, h - 34, w - 16, 28, 4, st.wall, '#6e4a2e');
      for (let x = 24; x < w - 10; x += 18) line(ctx, [[x, h - 32], [x, h - 8]], '#8a5f3b', 1.5);
      for (const x of [14, w - 22]) box(ctx, x, 24, 8, h - 52, 2, '#e9ddc4');
      poly(ctx, [[2, 30], [24, 8], [w - 24, 8], [w - 2, 30]], st.roof);
      chair(ctx, 52, h - 22, '#c8955a'); chair(ctx, w - 52, h - 22, '#c8955a');
    } else if (s.kind === 'bench') {
      bench(ctx, w / 2, h - 16, w - 30, st.wall);
    } else if (s.kind === 'field') {
      box(ctx, 4, 12, w - 8, h - 18, 30, st.wall, st.roof);
      line(ctx, [[w / 2, 16], [w / 2, h - 10]], '#f4f7e8', 2);
      ctx.strokeStyle = '#f4f7e8'; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(w / 2, h / 2 + 3, 22, 0, Math.PI * 2); ctx.stroke();
      for (const x of [14, w - 20]) box(ctx, x, h / 2 - 20, 6, 42, 2, '#ffffff', '#8a8a8a');
    } else if (s.kind === 'monument') {
      blob(ctx, w / 2, h - 18, 48, 14, '#8f908c');
      box(ctx, 22, h - 52, w - 44, 36, 6, st.roof);
      poly(ctx, [[w / 2 - 20, h - 52], [w / 2 - 12, 34], [w / 2, 12], [w / 2 + 12, 34], [w / 2 + 20, h - 52]], st.wall);
      poly(ctx, [[w / 2, 12], [w / 2 + 12, 34], [w / 2 + 20, h - 52], [w / 2, h - 52]], '#b6b7b2');
    } else if (s.kind === 'market_stall') {
      for (const x of [16, w - 24]) box(ctx, x, 40, 8, h - 46, 3, '#7a5236');
      box(ctx, 14, h - 50, w - 28, 34, 6, st.wall);
      for (let x = 28; x < w - 28; x += 20) blob(ctx, x, h - 50, 9, 8, ['#e9704f', '#8cbf5a', '#e8c24a'][(x / 20 | 0) % 3]);
      for (let i = 0; i < 6; i++) {
        const x = 6 + i * (w - 12) / 6, sw = (w - 12) / 6;
        poly(ctx, [[x + 8, 14], [x + sw - 2, 14], [x + sw, 48], [x, 48]], i % 2 ? '#f6ead2' : roof);
        blob(ctx, x + sw / 2, 48, sw / 2, 8, i % 2 ? '#f6ead2' : roof);
      }
    } else if (s.kind === 'watchtower') {
      const wall = [[28, f.base], [40, 112], [w - 40, 112], [w - 28, f.base]];
      poly(ctx, wall, st.wall);
      ctx.save(); ctx.beginPath(); wall.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)); ctx.clip();
      masonry(ctx, s.kind, 28, 112, w - 56, f.base - 112, st.wall, random);
      ctx.fillStyle = 'rgba(40,25,30,0.2)'; ctx.fillRect(w * 0.64, 112, w, f.base);
      ctx.restore();
      box(ctx, 16, 62, w - 32, 54, 4, shade(st.wall, 0.12));
      masonry(ctx, 'house', 16, 62, w - 32, 54, shade(st.wall, 0.12), random);
      box(ctx, 8, 110, w - 16, 10, 3, '#7a5236');
      for (let x = 14; x < w - 12; x += 14) box(ctx, x, 96, 4, 16, 1, '#8a5f3b');
      box(ctx, 8, 94, w - 16, 5, 2, '#8a5f3b');
      brickChimney(ctx, w / 2 + 14, 27, 26);
      const outline = [[2, 68], [w / 2, 8], [w - 2, 68]];
      poly(ctx, outline, roof);
      shingles(ctx, outline, roof, 14, 68, w, random);
      poly(ctx, [[w / 2, 8], [w - 2, 68], [w / 2, 68]], 'rgba(30,10,25,0.2)');
      line(ctx, [[2, 68], [w / 2, 8], [w - 2, 68]], shade(roof, -0.35), 5);
      blob(ctx, w / 2, 8, 5, 7, '#d9a93a');
      doorway(ctx, w / 2, f.base, st.wall, '#6e4a2e');
      steps(ctx, w / 2, f.base, 46);
    } else {
      const { x0, x1, side, rise, base, wallTop, ridge, door } = f;
      const apex = x1 + side / 2;
      // side wall and gable, in shade
      const flank = [[x1, base], [x1 + side, base - rise], [x1 + side, wallTop - rise], [apex, ridge + 8], [x1, wallTop]];
      poly(ctx, flank, shade(st.wall, -0.24));
      for (let t = 9; t < base - ridge; t += 9) {
        ctx.save(); ctx.beginPath(); flank.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)); ctx.clip();
        line(ctx, [[x1, base - t], [x1 + side, base - rise - t]], 'rgba(60,35,20,0.28)', 1.3);
        ctx.restore();
      }
      poly(ctx, [[x1 + 8, wallTop + 34], [x1 + side - 7, wallTop + 34 - rise * 0.55], [x1 + side - 7, wallTop + 58 - rise * 0.55], [x1 + 8, wallTop + 58]], '#4d6d80');
      // front wall
      ctx.fillStyle = st.wall; ctx.fillRect(x0, wallTop, x1 - x0, base - wallTop);
      masonry(ctx, s.kind, x0, wallTop, x1 - x0, base - wallTop, st.wall, random);
      // stone footing and corner boards
      for (let x = x0; x < x1; x += 17) box(ctx, x, base - 9, Math.min(16, x1 - x), 10, 3, shade('#9d9484', (random() - 0.5) * 0.3));
      poly(ctx, [[x1, base - 9], [x1 + side, base - rise - 9], [x1 + side, base - rise], [x1, base + 1]], '#7d756a');
      for (const x of [x0 - 1, x1 - 4]) box(ctx, x, wallTop, 6, base - wallTop - 8, 1, shade(st.wall, 0.4));
      // front slope of the roof with overhanging eaves, and the chimney standing through it
      const eave = wallTop + 12;
      const slope = [[x0 - 10, eave], [x0 + 16, ridge], [apex, ridge], [x1 + 9, eave]];
      poly(ctx, slope, roof);
      shingles(ctx, slope, roof, ridge + 4, eave, w, rng('roof' + s.structure_id));
      brickChimney(ctx, Math.round(w * 0.66), ridge - 16, 30);
      // rake boards around the gable, ridge cap and fascia
      line(ctx, [[apex, ridge], [x1 + side + 6, wallTop - rise + 8]], shade(roof, -0.1), 9);
      line(ctx, [[apex, ridge], [x1 + side + 6, wallTop - rise + 8]], shade(roof, 0.25), 2);
      line(ctx, [[apex, ridge], [x1 + 9, eave]], shade(roof, -0.34), 5);
      line(ctx, [[x0 + 16, ridge], [x0 - 10, eave]], shade(roof, -0.3), 5);
      for (let x = x0 + 16; x < apex - 4; x += 12) box(ctx, x, ridge - 5, 12.5, 8, 4, shade(roof, (x - x0) % 24 < 12 ? 0.28 : 0.12));
      box(ctx, x0 - 11, eave - 3, x1 - x0 + 21, 7, 3, shade(roof, -0.32));
      box(ctx, x0 - 9, eave - 3, x1 - x0 + 17, 2, 1, shade(roof, 0.2));
      ctx.fillStyle = 'rgba(30,18,10,0.24)'; ctx.fillRect(x0, eave + 4, x1 - x0, 8); // eave shadow

      doorway(ctx, door, base, st.wall, s.kind === 'house' ? shade(roof, -0.25) : '#7a4b32');
      steps(ctx, door, base, 48);
      if (st.awning) {
        for (let i = 0; i < 10; i++) {
          const x = x0 + 2 + i * (x1 - x0 - 4) / 10, sw = (x1 - x0 - 4) / 10;
          poly(ctx, [[x + 3, eave + 3], [x + sw + 3, eave + 3], [x + sw, eave + 14], [x, eave + 14]], i % 2 ? '#f6ead2' : st.awning);
          blob(ctx, x + sw / 2, eave + 14, sw / 2, 4, i % 2 ? '#f6ead2' : st.awning);
        }
      } else if (s.kind === 'house') {
        for (const x of [door - 30, door + 26]) { box(ctx, x, eave + 14, 5, base - eave - 14, 1, '#f1e6cf'); box(ctx, x - 1, base - 6, 7, 6, 1, '#cbbd9f'); }
        const hood = [[door - 36, eave + 18], [door - 20, eave + 4], [door + 20, eave + 4], [door + 36, eave + 18]];
        poly(ctx, hood, roof);
        shingles(ctx, hood, shade(roof, -0.08), eave + 7, eave + 18, w, random);
        box(ctx, door - 37, eave + 16, 74, 4, 2, shade(roof, -0.32));
      }
      if (s.kind === 'school') {
        box(ctx, door - 22, 4, 44, 36, 4, st.wall);
        poly(ctx, [[door - 29, 12], [door, -8], [door + 29, 12]], roof);
        blob(ctx, door, 26, 9, 10, '#d9a93a');
      }
      if (s.kind === 'library') {
        poly(ctx, [[door - 42, eave + 16], [door, eave - 16], [door + 42, eave + 16]], shade(st.wall, 0.3));
        line(ctx, [[door - 42, eave + 16], [door, eave - 16], [door + 42, eave + 16]], shade(st.wall, -0.25), 3);
        for (const x of [door - 35, door + 27]) { box(ctx, x, eave + 16, 9, base - eave - 16, 3, shade(st.wall, 0.45), '#b9ac93'); box(ctx, x - 2, base - 6, 13, 6, 1, '#cbbd9f'); }
      }
      if (s.kind === 'clinic') {
        blob(ctx, door, wallTop - 14, 19, 19, '#ffffff');
        box(ctx, door - 5, wallTop - 27, 10, 26, 2, '#d5483f');
        box(ctx, door - 13, wallTop - 19, 26, 10, 2, '#d5483f');
      }
    }

    windows(s.kind).forEach(([x, y, ww, wh], i) => pane(ctx, x, y, ww, wh, CURTAINS[(s.structure_id + (i >> 1)) % CURTAINS.length], false));
    const label = LABEL[s.kind];
    if (label && s.kind !== 'clinic') {
      ctx.font = 'bold 14px Georgia, serif';
      const tw = ctx.measureText(label).width + 18;
      const y = s.kind === 'library' ? f.wallTop - 6 : f.wallTop - 22;
      box(ctx, f.door - tw / 2, y, tw, 20, 5, '#5b3d29', '#c8955a');
      ctx.fillStyle = '#ffe9b8'; ctx.textAlign = 'center'; ctx.fillText(label, f.door, y + 15);
    }
    if (!['bridge', 'garden', 'field'].includes(s.kind)) sunlight(ctx, w, h);
    return c;
  }

  /** Overlapping shingles clipped to a roof slope. */
  function shingles(ctx, outline, roof, top, bottom, w, random) {
    ctx.save();
    ctx.beginPath(); outline.forEach((p, i) => i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])); ctx.closePath(); ctx.clip();
    let row = 0;
    for (let y = top; y < bottom; y += 10, row++) {
      for (let x = (row % 2 ? -7 : 0); x < w; x += 14) {
        box(ctx, x + 0.5, y - 3, 13, 14, 5, shade(roof, (random() - 0.55) * 0.3));
        line(ctx, [[x + 2, y + 11], [x + 12, y + 11]], shade(roof, -0.34), 1.5);
      }
    }
    ctx.restore();
  }

  /** Light from the upper left, shade to the lower right, only where something is painted. */
  function sunlight(ctx, w, h) {
    ctx.save(); ctx.globalCompositeOperation = 'source-atop';
    const g = ctx.createLinearGradient(0, 0, w, h);
    g.addColorStop(0, 'rgba(255,232,180,0.24)'); g.addColorStop(0.5, 'rgba(255,232,180,0)'); g.addColorStop(1, 'rgba(32,24,60,0.24)');
    ctx.fillStyle = g; ctx.fillRect(0, 0, w, h);
    ctx.restore();
  }

  /** A soft round contact shadow. */
  function softShadow() {
    const c = canvas(64, 64), ctx = c.getContext('2d');
    const g = ctx.createRadialGradient(32, 32, 4, 32, 32, 32);
    g.addColorStop(0, 'rgba(22,26,16,0.55)'); g.addColorStop(0.6, 'rgba(22,26,16,0.28)'); g.addColorStop(1, 'rgba(22,26,16,0)');
    ctx.fillStyle = g; ctx.fillRect(0, 0, 64, 64);
    return c;
  }

  // ---------- community spaces ----------
  const AMENITY_SIZE = {
    porch_chairs: [190, 132], window_seat: [128, 116], coat_hook: [88, 112], garden_door: [160, 130], memorial_bench: [112, 80],
    hum_kitchen: [72, 72], hum_garden: [80, 72], hum_stairwell: [88, 80], sports_field: [288, 176], haley_chair: [96, 96],
    fast_lane_bench: [128, 72], miso_sunbeam: [128, 150],
  };

  function bench(ctx, x, y, w, wood) {
    for (const lx of [x + 6, x + w - 12]) box(ctx, lx, y + 10, 6, 18, 2, shade(wood, -0.4));
    for (const dy of [-20, -10]) box(ctx, x, y + dy, w, 7, 3, shade(wood, dy < -15 ? 0.12 : 0));
    box(ctx, x - 3, y + 4, w + 6, 10, 4, shade(wood, 0.2));
    for (const lx of [x + 4, x + w - 9]) box(ctx, lx, y - 24, 5, 30, 2, shade(wood, -0.3));
  }

  /** A chair turned a little toward its neighbour: turn is -1 (faces left) or 1. */
  function chair(ctx, x, y, wood, turn = 0) {
    const skew = turn * 7;
    for (const dx of [-12, 10]) line(ctx, [[x + dx - skew, y - 8], [x + dx - skew, y + 8]], shade(wood, -0.45), 3.5); // back legs
    poly(ctx, [[x - 14 - skew, y - 42 - skew * 0.3], [x + 14 - skew, y - 42 + skew * 0.3], [x + 15 - skew * 0.4, y - 8], [x - 15 - skew * 0.4, y - 8]], shade(wood, -0.1));
    for (const dx of [-7, 0, 7]) line(ctx, [[x + dx - skew, y - 37], [x + dx - skew * 0.5, y - 11]], shade(wood, 0.2), 3);
    poly(ctx, [[x - 15 - skew * 0.4, y - 9], [x + 15 - skew * 0.4, y - 9], [x + 17 + skew * 0.4, y], [x - 17 + skew * 0.4, y]], shade(wood, 0.24));
    for (const dx of [-15, 12]) box(ctx, x + dx + skew * 0.4, y - 2, 4, 18, 1, shade(wood, -0.3));
    for (const d of [-1, 1]) line(ctx, [[x + d * 16 - skew, y - 22], [x + d * 17 + skew * 0.4, y - 17], [x + d * 16 + skew * 0.4, y - 2]], shade(wood, 0.05), 3.5);
  }

  function mug(ctx, x, y, paint) {
    ctx.strokeStyle = paint; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(x + 5, y - 5, 3, -1.4, 1.4); ctx.stroke();
    box(ctx, x - 4, y - 10, 9, 10, 2, paint); blob(ctx, x + 0.5, y - 10, 4, 1.4, '#6b4128');
    line(ctx, [[x - 1, y - 14], [x + 1, y - 17], [x - 1, y - 21]], 'rgba(255,255,255,0.55)', 1.2);
  }

  /** Walter's miscellaneous crate: nailed shut, roped and wax sealed. What is inside stays private. */
  function sealedCrate(ctx, x, y) {
    poly(ctx, [[x, y - 24], [x + 7, y - 31], [x + 38, y - 31], [x + 31, y - 24]], '#c99b6a');
    poly(ctx, [[x + 31, y - 24], [x + 38, y - 31], [x + 38, y - 7], [x + 31, y]], '#8a6238');
    box(ctx, x, y - 24, 31, 24, 1, '#b0814e', '#6e4a2e');
    line(ctx, [[x + 2, y - 16], [x + 29, y - 16]], '#6e4a2e', 1); line(ctx, [[x + 2, y - 8], [x + 29, y - 8]], '#6e4a2e', 1);
    line(ctx, [[x + 9, y - 24], [x + 9, y]], '#e2cf9e', 2); line(ctx, [[x + 9, y - 24], [x + 16, y - 31]], '#e2cf9e', 2);
    blob(ctx, x + 9, y - 16, 4.5, 4.5, '#a8323a'); blob(ctx, x + 8, y - 17, 1.5, 1.5, '#e06a6a');
    ctx.fillStyle = '#3f2a18'; ctx.font = 'bold 7px Georgia, serif'; ctx.textAlign = 'center'; ctx.fillText('WALTER', x + 20, y - 3);
  }

  /** The porch posts and roof, a layer of their own so people can stand and sit beneath them. */
  function porchFront() {
    const [w, h] = AMENITY_SIZE.porch_chairs;
    const c = canvas(w, h), ctx = c.getContext('2d');
    for (const x of [10, w - 18]) { box(ctx, x, 30, 8, h - 38, 2, '#9c6f45'); box(ctx, x, 30, 3, h - 38, 1, '#c8955a'); box(ctx, x - 2, h - 14, 12, 7, 1, '#6e4a2e'); }
    for (const [x, d] of [[18, 1], [w - 18, -1]]) line(ctx, [[x, 52], [x + d * 18, 36]], '#7a5236', 4);
    const roof = [[0, 34], [24, 4], [w - 24, 4], [w, 34]];
    poly(ctx, roof, '#8d4a39');
    shingles(ctx, roof, '#8d4a39', 6, 34, w, rng('porchroof'));
    box(ctx, 22, 2, w - 44, 6, 3, '#b06a52'); box(ctx, 0, 31, w, 6, 3, '#6e4a2e');
    sunlight(ctx, w, h);
    return c;
  }

  function flowers(ctx, x, y, n, random) {
    for (let i = 0; i < n; i++) {
      const fx = x + (random() - 0.5) * 24, fy = y + (random() - 0.5) * 10;
      blob(ctx, fx, fy + 4, 4, 3, '#4f8a45'); blob(ctx, fx, fy, 3.2, 3.2, pick(['#f7b9cc', '#ffe27a', '#e9704f', '#ffffff', '#b3a1d6'], random));
    }
  }

  function amenity(key) {
    const [w, h] = AMENITY_SIZE[key] || [64, 64];
    const c = canvas(w, h), ctx = c.getContext('2d');
    const random = rng(key), wood = '#a8743c';
    if (key === 'porch_chairs') {
      // timber deck; the posts and roof are porchFront()
      poly(ctx, [[14, h - 46], [w - 14, h - 46], [w - 2, h - 16], [2, h - 16]], '#b98758');
      for (let y = h - 40; y < h - 17; y += 6) line(ctx, [[8, y], [w - 8, y]], '#8f6236', 1.2);
      box(ctx, 2, h - 16, w - 4, 10, 2, '#8a5f3b');
      for (let x = 14; x < w - 8; x += 24) box(ctx, x, h - 8, 6, 8, 1, '#5b3d29');
      chair(ctx, 52, h - 40, wood, 1); chair(ctx, 112, h - 40, wood, -1);
      box(ctx, 76, h - 40, 16, 4, 1, '#c8955a'); box(ctx, 82, h - 37, 4, 14, 1, '#8a5f3b');
      mug(ctx, 79, h - 40, '#f1eee8'); mug(ctx, 90, h - 40, '#4f7cac');
      sealedCrate(ctx, w - 56, h - 19);
    } else if (key === 'window_seat') {
      // a slice of the library's stone wall with a deep, lamp-lit window
      box(ctx, 4, 6, w - 8, h - 8, 4, '#d8cfbc');
      masonry(ctx, 'library', 4, 6, w - 8, h - 8, '#e0d8c4', random);
      box(ctx, 0, 0, w, 10, 3, '#6f4b3c');
      const g = ctx.createRadialGradient(w - 36, 40, 4, w - 36, 40, 70);
      g.addColorStop(0, '#ffe7a8'); g.addColorStop(1, '#8a5a3a');
      box(ctx, 18, 16, w - 36, 68, 18, g, '#5b3d29');
      line(ctx, [[w / 2, 17], [w / 2, 70]], '#6e4a2e', 3); line(ctx, [[20, 40], [w - 20, 40]], '#6e4a2e', 3);
      for (let x = 24; x < 46; x += 5) box(ctx, x, 30 + (x % 3) * 2, 4, 10 - (x % 3) * 2, 1, pick(['#4f7cac', '#c65f54', '#5b8a5a'], random));
      line(ctx, [[w - 34, 68], [w - 34, 52]], '#5b3d29', 2.5); poly(ctx, [[w - 43, 54], [w - 25, 54], [w - 29, 43], [w - 39, 43]], '#e8a32f');
      box(ctx, 12, h - 36, w - 24, 14, 6, '#b06a8c'); blob(ctx, 32, h - 40, 13, 9, '#e8c24a', -0.3);
      box(ctx, w - 50, h - 42, 22, 6, 2, '#4f7cac'); box(ctx, w - 48, h - 48, 20, 6, 2, '#c65f54');
      box(ctx, 10, h - 23, w - 20, 17, 3, '#8a5f3b'); for (const x of [18, 54, 90]) box(ctx, x, h - 19, 24, 9, 2, '#a8743c', '#6e4a2e');
      box(ctx, w / 2 - 26, 2, 52, 12, 2, '#2f4a3a', '#d9c3a0');
      ctx.fillStyle = '#f4ead4'; ctx.font = 'bold 7px sans-serif'; ctx.textAlign = 'center'; ctx.fillText('QUIET ZONE', w / 2, 11);
    } else if (key === 'coat_hook') {
      // a slice of her house wall under a little shingled hood: the door, and the peg rail beside it
      box(ctx, 1, 10, w - 2, h - 18, 2, '#d8c29a');
      for (let y = 20; y < h - 12; y += 9) line(ctx, [[2, y], [w - 2, y]], '#b59a70', 1.2);
      box(ctx, 1, h - 16, w - 2, 9, 1, '#8f887c');
      poly(ctx, [[0, 14], [8, 1], [w - 8, 1], [w, 14]], '#8a4a3c');
      for (let x = 8; x < w - 8; x += 12) line(ctx, [[x, 4], [x - 2, 13]], '#6b372c', 1.2);
      box(ctx, 6, 8, 40, h - 12, 4, '#f1e6cf'); box(ctx, 11, 14, 30, h - 18, 2, '#7a4b32');
      for (const [y, hh] of [[20, 30], [58, 36]]) box(ctx, 16, y, 20, hh, 2, '#6b3f28', '#9a6a48');
      blob(ctx, 36, 58, 2.8, 2.8, '#e8c24a');
      box(ctx, 48, 28, 36, 7, 2, '#8a5f3b');
      for (const x of [56, 76]) blob(ctx, x, 36, 2.8, 2.8, '#d9a93a');
      poly(ctx, [[53, 36], [59, 36], [68, 76], [62, 80], [50, 78], [45, 72]], '#4f7cac'); // Odette's coat
      line(ctx, [[56, 40], [56, 76]], '#3a5f88', 1.5); poly(ctx, [[50, 38], [56, 46], [62, 38]], '#3a5f88');
      box(ctx, 72, 37, 8, 32, 3, '#d5574a'); box(ctx, 73, 62, 6, 3, 1, '#f1eee8');
      box(ctx, 46, h - 12, 36, 6, 2, '#6e4a2e'); blob(ctx, 56, h - 14, 6, 3, '#4a3020'); blob(ctx, 70, h - 14, 6, 3, '#4a3020');
    } else if (key === 'garden_door') {
      for (const x of [44, w - 44]) for (let y = 34; y < h - 14; y += 13) blob(ctx, x, y, 14, 11, pick(['#4f8a45', '#5f9e58', '#3f7f47'], random));
      box(ctx, 52, 24, 56, h - 30, 27, '#e8e0ce'); box(ctx, 58, 30, 44, h - 36, 21, '#4f8fa0');
      for (const dx of [-11, 0, 11]) line(ctx, [[w / 2 + dx, 54], [w / 2 + dx, h - 12]], '#3f7381', 2);
      blob(ctx, w / 2, 50, 11, 11, '#dff0f4'); box(ctx, w / 2 - 2, 42, 4, 16, 1, '#d5483f'); box(ctx, w / 2 - 8, 48, 16, 4, 1, '#d5483f');
      blob(ctx, w / 2 + 14, h - 40, 3.5, 3.5, '#e8c24a');
      for (let i = 0; i < 16; i++) blob(ctx, 46 + i * 68 / 15, 28 - Math.sin(Math.PI * i / 15) * 16, 7, 6, i % 3 ? '#5f9e58' : '#f2b8cc');
      // herb beds on both sides, with labels, and a watering can
      for (const x of [2, w - 48]) {
        box(ctx, x, h - 24, 46, 16, 3, '#8a5f3b'); box(ctx, x + 3, h - 27, 40, 7, 3, '#5a3f2a');
        for (let i = 0; i < 6; i++) for (let k = 0; k < 4; k++) blob(ctx, x + 7 + i * 6.4 + (k % 2) * 3, h - 27 - k * 3.2, 3.2, 2.2, x < w / 2 ? '#6aa04f' : '#87a98a', k);
        box(ctx, x + 17, h - 22, 12, 8, 1, '#f4ead4');
      }
      box(ctx, 116, h - 14, 18, 13, 4, '#7f9aa6'); line(ctx, [[132, h - 9], [146, h - 17]], '#7f9aa6', 3.5); blob(ctx, 147, h - 18, 3.5, 2.5, '#5f7a86', -0.6);
      ctx.strokeStyle = '#5f7a86'; ctx.lineWidth = 2.5; ctx.beginPath(); ctx.arc(124, h - 14, 8, Math.PI, 2 * Math.PI); ctx.stroke();
    } else if (key === 'memorial_bench') {
      bench(ctx, 14, h - 28, w - 28, '#8a5a36');
      box(ctx, w / 2 - 19, h - 50, 38, 11, 2, '#d9a93a', '#8a6a22'); box(ctx, w / 2 - 17, h - 49, 34, 3, 1, '#f6dc8a');
      for (const d of [-16, 16]) blob(ctx, w / 2 + d, h - 44.5, 1.2, 1.2, '#6e4a2e');
      ctx.fillStyle = '#5b3d1e'; ctx.font = 'bold 6px Georgia, serif'; ctx.textAlign = 'center'; ctx.fillText('REMEMBERED', w / 2, h - 42);
      flowers(ctx, 16, h - 6, 8, random); flowers(ctx, w - 16, h - 6, 8, random);
    } else if (key === 'hum_kitchen') {
      box(ctx, 8, 30, w - 16, h - 34, 6, '#8f7b6a'); box(ctx, 18, 44, w - 36, 20, 8, '#2f2620');
      blob(ctx, w / 2, 58, 12, 6, '#e8823d'); blob(ctx, w / 2, 56, 6, 5, '#ffd35c');
      box(ctx, 4, 26, w - 8, 8, 3, '#6e4a2e'); blob(ctx, 28, 20, 11, 8, '#c9c9cf'); line(ctx, [[37, 18], [45, 13]], '#c9c9cf', 3);
      note(ctx, w - 22, 18);
    } else if (key === 'hum_garden') {
      blob(ctx, w / 2, h - 12, 30, 9, '#8f908c'); box(ctx, 16, h - 34, w - 32, 20, 9, '#b9bab5');
      flowers(ctx, 14, h - 14, 7, random); flowers(ctx, w - 14, h - 18, 7, random); note(ctx, w / 2 - 6, 22); note(ctx, w / 2 + 16, 14);
    } else if (key === 'hum_stairwell') {
      for (let i = 0; i < 5; i++) box(ctx, 8 + i * 13, h - 14 - i * 11, w - 16 - i * 13, 12, 2, shade('#b9a58a', -i * 0.07 + 0.1));
      line(ctx, [[10, h - 34], [w - 18, h - 76]], '#5b3d29', 4);
      for (let i = 0; i < 4; i++) line(ctx, [[18 + i * 16, h - 39 - i * 10.5], [18 + i * 16, h - 20 - i * 11]], '#5b3d29', 2.5);
      note(ctx, 22, 16);
    } else if (key === 'sports_field') {
      box(ctx, 2, 2, w - 4, h - 4, 14, '#5f9e4e');
      for (let x = 10, i = 0; x < w - 10; x += 34, i++) if (i % 2) box(ctx, x, 6, 34, h - 12, 0, '#6cae59');
      ctx.strokeStyle = '#f4f8ee'; ctx.lineWidth = 3;
      box(ctx, 14, 14, w - 28, h - 28, 2, null, '#f4f8ee');
      line(ctx, [[w / 2, 14], [w / 2, h - 14]], '#f4f8ee', 3);
      ctx.beginPath(); ctx.arc(w / 2, h / 2, 28, 0, Math.PI * 2); ctx.stroke();
      for (const x of [14, w - 40]) box(ctx, x, h / 2 - 34, 26, 68, 2, null, '#f4f8ee');
      for (const x of [2, w - 18]) { box(ctx, x, h / 2 - 22, 16, 44, 2, 'rgba(255,255,255,0.35)', '#ffffff'); }
      blob(ctx, w / 2 + 16, h / 2 + 8, 7, 7, '#f1eee8'); blob(ctx, w / 2 + 16, h / 2 + 8, 2.5, 2.5, '#2f2620');
    } else if (key === 'haley_chair') {
      chair(ctx, w / 2 + 10, h - 22, wood, 1);
      // a Rovers jersey on a stand beside the chair, clear of whoever is sitting
      const x = w / 2 - 22, y = h - 68;
      line(ctx, [[x, y + 4], [x, h - 14]], shade(wood, -0.35), 4); // its own little stand
      line(ctx, [[x - 10, h - 12], [x, h - 18], [x + 10, h - 12]], shade(wood, -0.35), 3.5);
      poly(ctx, [[x - 14, y], [x - 24, y + 8], [x - 22, y + 30], [x - 15, y + 28], [x - 14, y + 34], [x + 13, y + 31], [x + 15, y + 12], [x + 21, y + 14], [x + 24, y + 6], [x + 13, y - 2]], '#f1eee8');
      for (const dy of [8, 18, 28]) poly(ctx, [[x - 14, y + dy], [x + 14, y + dy - 2], [x + 14, y + dy + 3], [x - 14, y + dy + 5]], '#2f5fb0');
      ctx.fillStyle = '#c8453c'; ctx.font = 'bold 8px sans-serif'; ctx.textAlign = 'center'; ctx.fillText('ROVERS', x, y + 17);
    } else if (key === 'fast_lane_bench') {
      box(ctx, 0, h - 16, w, 14, 3, '#6b6a70');
      for (let x = 8; x < w - 14; x += 26) box(ctx, x, h - 10, 14, 3, 1, '#f2d35c');
      bench(ctx, 6, h - 40, w - 12, wood);
    } else if (key === 'miso_sunbeam') {
      // warm floorboards where the sun lands, Miso's cushion and saucer
      poly(ctx, [[22, h - 44], [w - 20, h - 44], [w - 4, h - 4], [6, h - 4]], '#b98758');
      for (let y = h - 36; y < h - 4; y += 8) line(ctx, [[14, y], [w - 12, y]], '#8f6236', 1.2);
      const g = ctx.createRadialGradient(w / 2 + 6, h - 24, 4, w / 2 + 6, h - 24, 50);
      g.addColorStop(0, 'rgba(255,230,150,0.85)'); g.addColorStop(1, 'rgba(255,220,130,0)');
      blob(ctx, w / 2 + 6, h - 24, 50, 19, g);
      blob(ctx, w / 2 + 8, h - 25, 26, 11, '#b06a8c'); blob(ctx, w / 2 + 8, h - 27, 19, 7, '#e0a7bd');
      blob(ctx, 30, h - 14, 13, 6.5, '#8fc0d4'); blob(ctx, 30, h - 15, 9.5, 4.5, '#f4f1ea'); blob(ctx, 30, h - 15, 5, 2.2, '#dff0f4');
    }
    if (!['sports_field', 'miso_sunbeam'].includes(key)) sunlight(ctx, w, h);
    return c;
  }

  const PROP_SIZE = { chalkboard: [46, 62], crates: [92, 58], sawhorses: [130, 70], fence: [88, 40], barrel: [36, 48] };

  /** Small things that stand in front of the town's buildings. text is for the chalkboard. */
  function prop(key, text = []) {
    const [w, h] = PROP_SIZE[key];
    const c = canvas(w, h), ctx = c.getContext('2d'), random = rng(key + text.join());
    if (key === 'chalkboard') {
      line(ctx, [[9, 6], [3, h - 3]], '#8a5f3b', 4); line(ctx, [[w - 9, 6], [w - 3, h - 3]], '#8a5f3b', 4);
      box(ctx, 5, 3, w - 10, h - 14, 3, '#2f3f36', '#b07d45');
      ctx.textAlign = 'center';
      text.forEach((t, i) => {
        ctx.font = i ? '7px sans-serif' : 'bold 8px sans-serif'; ctx.fillStyle = i ? '#e8efe6' : '#ffe27a';
        ctx.fillText(t, w / 2, 15 + i * 9);
      });
    } else if (key === 'crates') {
      for (const [x, y, fill] of [[2, h - 2, '#e9704f'], [34, h - 2, '#8cbf5a'], [62, h - 6, '#e8c24a'], [18, h - 24, '#c65a86']]) {
        for (let i = 0; i < 9; i++) blob(ctx, x + 5 + random() * 19, y - 20 - random() * 6, 5, 4.5, shade(fill, (random() - 0.5) * 0.3));
        box(ctx, x, y - 18, 29, 18, 1, '#b0814e', '#6e4a2e');
        line(ctx, [[x + 1, y - 9], [x + 28, y - 9]], '#6e4a2e', 2);
      }
    } else if (key === 'sawhorses') {
      const horse = (x, y) => {
        for (const dx of [4, 36]) { line(ctx, [[x + dx, y - 22], [x + dx - 6, y]], '#8a5f3b', 4); line(ctx, [[x + dx, y - 22], [x + dx + 6, y]], '#9c6f45', 4); }
        box(ctx, x - 2, y - 27, 44, 7, 2, '#c8955a');
      };
      horse(10, h - 4); horse(76, h - 4);
      box(ctx, 4, h - 37, 122, 7, 1, '#e0b77c', '#a8743c'); // the plank, with a spirit level on it
      box(ctx, 46, h - 45, 40, 8, 2, '#d9a93a', '#6b5320'); box(ctx, 61, h - 43, 10, 4, 2, '#cfeecb'); blob(ctx, 66, h - 41, 1.8, 1.8, '#f4fff0');
      for (let i = 0; i < 26; i++) blob(ctx, 20 + random() * 90, h - 4 + random() * 3, 2 + random() * 2, 1.2, '#e6c690');
    } else if (key === 'fence') {
      for (const y of [16, 28]) box(ctx, 0, y, w, 4, 1, '#cbbd9f');
      for (let x = 3; x < w - 6; x += 13) { poly(ctx, [[x, 10], [x + 4, 4], [x + 8, 10], [x + 8, h - 2], [x, h - 2]], '#f1e6cf'); box(ctx, x + 5, 10, 3, h - 12, 0, '#d3c6a8'); }
    } else {
      blob(ctx, w / 2, h - 7, 15, 6, '#6e4a2e'); box(ctx, 3, 8, w - 6, h - 15, 9, '#9c6f45');
      for (const y of [13, h - 16]) box(ctx, 2, y, w - 4, 4, 1, '#54545a');
      blob(ctx, w / 2, 9, 15, 6, '#b98758');
    }
    sunlight(ctx, w, h);
    return c;
  }

  /** Shade under a canopy: overlapping leaf shadows with sun flecks punched through. */
  function dapple() {
    const c = canvas(160, 80), ctx = c.getContext('2d'), random = rng('dapple');
    for (let i = 0; i < 120; i++) {
      const a = random() * Math.PI * 2, d = Math.sqrt(random());
      blob(ctx, 80 + Math.cos(a) * d * 66, 40 + Math.sin(a) * d * 30, 7 + random() * 9, 4 + random() * 5, 'rgba(24,36,22,0.16)', random() * 3);
    }
    ctx.globalCompositeOperation = 'destination-out';
    for (let i = 0; i < 55; i++) blob(ctx, 24 + random() * 112, 14 + random() * 52, 1.5 + random() * 3.5, 1 + random() * 2.2, 'rgba(0,0,0,0.75)');
    return c;
  }

  /** Little loose things: chimney smoke, leaves, butterflies, birds and rain puddles. */
  function fleck(kind) {
    const c = canvas(kind === 'puddle' ? 96 : 32, kind === 'puddle' ? 40 : 32), ctx = c.getContext('2d');
    if (kind === 'smoke') {
      const g = ctx.createRadialGradient(16, 16, 2, 16, 16, 15);
      g.addColorStop(0, 'rgba(236,234,230,0.95)'); g.addColorStop(1, 'rgba(236,234,230,0)');
      ctx.fillStyle = g; ctx.fillRect(0, 0, 32, 32);
    } else if (kind === 'leaf') {
      blob(ctx, 16, 16, 7, 4, '#ffffff', 0.5); line(ctx, [[9, 12], [23, 20]], '#b9b9b9', 1);
    } else if (kind === 'butterfly') {
      for (const d of [-1, 1]) { blob(ctx, 16 + d * 6, 13, 6, 5, '#ffffff', d * 0.4); blob(ctx, 16 + d * 4, 20, 4, 4, '#ffffff'); }
      box(ctx, 15, 9, 2, 14, 1, '#3a2c20');
    } else if (kind === 'bird') {
      ctx.strokeStyle = '#2f2a28'; ctx.lineWidth = 2.5; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(4, 14); ctx.quadraticCurveTo(10, 8, 16, 17); ctx.quadraticCurveTo(22, 8, 28, 14); ctx.stroke();
      blob(ctx, 16, 17, 3.5, 2.5, '#2f2a28');
    } else {
      blob(ctx, 48, 20, 44, 15, 'rgba(70,92,112,0.5)'); blob(ctx, 44, 18, 36, 11, 'rgba(132,168,196,0.6)');
      line(ctx, [[22, 15], [52, 13]], 'rgba(255,255,255,0.75)', 2.5); line(ctx, [[60, 23], [74, 22]], 'rgba(255,255,255,0.5)', 2);
    }
    return c;
  }

  function note(ctx, x, y) {
    blob(ctx, x, y + 12, 5, 4, '#5b3d29', -0.3); line(ctx, [[x + 4, y + 11], [x + 4, y - 4], [x + 12, y]], '#5b3d29', 2.5);
  }

  /** The shaft of light on Miso's spot, drawn additively. */
  function sunbeam() {
    const c = canvas(128, 190), ctx = c.getContext('2d');
    const g = ctx.createLinearGradient(20, 0, 70, 190);
    g.addColorStop(0, 'rgba(255,224,140,0)'); g.addColorStop(1, 'rgba(255,214,120,0.55)');
    poly(ctx, [[2, 0], [40, 0], [116, 168], [24, 172]], g);
    blob(ctx, 70, 168, 50, 18, 'rgba(255,222,130,0.35)');
    return c;
  }


  /** The same windows with lamps lit inside, laid over the building at dusk. */
  function lit(s) {
    const { w, h } = size(s.kind);
    const c = canvas(w, h), ctx = c.getContext('2d');
    windows(s.kind).forEach(([x, y, ww, wh], i) => pane(ctx, x, y, ww, wh, CURTAINS[(s.structure_id + (i >> 1)) % CURTAINS.length], true));
    return c;
  }

  /** The soft spill of light around lit windows, added above the night shade. */
  function glow(kind) {
    const { w, h } = size(kind);
    const c = canvas(w, h), ctx = c.getContext('2d');
    for (const [x, y, ww, wh] of windows(kind)) {
      const g = ctx.createRadialGradient(x + ww / 2, y + wh / 2, 4, x + ww / 2, y + wh / 2, ww * 1.3);
      g.addColorStop(0, 'rgba(255,196,96,0.5)'); g.addColorStop(1, 'rgba(255,160,50,0)');
      ctx.fillStyle = g; ctx.fillRect(x - ww, y - wh, ww * 3, wh * 3);
    }
    return c;
  }

  /** Foundation, the part built so far, and timber scaffolding around it. */
  function site(s) {
    const { w, h } = size(s.kind);
    const c = canvas(w + 32, h + 16), ctx = c.getContext('2d');
    const progress = Math.max(0, Math.min(100, s.progress_pct)) / 100;
    box(ctx, 16, h - 44, w, 52, 10, '#b69b73');
    for (let i = 0; i < 12; i++) blob(ctx, 24 + (i * 47) % (w - 16), h - 4 - (i % 3) * 9, 6, 4, '#94795a');
    if (progress > 0) {
      const finished = building(s), cut = Math.round(h * (1 - progress * 0.85));
      ctx.drawImage(finished, 0, cut, w, h - cut, 16, cut, w, h - cut);
    }
    ctx.strokeStyle = '#b07d45'; ctx.lineWidth = 7; ctx.lineCap = 'round';
    const top = h * 0.16, posts = Math.max(3, Math.round(w / 70));
    for (let i = 0; i <= posts; i++) {
      const x = 8 + i * (w + 16) / posts;
      ctx.beginPath(); ctx.moveTo(x, h + 4); ctx.lineTo(x, top); ctx.stroke();
    }
    ctx.lineWidth = 5;
    for (let y = h - 34; y > top; y -= 44) {
      ctx.strokeStyle = '#c8955a';
      ctx.beginPath(); ctx.moveTo(4, y); ctx.lineTo(w + 28, y); ctx.stroke();
      ctx.strokeStyle = '#8f6236'; ctx.lineWidth = 3;
      for (let i = 0; i < posts; i++) {
        const x = 8 + i * (w + 16) / posts, nx = 8 + (i + 1) * (w + 16) / posts;
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(nx, y + (i % 2 ? 0 : 40)); ctx.stroke();
      }
      ctx.lineWidth = 5;
    }
    box(ctx, w - 30, h - 12, 56, 8, 3, '#c8955a'); box(ctx, w - 24, h - 20, 46, 8, 3, '#b07d45');
    return c;
  }

  // ---------- inside the buildings ----------
  /** How each thing on a floor plan is drawn, centred on x with its foot at y. */
  const FURNITURE = {
    stove(ctx, x, y) {
      box(ctx, x - 15, y - 34, 30, 34, 4, '#3b3b40', '#222');
      for (const dx of [-7, 7]) { blob(ctx, x + dx, y - 30, 5, 3, '#77777d'); blob(ctx, x + dx, y - 30, 2.5, 1.5, '#ff8a3c'); }
      box(ctx, x - 9, y - 18, 18, 11, 2, '#f08a3a'); box(ctx, x - 3, y - 52, 6, 19, 1, '#55555c');
    },
    counter(ctx, x, y) {
      box(ctx, x - 16, y - 24, 32, 24, 2, '#9c6f45', '#5b3d29'); box(ctx, x - 17, y - 30, 34, 8, 2, '#e9e2d0', '#8a7f6c');
      blob(ctx, x - 6, y - 31, 5, 3, '#d9843a'); box(ctx, x + 3, y - 37, 7, 8, 2, '#5d8fb0');
    },
    bed(ctx, x, y) { bedding(ctx, x, y, '#b9564a', '#8a5f3b'); },
    clinic_bed(ctx, x, y) {
      bedding(ctx, x, y, '#8fc3d4', '#c9cdd1');
      box(ctx, x + 6, y - 62, 3, 20, 1, '#9aa0a6'); box(ctx, x + 3, y - 66, 9, 8, 2, '#d5483f');
    },
    table(ctx, x, y) {
      for (const dx of [-25, 25]) { box(ctx, x + dx - 7, y - 14, 14, 9, 3, '#7a5236'); box(ctx, x + dx - 5, y - 6, 3, 6, 1, '#5b3d29'); box(ctx, x + dx + 2, y - 6, 3, 6, 1, '#5b3d29'); }
      box(ctx, x - 3, y - 14, 6, 14, 1, '#6e4a2e'); blob(ctx, x, y - 17, 19, 10, '#b07d45'); blob(ctx, x, y - 19, 17, 8, '#c8955a');
      mug(ctx, x - 7, y - 21, '#d5483f'); mug(ctx, x + 8, y - 19, '#4f7cac');
    },
    desk(ctx, x, y) {
      box(ctx, x - 16, y - 20, 32, 10, 2, '#b98758', '#6e4a2e'); for (const dx of [-14, 11]) box(ctx, x + dx, y - 10, 3, 10, 1, '#6e4a2e');
      box(ctx, x - 7, y - 23, 14, 6, 1, '#fff8ea', '#9a8f7a');
    },
    library_shelf(ctx, x, y) {
      box(ctx, x - 15, y - 54, 30, 54, 2, '#6e4a2e', '#3f2a1c');
      const spines = ['#c65f54', '#4f7cac', '#5b8a5a', '#d9a93a', '#8c6a9a'];
      for (let row = 0; row < 3; row++) for (let i = 0; i < 6; i++) box(ctx, x - 12 + i * 4, y - 50 + row * 17 + (i % 3), 3.4, 13 - (i % 3), 0.5, spines[(row * 2 + i) % 5]);
    },
    window_seat(ctx, x, y) {
      box(ctx, x - 18, y - 58, 36, 30, 3, '#f4ead4'); box(ctx, x - 14, y - 54, 28, 22, 2, '#a9d4e6');
      line(ctx, [[x, y - 54], [x, y - 32]], '#6e4a2e', 2);
      box(ctx, x - 19, y - 18, 38, 18, 3, '#8a5f3b'); box(ctx, x - 17, y - 24, 34, 10, 5, '#b06a8c'); blob(ctx, x - 9, y - 26, 7, 5, '#e8c24a');
    },
    shower(ctx, x, y) {
      box(ctx, x - 15, y - 12, 30, 12, 3, '#d5e6ea', '#7fa0aa');
      box(ctx, x + 10, y - 58, 3, 48, 1, '#8d969c'); box(ctx, x - 1, y - 58, 12, 4, 1, '#8d969c'); blob(ctx, x - 2, y - 53, 6, 3, '#8d969c');
      for (let i = 0; i < 6; i++) line(ctx, [[x - 7 + i * 2.4, y - 48 + (i % 2) * 4], [x - 9 + i * 2.6, y - 36 + (i % 3) * 4]], '#7ec4e8', 1.5);
      box(ctx, x - 16, y - 50, 8, 40, 3, 'rgba(120,180,200,0.45)');
    },
    basin(ctx, x, y) {
      box(ctx, x - 4, y - 18, 8, 18, 2, '#c9cdd1'); blob(ctx, x, y - 21, 13, 7, '#f4f6f7'); blob(ctx, x, y - 22, 9, 4, '#8fd0ee');
      box(ctx, x - 2, y - 33, 4, 8, 1, '#8d969c');
    },
    workshop_bench(ctx, x, y) {
      box(ctx, x - 26, y - 25, 52, 9, 2, '#c8955a', '#6e4a2e'); for (const dx of [-23, 19]) box(ctx, x + dx, y - 16, 5, 16, 1, '#6e4a2e');
      box(ctx, x - 17, y - 33, 4, 10, 1, '#6e4a2e'); box(ctx, x - 22, y - 36, 14, 6, 1, '#6b7078');
      line(ctx, [[x + 2, y - 29], [x + 20, y - 29]], '#8d969c', 3); box(ctx, x - 24, y - 52, 48, 4, 1, '#8a5f3b');
    },
    goods(ctx, x, y) {
      box(ctx, x - 15, y - 38, 30, 38, 2, '#9c6f45', '#5b3d29');
      const things = ['#e9704f', '#8cbf5a', '#e8c24a', '#d9a27c'];
      for (let row = 0; row < 2; row++) for (let i = 0; i < 4; i++) blob(ctx, x - 10 + i * 7, y - 28 + row * 18, 3.6, 4.4, things[(i + row) % 4]);
      line(ctx, [[x - 15, y - 22], [x + 15, y - 22]], '#5b3d29', 2);
    },
  };

  function bedding(ctx, x, y, cover, wood) {
    box(ctx, x - 15, y - 48, 30, 48, 4, wood, shade(wood, -0.3)); box(ctx, x - 12, y - 44, 24, 42, 4, '#f7f2e6');
    box(ctx, x - 9, y - 41, 18, 10, 4, '#ffffff', '#d8d2c4'); box(ctx, x - 12, y - 28, 24, 26, 3, cover);
    line(ctx, [[x - 12, y - 22], [x + 12, y - 22]], shade(cover, 0.3), 3);
  }

  /** The floor plan under the roof: walls cut low at the front, furniture where the server says. */
  function interior(s) {
    const { w, h } = size(s.kind);
    const c = canvas(w, h), ctx = c.getContext('2d');
    const top = h - 128, random = rng('floor' + s.structure_id);
    const tiled = ['clinic', 'grocery'].includes(s.kind);
    const wall = (STYLE[s.kind] || STYLE.house).wall;
    box(ctx, 2, top - 40, w - 4, h - top + 38, 6, '#5b4636');
    // back wall, with two windows
    box(ctx, 8, top - 34, w - 16, 40, 2, shade(wall, -0.08));
    for (const x of [w * 0.2, w * 0.72]) { box(ctx, x, top - 27, 28, 20, 2, '#f4ead4'); box(ctx, x + 3, top - 24, 22, 14, 1, '#a9d4e6'); }
    // floor
    ctx.fillStyle = tiled ? '#dfe4e2' : '#c99b6a'; ctx.fillRect(8, top + 4, w - 16, h - top - 8);
    if (tiled) {
      for (let y = top + 4; y < h - 4; y += 20) for (let x = 8; x < w - 8; x += 20) if ((((x - 8) / 20) + ((y - top - 4) / 20)) % 2) { ctx.fillStyle = '#c3cfce'; ctx.fillRect(x, y, Math.min(20, w - 8 - x), Math.min(20, h - 4 - y)); }
    } else {
      for (let y = top + 4; y < h - 4; y += 12) {
        line(ctx, [[8, y], [w - 8, y]], 'rgba(90,55,30,0.35)', 1);
        for (let x = 8 + random() * 40; x < w - 8; x += 48) line(ctx, [[x, y], [x, y + 12]], 'rgba(90,55,30,0.3)', 1);
      }
    }
    ctx.fillStyle = 'rgba(30,18,10,0.18)'; ctx.fillRect(8, top + 4, w - 16, 8);
    if (['house', 'library', 'shop'].includes(s.kind)) box(ctx, w / 2 - 44, h - 62, 88, 40, 18, s.kind === 'shop' ? 'rgba(63,127,138,0.45)' : 'rgba(150,70,70,0.4)');
    // far things first, so nearer ones stand in front
    for (const f of [...(s.interior || [])].sort((a, b) => a.dy - b.dy)) {
      const draw = FURNITURE[f.item];
      if (draw) draw(ctx, w / 2 + f.dx * TILE + TILE / 2, Math.min(h - 6, h + f.dy * TILE + TILE - 2));
    }
    // front wall, cut low, with the doorway open
    const door = w / 2;
    for (const [a, b] of [[2, door - 22], [door + 22, w - 2]]) box(ctx, a, h - 9, b - a, 9, 2, '#8a6a4f', '#4a3524');
    return c;
  }

  /** Someone from outside, hooded, seen about the town. */
  function rogue() {
    const c = canvas(44, 66), ctx = c.getContext('2d');
    blob(ctx, 22, 62, 16, 4, 'rgba(20,20,20,0.3)');
    poly(ctx, [[8, 62], [14, 26], [30, 26], [36, 62]], '#3a3640');
    blob(ctx, 22, 20, 13, 14, '#2c2933'); blob(ctx, 22, 23, 7, 8, '#1b191f');
    blob(ctx, 19, 22, 1.6, 1.6, '#ffd35c'); blob(ctx, 25, 22, 1.6, 1.6, '#ffd35c');
    box(ctx, 4, 36, 12, 14, 5, '#8a6a47', '#4a3524');
    return c;
  }

  // ---------- people and pets ----------
  const SKIN = ['#f3cfae', '#e5b48c', '#c98f62', '#a86f45', '#7a4a2b'];
  const HAIR = ['#2b2422', '#6b4128', '#8c3b2a', '#e3c172', '#a8a5a0'];
  const CLOTH = ['#c65f54', '#4f7cac', '#5b8a5a', '#7b5ea7', '#d9a93a', '#3e8f8a', '#b06a8c', '#8a6a47'];
  const pick = (list, r) => list[Math.floor(r() * list.length)];

  /** A stable look for anyone who has not chosen one (the built-in residents). */
  function derivedLook(name) {
    const r = rng(name);
    return {
      hair_style: pick(['short', 'long', 'bun', 'curly', 'braids', 'ponytail'], r), hair_color: pick(HAIR, r),
      skin_tone: pick(SKIN, r), eye_color: 'brown', outfit_style: pick(['shirt', 'dress', 'coat', 'overalls'], r),
      outfit_color: pick(CLOTH, r), build: pick(['slim', 'average', 'sturdy'], r),
      accessories: r() < 0.45 ? [pick(['glasses', 'hat', 'scarf', 'flower', 'apron', 'satchel'], r)] : [],
    };
  }

  // Person and pet canvases are painted at RES times their 96x124 layout for crisp zooming.
  const RES = 2;
  const has = (value, pattern) => pattern.test(String(value || '').toLowerCase());
  const words = value => (Array.isArray(value) ? value.join(' ') : String(value || '')).toLowerCase();
  // Walk cycle: frame 0 stands; 1-4 are passing and stride poses.
  const GAIT = [[0, 0, 0], [6, 0, 4], [0, 6, -4], [3, 0, 2], [0, 3, -2]];
  // Frames past the walk cycle. turn looks toward a partner (mirrored by flipping the sprite).
  const POSES = {
    5: { sit: true }, 6: { turn: true, gesture: 'up' }, 7: { turn: true, nod: true }, 8: { sit: true, turn: true, gesture: 'out' },
    9: { sit: true, turn: true, nod: true }, 10: { turn: true, gesture: 'out' }, 11: { turn: true }, 12: { sit: true, turn: true },
  };

  function line(ctx, pts, stroke, width) {
    ctx.strokeStyle = stroke; ctx.lineWidth = width; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    ctx.beginPath();
    pts.forEach((p, i) => i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]));
    ctx.stroke();
  }

  /** face: { mood: 'neutral'|'frown'|'smile'|'tired', talk, blink, gaze: -1|0|1 } */
  function person(look, frame, face = {}) {
    const c = canvas(96 * RES, 140 * RES), ctx = c.getContext('2d');
    ctx.scale(RES, RES);
    ctx.translate(0, 16); // headroom for hats over the taller figure
    const minor = !!look.minor;
    const skin = color(look.skin_tone, '#d9a06f'), hair = color(look.hair_color, '#5a3a28');
    const eyes = color(look.eye_color, '#4a3426');
    const outfit = String(look.outfit_style || '').toLowerCase();
    const goth = has(outfit, /goth/), punk = has(outfit, /punk/), grunge = has(outfit, /grunge/), emo = has(outfit, /emo\b/),
      vintage = has(outfit, /vintage|retro/), street = has(outfit, /street|hoodie|sweatshirt/);
    const bold = !minor && has(outfit, /bold|revealing|crop|corset|sheer|mini|backless|low[- ]cut|plunging|sleeveless|tank/);
    const cloth = color(look.outfit_color, goth ? '#2b2422' : '#8a8f99');
    const dress = has(outfit, /dress|gown|robe/), robe = has(outfit, /robe/), overalls = has(outfit, /overall|dungaree/);
    const coat = !dress && has(outfit, /coat|jacket|blazer|trench|cardigan/);
    const sleeveless = bold || has(outfit, /sleeveless|tank|vest/);
    const build = words(look.build) || 'average';
    let half = has(build, /slim|lean|slight|petite/) ? 17 : has(build, /athletic|fit/) ? 23
      : has(build, /sturdy|stocky|broad|muscular/) ? 26 : has(build, /heavy|plus|large|soft|curvy/) ? 27 : 21;
    let shoulder = half, waist = half, hip = half;
    if (!minor) {
      const part = (value, small, big) => has(value, /narrow|slim|small|cinched|slight/) ? small : has(value, /broad|wide|full|curvy|round|big/) ? big : 0;
      shoulder += part(look.shoulders, -3, 4);
      waist += part(look.waist, -5, 3);
      hip += part(look.hips, -3, 5);
    }
    const style = String(look.hair_style || 'short').toLowerCase();
    const acc = (look.accessories || []).map(a => String(a).toLowerCase());
    const jewelry = words(look.jewelry), tattoos = words(look.tattoos), piercings = words(look.piercings);
    const footwear = words(look.footwear), outerwear = words(look.outerwear), nails = words(look.nails);
    const slouch = has(look.posture, /slouch|hunch|stoop/), upright = has(look.posture, /upright|straight|tall|proud/);
    const cx = 48;
    const [liftL, liftR, swing] = GAIT[frame || 0] || GAIT[0];
    const pose = POSES[frame] || {};
    const drop = pose.sit ? 11 : 0; // a seated body rides lower, over folded legs

    // Height stretches the whole figure from the feet up.
    const tall = has(look.height, /tall/) ? 1 : has(look.height, /short|small|petite/) ? 0.9 : 0.95;
    ctx.translate(0, 120 * (1 - tall)); ctx.scale(1, tall);

    const headX = cx + (slouch ? 2 : 0) + (pose.turn ? 3 : 0), headDy = (slouch ? 2 : upright ? -0.5 : 0) + (pose.nod ? 2 : 0);
    const gaze = pose.turn ? 1.6 : (face.gaze || 0) * 1.8;
    // Proportions: about 5.5 heads tall when grown, 4.2 while young.
    const longer = minor ? 18 : 30, stretch = minor ? 1.1 : 1.2, headScale = minor ? 0.56 : 0.48;
    const hipY = 92 - longer;
    const chin = 92 - 37 * stretch - longer + drop + headDy;
    /** Draw in the head's own 48px coordinates (chin at y 63), shrunk onto the neck. */
    const onNeck = () => { ctx.translate(headX, chin); ctx.scale(headScale, headScale); ctx.translate(-cx, -63); };

    // hair behind the body
    ctx.save(); onNeck();
    if (has(style, /long|waves|loc/)) box(ctx, cx - 28, 24, 56, 58, 22, shade(hair, -0.15));
    if (has(style, /pony/)) blob(ctx, cx + 28, 50, 10, 24, shade(hair, -0.15), -0.35);
    if (has(style, /braid/)) for (const d of [-1, 1]) for (let i = 0; i < 5; i++) blob(ctx, cx + d * (25 + i), 44 + i * 9, 7, 6, shade(hair, i % 2 ? -0.2 : 0));
    ctx.restore();

    // legs
    const barelegs = dress || has(outfit, /shorts|skirt|mini|bikini/);
    const trousers = overalls ? shade(cloth, -0.15) : has(outfit, /jean|denim/) ? '#3f5f86' : goth || punk ? '#27232b' : '#4a4350';
    if (pose.sit) for (const d of [-1, 1]) {
      const x = cx + d * 11, lower = barelegs ? shade(skin, -0.06) : trousers;
      box(ctx, x - 8, 103, 16, 12, 6, shade(lower, 0.14));
      box(ctx, x - 5, 112, 10, 8, 3, shade(lower, -0.1));
      blob(ctx, x + d, 119, 8.5, 4.5, color(footwear, '#35291f'));
    }
    if (!pose.sit) [-1, 1].forEach((d, i) => {
      const lift = i ? liftR : liftL, x = cx + d * 9;
      box(ctx, x - 6, hipY, 12, 114 - hipY - lift, 5, barelegs ? shade(skin, -0.06) : trousers);
      if (!barelegs) line(ctx, [[x - 2, hipY + 4], [x - 2, 110 - lift]], shade(trousers, 0.18), 1.5);
      else blob(ctx, x, (hipY + 114 - lift) / 2, 4, 2.5, shade(skin, -0.14)); // knee
      if (!minor && has(outfit, /fishnet|stocking/)) {
        for (let y = hipY + 4; y < 112 - lift; y += 4) line(ctx, [[x - 5, y], [x + 5, y + 4]], '#1f1a17aa', 0.8);
        for (let y = hipY + 4; y < 112 - lift; y += 4) line(ctx, [[x + 5, y], [x - 5, y + 4]], '#1f1a17aa', 0.8);
      }
      if (punk && !barelegs) line(ctx, [[x - 4, 104 - lift], [x + 3, 102 - lift]], '#d9d4cc', 1.5);

      // footwear
      const shoe = color(footwear, has(footwear, /boot/) ? '#4a3020' : '#35291f');
      if (has(footwear, /barefoot/)) blob(ctx, x + d, 115 - lift, 8, 4, skin);
      else if (has(footwear, /sandal|flip/)) { blob(ctx, x + d, 115 - lift, 8, 4, skin); line(ctx, [[x - 6, 115 - lift], [x + 7, 115 - lift]], shoe, 2.5); }
      else if (has(footwear, /boot|doc|wellie|platform/) || (goth || punk || grunge) && !footwear) {
        box(ctx, x - 7, 101 - lift, 14, 17, 4, shoe);
        box(ctx, x - 8, 114 - lift, 17 + (d > 0 ? 1 : 0), 5, 2, shade(shoe, -0.35));
        for (let y = 104; y < 112; y += 3) line(ctx, [[x - 3, y - lift], [x + 3, y - lift]], '#c9c4bb', 1);
      } else {
        blob(ctx, x + d, 115 - lift, 9, 5, shoe);
        if (has(footwear, /sneaker|trainer|running/) || street) line(ctx, [[x - 7, 118 - lift], [x + 9, 118 - lift]], '#f1eee8', 2.5);
        if (has(footwear, /heel|pump/)) box(ctx, x - 6, 115 - lift, 3, 7, 1, shoe);
        blob(ctx, x + 3 * d, 113 - lift, 3, 1.3, '#ffffff33');
      }
    });
    if (look.garden_dirt) for (const d of [-1, 1]) { blob(ctx, cx + d * 9, 103, 5, 3.5, '#6b4a2acc'); blob(ctx, cx + d * 7, 108, 2, 2, '#6b4a2aaa'); }
    // Everything above the hips rides on the longer legs, the torso drawn a little longer too.
    ctx.save(); ctx.translate(0, drop - longer + 92); ctx.scale(1, stretch); ctx.translate(0, -92);

    // arms, swinging opposite to the legs
    const sleeve = shade(cloth, -0.12);
    const arms = [-1, 1].map(d => ({ d, sx: cx + d * (shoulder - 2), hx: cx + d * (Math.max(shoulder, hip) + 2), hy: 92 - d * swing }));
    if (pose.sit) for (const a of arms) { a.hx = cx + a.d * 9; a.hy = 92; }
    if (pose.gesture) Object.assign(arms[1], pose.gesture === 'up' ? { hx: cx + shoulder + 15, hy: 66 } : { hx: cx + shoulder + 17, hy: 80 });
    for (const a of arms) {
      line(ctx, [[a.sx, 68], [a.hx, a.hy - 4]], sleeveless ? skin : sleeve, 11);
      if (sleeveless) line(ctx, [[a.sx, 67], [a.sx + a.d, 70]], sleeve, 11);
      if (emo || has(outfit, /strip/)) for (const t of [0.45, 0.65, 0.85]) {
        const x = a.sx + (a.hx - a.sx) * t, y = 68 + (a.hy - 72) * t;
        line(ctx, [[x - 5, y], [x + 5, y]], '#c9c4bb', 2);
      }
      blob(ctx, a.hx, a.hy, 6, 6.5, skin);
      line(ctx, [[a.hx - a.d * 3, a.hy + 1], [a.hx - a.d * 1, a.hy + 5]], shade(skin, -0.25), 1);
    }

    // torso: shoulders, waist and hips drawn as one silhouette
    const grad = ctx.createLinearGradient(cx - half, 0, cx + half, 0);
    grad.addColorStop(0, shade(cloth, 0.18)); grad.addColorStop(1, shade(cloth, -0.2));
    const torso = (bottom, flare, fill) => {
      ctx.fillStyle = fill; ctx.beginPath();
      ctx.moveTo(cx - shoulder + 7, 60);
      ctx.lineTo(cx + shoulder - 7, 60);
      ctx.quadraticCurveTo(cx + shoulder + 1, 61, cx + shoulder, 68);
      ctx.quadraticCurveTo(cx + waist - 1, 78, cx + waist, 82);
      ctx.quadraticCurveTo(cx + hip + 1, 90, cx + hip + flare, bottom);
      ctx.lineTo(cx - hip - flare, bottom);
      ctx.quadraticCurveTo(cx - hip - 1, 90, cx - waist, 82);
      ctx.quadraticCurveTo(cx - waist + 1, 78, cx - shoulder, 68);
      ctx.quadraticCurveTo(cx - shoulder - 1, 61, cx - shoulder + 7, 60);
      ctx.fill();
    };
    if (dress) {
      torso(105, 9, grad);
      if (robe) box(ctx, cx - 4, 62, 8, 42, 3, shade(cloth, 0.35));
      for (const x of [-hip + 2, -4, hip - 6]) line(ctx, [[cx + x * 0.6, 84], [cx + x, 103]], shade(cloth, -0.25), 1.5);
    } else {
      torso(coat ? 104 : 98, coat ? 2 : 0, grad);
      if (coat) { box(ctx, cx - 2, 62, 4, 40, 2, shade(cloth, -0.35)); for (const y of [72, 84]) blob(ctx, cx + 6, y, 2.5, 2.5, '#e8d7a8'); }
      else line(ctx, [[cx - hip + 2, 92], [cx + hip - 2, 92]], shade(cloth, -0.35), 2);
      if (overalls) {
        box(ctx, cx - shoulder + 4, 62, shoulder * 2 - 8, 14, 3, '#efe3c6');
        box(ctx, cx - waist + 8, 74, waist * 2 - 16, 24, 5, cloth);
        for (const d of [-1, 1]) box(ctx, cx + d * 11 - 3, 62, 6, 16, 2, shade(cloth, -0.1));
      }
    }
    // neckline
    poly(ctx, [[cx - 8, 60], [cx + 8, 60], [cx, bold ? 73 : 66]], skin);
    if (bold && has(outfit, /crop|bikini|revealing/)) box(ctx, cx - waist + 1, 79, waist * 2 - 2, 10, 4, skin);
    if (bold && has(outfit, /corset/)) for (let y = 74; y < 92; y += 5) { line(ctx, [[cx - 4, y], [cx + 4, y + 4]], '#f1eee8', 1); line(ctx, [[cx + 4, y], [cx - 4, y + 4]], '#f1eee8', 1); }

    // style details
    if (goth) { line(ctx, [[cx - 9, 59], [cx + 9, 59]], '#141114', 4); blob(ctx, cx, 62, 2, 2.5, '#c9c9cf');
      for (let x = -hip - 4; x <= hip + 4; x += 7) blob(ctx, cx + x, dress ? 104 : 97, 3.5, 3, '#141114'); }
    if (punk) { for (let x = -waist + 4; x <= waist - 4; x += 6) blob(ctx, cx + x, 90, 1.8, 1.8, '#d9d4cc');
      line(ctx, [[cx - 13, 66], [cx - 5, 74]], '#d9d4cc', 1.5); line(ctx, [[cx - 6, 68], [cx - 11, 73]], '#d9d4cc', 1.5); }
    if (grunge || has(outfit, /flannel|plaid/)) { for (let x = -waist + 5; x < waist; x += 9) line(ctx, [[cx + x, 68], [cx + x, 96]], '#00000040', 2.5);
      for (let y = 72; y < 98; y += 9) line(ctx, [[cx - waist + 2, y], [cx + waist - 2, y]], '#ffffff30', 2.5); }
    if (vintage) { for (let i = 0; i < 16; i++) blob(ctx, cx - hip + 4 + (i * 13) % (hip * 2 - 8), 70 + (i * 7) % 28, 1.4, 1.4, '#f6ead2');
      for (const d of [-1, 1]) poly(ctx, [[cx + d * 2, 61], [cx + d * 13, 60], [cx + d * 9, 69]], '#f6ead2'); }
    if (street) { box(ctx, cx - 13, 82, 26, 11, 5, shade(cloth, -0.22));
      for (const d of [-1, 1]) line(ctx, [[cx + d * 4, 64], [cx + d * 5, 77]], '#f1eee8', 1.5); }

    // outerwear worn open over the outfit
    if (outerwear) {
      const over = color(outerwear, shade(cloth, -0.32));
      for (const d of [-1, 1]) {
        poly(ctx, [[cx + d * (shoulder + 1), 62], [cx + d * 7, 60], [cx + d * 10, 100], [cx + d * (hip + 3), has(outerwear, /long|coat|trench|cloak/) ? 108 : 94]], over);
        line(ctx, [[cx + d * 8, 61], [cx + d * 13, 72]], shade(over, 0.25), 2);
        const a = arms[d > 0 ? 1 : 0];
        if (!(pose.gesture && d > 0)) line(ctx, [[cx + d * (shoulder - 1), 67], [a.hx - d, a.hy - 6]], over, 11);
      }
    }
    if (acc.includes('apron')) box(ctx, cx - waist + 8, 74, waist * 2 - 16, 28, 6, '#f2e8d2', '#c9b896');
    if (acc.includes('satchel')) { line(ctx, [[cx - shoulder + 4, 62], [cx + hip - 2, 86]], '#6e4a2e', 4); box(ctx, cx + hip - 10, 82, 18, 17, 5, '#8a5a36'); }
    if (acc.includes('scarf')) { box(ctx, cx - 17, 58, 34, 11, 5, '#d5574a'); box(ctx, cx + 5, 64, 9, 20, 4, '#c24a40'); }

    // tattoos, nails, paint, dirt and jewelry
    if (tattoos) {
      for (const a of arms) if (sleeveless || has(tattoos, /hand|sleeve|knuckle/)) {
        const t = sleeveless ? 0.55 : 1, x = a.sx + (a.hx - a.sx) * t, y = 68 + (a.hy - 68) * t;
        line(ctx, [[x - 3, y - 3], [x, y], [x + 3, y - 3], [x, y + 4]], '#2c4a63', 1.4);
      }
      if (has(tattoos, /neck|throat/)) line(ctx, [[cx + 5, 59], [cx + 9, 62], [cx + 12, 58]], '#2c4a63', 1.6);
      if (has(tattoos, /chest|collar/)) line(ctx, [[cx - 11, 66], [cx - 7, 63], [cx - 4, 67]], '#2c4a63', 1.4);
      if (!sleeveless) blob(ctx, cx - 7, 62, 1.8, 1.8, '#2c4a63');
    }
    for (const a of arms) {
      if (nails) for (let i = -1; i <= 1; i++) blob(ctx, a.hx + i * 3, a.hy + 5.5, 1.3, 1.5, color(nails, '#a8324a'));
      if (look.paint_stained_hands) { blob(ctx, a.hx - 2, a.hy - 1, 3, 2.5, '#3f7fd0'); blob(ctx, a.hx + 3, a.hy + 2, 2.4, 2, '#e0523d'); blob(ctx, a.hx, a.hy + 4, 2, 1.6, '#e8c24a'); }
      if (look.garden_dirt) blob(ctx, a.hx, a.hy + 2, 4, 3, '#6b4a2abb');
      if (has(jewelry, /bracelet|bangle|watch/) && a.d < 0) line(ctx, [[a.hx - 5, a.hy - 6], [a.hx + 5, a.hy - 6]], '#e8c24a', 2);
      if (has(jewelry, /ring/) && a.d > 0) blob(ctx, a.hx + 1, a.hy + 3, 1.5, 1.5, '#f6d365');
    }
    if (has(jewelry, /necklace|pendant|chain|locket|choker/)) {
      ctx.strokeStyle = has(jewelry, /silver/) ? '#e4e4ea' : '#e8c24a'; ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.arc(cx, 59, 10, 0.15 * Math.PI, 0.85 * Math.PI); ctx.stroke();
      blob(ctx, cx, 70, 2.3, 2.8, ctx.strokeStyle);
    }

    if (pose.gesture) {
      const a = arms[1];
      line(ctx, [[a.sx, 68], [cx + shoulder + 4, 82], [a.hx, a.hy]], sleeveless ? skin : sleeve, 9);
      blob(ctx, a.hx, a.hy, 6, 6.5, skin);
      for (const dx of [-3, 0, 3]) line(ctx, [[a.hx + dx, a.hy - 3], [a.hx + dx * 1.5 + 2, a.hy - 9]], skin, 2.5);
    }

    ctx.restore();

    // neck, then head
    box(ctx, headX - 4.5, chin - 4, 9, 4 + 8 * stretch, 3, shade(skin, -0.1));
    ctx.save(); onNeck();
    blob(ctx, cx - 24, 42, 5, 7, shade(skin, -0.08)); blob(ctx, cx + 24, 42, 5, 7, shade(skin, -0.08));
    blob(ctx, cx, 39, 24, 24, shade(skin, -0.08));
    blob(ctx, cx - 1.5, 38, 22.5, 23, skin);
    const liner = words(look.eyeliner), makeup = minor ? '' : words(look.makeup);
    for (const d of [-1, 1]) {
      if (has(makeup, /shadow|smoky|goth|glitter/)) blob(ctx, cx + d * 9, 39, 7, 5, has(makeup, /smoky|goth|black/) ? '#2b242299' : '#8a5ea799');
      if (face.blink) line(ctx, [[cx + d * 5, 43], [cx + d * 9, 45], [cx + d * 13, 43]], '#2a1f19', 2.4);
      else {
        blob(ctx, cx + d * 9, 42, 4.4, 5, '#fff'); blob(ctx, cx + d * 9 + gaze, 43, 3.2, 3.8, eyes);
        blob(ctx, cx + d * 9 + gaze, 43.5, 1.6, 1.9, '#1f1a17');
        blob(ctx, cx + d * 9 + 1 + gaze, 41, 1.1, 1.1, '#fff');
        if (face.mood === 'tired') { box(ctx, cx + d * 9 - 5, 36, 10, 6.5, 2, skin); line(ctx, [[cx + d * 4.5, 42.5], [cx + d * 13.5, 42.5]], shade(skin, -0.35), 1.6); }
      }
      blob(ctx, cx + d * 15, 50, 4.5, 2.8, 'rgba(222,104,92,0.28)');
      // brows: level at rest, drawn down in the middle when troubled, lifted when warm
      const [inner, outer] = face.mood === 'frown' ? [37, 32] : face.mood === 'smile' ? [33, 33] : face.mood === 'tired' ? [34, 35.5] : [34, 34];
      line(ctx, [[cx + d * 4.5, inner], [cx + d * 13.5, outer]], shade(hair, -0.3), face.mood === 'frown' ? 3 : 2.2);
      if (!minor && (liner || has(makeup, /liner|goth/))) {
        line(ctx, [[cx + d * 5, 39], [cx + d * 9, 36.8], [cx + d * 13.5, 39], [cx + d * (has(liner, /wing|cat|heavy|bold/) ? 18 : 15), 37]],
          color(liner, '#141114'), has(liner, /heavy|thick|bold/) ? 2.6 : 1.7);
      }
    }
    line(ctx, [[cx - 0.5, 46], [cx - 1.5, 49], [cx + 0.5, 49.5]], shade(skin, -0.25), 1);
    const lips = has(makeup, /lip|goth/) ? color(makeup.replace(/eye\w*/g, ''), goth || has(makeup, /goth/) ? '#2b2422' : '#a8324a') : shade(skin, -0.5);
    if (face.talk) { blob(ctx, cx, 55, 5, 4.6, lips); blob(ctx, cx, 55.5, 3.4, 3, '#4a1f1c'); }
    else if (face.mood === 'smile') { ctx.strokeStyle = lips; ctx.lineWidth = 2.6; ctx.beginPath(); ctx.arc(cx, 49, 7, 0.2 * Math.PI, 0.8 * Math.PI); ctx.stroke(); }
    else if (face.mood === 'frown') { ctx.strokeStyle = lips; ctx.lineWidth = 2.6; ctx.beginPath(); ctx.arc(cx, 60, 6.5, 1.22 * Math.PI, 1.78 * Math.PI); ctx.stroke(); }
    else line(ctx, [[cx - 5, 55], [cx + 5, 55]], lips, 2.4);
    if (look.freckles && !has(look.freckles, /^(none|no)$/)) for (const d of [-1, 1]) for (const [x, y] of [[11, 49], [15, 48], [13, 52], [18, 51], [8, 50]]) blob(ctx, cx + d * x, y, 1.1, 1.1, shade(skin, -0.38));
    const scars = words(look.scars);
    if (scars) {
      const at = has(scars, /brow|eye|forehead/) ? [[cx + 12, 30], [cx + 7, 39]] : has(scars, /chin|lip|jaw/) ? [[cx - 9, 56], [cx - 3, 60]] : [[cx + 12, 48], [cx + 20, 55]];
      line(ctx, at, shade(skin, -0.3), 1.8); line(ctx, at, shade(skin, 0.35), 0.8);
    }
    if (look.garden_dirt) blob(ctx, cx - 15, 52, 4, 2.5, '#6b4a2a99');
    if (piercings) {
      const stud = (x, y) => { blob(ctx, x, y, 1.9, 1.9, '#d9dbe3'); blob(ctx, x - 0.5, y - 0.5, 0.6, 0.6, '#fff'); };
      if (has(piercings, /ear|lobe|helix|stud|hoop/) || !has(piercings, /nose|lip|brow|septum/)) for (const d of [-1, 1]) { stud(cx + d * 25, 47); if (has(piercings, /helix|multi|row/)) stud(cx + d * 26, 39); }
      if (has(piercings, /nose|nostril/)) stud(cx + 3, 49);
      if (has(piercings, /septum/)) line(ctx, [[cx - 2.5, 50], [cx, 52.5], [cx + 2.5, 50]], '#d9dbe3', 1.3);
      if (has(piercings, /lip|labret/)) stud(cx + 4, 58);
      if (has(piercings, /brow/)) { stud(cx + 14, 32); stud(cx + 15, 36); }
    }
    if (has(jewelry, /earring/)) for (const d of [-1, 1]) { line(ctx, [[cx + d * 25, 47], [cx + d * 25, 52]], '#e8c24a', 1); blob(ctx, cx + d * 25, 54, 2.5, 2.5, '#e8c24a'); }

    // hair on top
    if (!has(style, /bald|shaved head/)) {
      if (has(style, /mohawk/)) {
        for (let i = 0; i < 6; i++) poly(ctx, [[cx - 12 + i * 4, 25], [cx - 9 + i * 4.2, 3 + Math.abs(i - 2.5) * 2], [cx - 5 + i * 4, 25]], hair);
        blob(ctx, cx, 22, 14, 7, hair);
      } else {
        ctx.fillStyle = hair; ctx.beginPath();
        ctx.moveTo(cx - 25, 42);
        ctx.bezierCurveTo(cx - 32, 4, cx + 32, 4, cx + 25, 42);
        ctx.quadraticCurveTo(cx + 22, 24, cx + 8, 28);
        if (emo || has(style, /fringe|bang|emo|sweep/)) { ctx.quadraticCurveTo(cx + 2, 46, cx - 19, 44); }
        else ctx.quadraticCurveTo(cx - 6, 33, cx - 19, 27);
        ctx.quadraticCurveTo(cx - 23, 31, cx - 25, 42);
        ctx.fill();
        for (const [x0, y0, x1, y1] of [[-18, 24, -4, 13], [-2, 25, 12, 14], [12, 27, 21, 22]]) line(ctx, [[cx + x0, y0], [(2 * cx + x0 + x1) / 2 - 3, (y0 + y1) / 2 - 2], [cx + x1, y1]], shade(hair, 0.24), 1.6);
        if (has(style, /bun/)) { blob(ctx, cx, 10, 12, 10, hair); line(ctx, [[cx - 7, 9], [cx + 6, 7]], shade(hair, 0.24), 1.5); }
        if (has(style, /curl|afro|coil/)) for (let a = 0; a <= 10; a++) {
          const t = Math.PI * (1 + a / 10);
          blob(ctx, cx + Math.cos(t) * 23, 34 + Math.sin(t) * 21, 8, 8, a % 2 ? hair : shade(hair, 0.12));
        }
        if (has(style, /bob/)) for (const d of [-1, 1]) box(ctx, cx + d * 22 - 6, 32, 12, 26, 6, hair);
      }
    }

    if (acc.includes('glasses')) {
      ctx.strokeStyle = '#2f2f38'; ctx.lineWidth = 2;
      for (const d of [-1, 1]) { ctx.beginPath(); ctx.arc(cx + d * 9, 42.5, 7, 0, Math.PI * 2); ctx.stroke(); }
      line(ctx, [[cx - 2, 42], [cx + 2, 42]], '#2f2f38', 2);
    }
    if (acc.includes('hat')) { blob(ctx, cx, 21, 33, 7, '#c99a55'); box(ctx, cx - 18, 3, 36, 19, 10, '#d9ad68'); box(ctx, cx - 18, 15, 36, 5, 2, '#8d3f35'); }
    if (acc.includes('flower')) {
      for (let a = 0; a < 5; a++) blob(ctx, cx + 19 + Math.cos(a * 1.26) * 5, 24 + Math.sin(a * 1.26) * 5, 4.5, 4.5, '#f59bb8');
      blob(ctx, cx + 19, 24, 3.5, 3.5, '#ffe27a');
    }
    ctx.restore();
    return c;
  }

  function pet(name, frame, look) {
    const c = canvas(96 * RES, 124 * RES), ctx = c.getContext('2d');
    ctx.scale(RES, RES);
    const r = rng(name), derived = r() < 0.6, cat = look && look.species ? /cat/i.test(look.species) : derived;
    const coat = pick(['#d98f45', '#8d8a86', '#3c3532', '#eee3d0', '#b0764a'], r);
    const fur = color(look && look.coat_color, coat);
    const [liftL, liftR, swing] = GAIT[frame || 0] || GAIT[0];
    ctx.strokeStyle = fur; ctx.lineWidth = 9; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(70, 96); ctx.quadraticCurveTo(92, 88 + swing, cat ? 80 : 90, (cat ? 62 : 76) + swing); ctx.stroke();
    const paws = /white/i.test(look && look.markings || '') ? '#f4efe4' : shade(fur, -0.18);
    [34, 62].forEach((x, i) => { box(ctx, x - 6, 100, 12, 17 - (i ? liftR : liftL), 5, shade(fur, -0.18)); blob(ctx, x, 115 - (i ? liftR : liftL), 7, 4, paws); });
    blob(ctx, 50, 96, 28, 18, fur);
    blob(ctx, 56, 90, 16, 8, shade(fur, 0.14));
    if (cat) for (const x of [50, 58, 66]) line(ctx, [[x, 81], [x + 3, 90]], shade(fur, -0.25), 2.5);
    blob(ctx, 40, 72, 23, 21, fur);
    const eye = color(look && look.eye_color, '#1f1a17');
    for (const d of [-1, 1]) {
      if (cat) { poly(ctx, [[40 + d * 8, 55], [40 + d * 23, 44], [40 + d * 21, 68]], fur); poly(ctx, [[40 + d * 13, 56], [40 + d * 20, 49], [40 + d * 19, 62]], '#e8a0a0'); }
      else blob(ctx, 40 + d * 22, 72, 8, 17, shade(fur, -0.3), d * -0.3);
      blob(ctx, 40 + d * 8, 70, 3.6, 4.4, eye); blob(ctx, 40 + d * 8, 70, 1.4, 3.4, '#1f1a17'); blob(ctx, 40 + d * 8 + 1, 68.5, 1, 1, '#fff');
    }
    blob(ctx, 40, 81, 10, 7, shade(fur, 0.4)); blob(ctx, 40, 78, 3.5, 2.8, '#4a2f2a');
    for (const d of [-1, 1]) for (const y of [80, 84]) line(ctx, [[40 + d * 6, y], [40 + d * 22, y - 1 + (y - 80) / 2]], '#ffffff99', 0.8);
    box(ctx, 24, 89, 32, 6, 3, color(look && look.collar, '#c8453c'));
    blob(ctx, 40, 96, 3, 3.5, '#e8c24a');
    return c;
  }

  // ---------- wildlife (64x64, facing right) ----------
  function animal(species) {
    const c = canvas(64, 64), ctx = c.getContext('2d');
    const eye = (x, y) => blob(ctx, x, y, 2.2, 2.2, '#1f1a17');
    if (species === 'duck') {
      blob(ctx, 28, 42, 20, 13, '#f3efe4'); blob(ctx, 24, 40, 12, 8, '#d9d2c2', -0.3);
      blob(ctx, 45, 26, 10, 10, '#4c8a62'); poly(ctx, [[52, 24], [63, 29], [52, 32]], '#e8a32f'); eye(47, 23);
    } else if (species === 'rabbit') {
      blob(ctx, 34, 16, 4, 14, '#c9b39a', -0.25); blob(ctx, 45, 17, 4, 13, '#c9b39a', 0.15);
      blob(ctx, 28, 44, 17, 14, '#c9b39a'); blob(ctx, 41, 33, 12, 11, '#d6c2aa'); blob(ctx, 11, 42, 7, 7, '#fff'); eye(45, 30);
    } else if (species === 'deer') {
      for (const x of [16, 24, 38, 45]) box(ctx, x, 40, 4, 22, 2, '#8a5a36');
      blob(ctx, 30, 36, 20, 12, '#b57f4d'); box(ctx, 42, 16, 9, 24, 4, '#b57f4d'); blob(ctx, 50, 17, 11, 7, '#c08c59');
      ctx.strokeStyle = '#6e4a2e'; ctx.lineWidth = 3;
      for (const d of [-7, 5]) { ctx.beginPath(); ctx.moveTo(47, 12); ctx.lineTo(47 + d, 1); ctx.stroke(); }
      for (const [x, y] of [[22, 32], [30, 30], [27, 39]]) blob(ctx, x, y, 2, 2, '#f3e2c4');
      eye(53, 15);
    } else if (species === 'fox') {
      blob(ctx, 13, 36, 15, 8, '#d9692f', 0.45); blob(ctx, 5, 30, 5, 4, '#fff');
      for (const x of [22, 30, 40]) box(ctx, x, 44, 5, 15, 2, '#5a3424');
      blob(ctx, 32, 40, 18, 11, '#d9692f'); poly(ctx, [[36, 28], [40, 12], [47, 24]], '#d9692f'); poly(ctx, [[47, 24], [54, 12], [56, 28]], '#d9692f');
      poly(ctx, [[36, 24], [56, 22], [63, 36], [46, 40]], '#e07a3a'); blob(ctx, 52, 36, 9, 4, '#fff'); eye(52, 28); blob(ctx, 62, 35, 2.5, 2.5, '#1f1a17');
    } else if (species === 'bee') {
      blob(ctx, 28, 22, 8, 12, 'rgba(255,255,255,0.8)', -0.4); blob(ctx, 40, 22, 8, 12, 'rgba(255,255,255,0.8)', 0.4);
      blob(ctx, 33, 36, 15, 11, '#f2bd2f'); box(ctx, 27, 26, 5, 20, 2, '#2f2620'); box(ctx, 38, 27, 5, 18, 2, '#2f2620'); eye(45, 33);
    } else {
      blob(ctx, 30, 40, 15, 12, '#8a6a4c'); blob(ctx, 33, 44, 10, 7, '#e7d8bd'); blob(ctx, 42, 30, 9, 9, '#7a5236');
      poly(ctx, [[49, 28], [58, 31], [49, 34]], '#4a3b2a'); poly(ctx, [[18, 38], [4, 30], [8, 42]], '#6e4a2e');
      blob(ctx, 27, 38, 9, 6, '#6e4a2e', 0.4); eye(45, 28);
    }
    return c;
  }

  /** A rounded nameplate with an optional status pill under the name (2x size). */
  const PILLS = { YES: '#3f9b62', NO: '#c65348', ABSTAIN: '#8b8680', PET: '#c98a35', MINOR: '#4c7fb8', FEVER: '#c8403a', HURT: '#8d5a9e' };
  function nameplate(name, pill) {
    const probe = canvas(1, 1).getContext('2d');
    probe.font = 'bold 21px -apple-system, Segoe UI, sans-serif';
    const nw = Math.ceil(probe.measureText(name).width) + 20;
    const w = Math.max(nw, pill ? 96 : 0), c = canvas(w, pill ? 58 : 30), ctx = c.getContext('2d');
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    box(ctx, (w - nw) / 2, 0, nw, 29, 14, 'rgba(35,28,22,0.82)');
    ctx.font = probe.font; ctx.fillStyle = '#fff8ea'; ctx.fillText(name, w / 2, 16);
    if (pill) {
      ctx.font = 'bold 17px -apple-system, Segoe UI, sans-serif';
      const pw = ctx.measureText(pill).width + 20;
      box(ctx, (w - pw) / 2, 33, pw, 24, 12, PILLS[pill]);
      ctx.fillStyle = '#fff'; ctx.fillText(pill, w / 2, 46);
    }
    return c;
  }

  return { TILE, WORLD_W, WORLD_H, POND, STREAM, PATHS, rng, canvas, color, box, blob, poly, terrain, tree, size, building, lit, glow, chimney, doorOffset, porchFront, prop, dapple, fleck, site, interior, rogue, derivedLook, person, pet, animal, nameplate, softShadow, amenity, sunbeam, RES };
})();
