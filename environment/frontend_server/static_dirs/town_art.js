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

  /** Paint the whole ground for a season at half resolution. */
  function terrain(target, season) {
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
  };
  const LABEL = { house: '', grocery: 'GROCERY', shop: 'SHOP', school: 'SCHOOL', library: 'LIBRARY', clinic: 'CLINIC', workshop: 'WORKSHOP', hall_extension: 'HALL' };
  const HOUSE_ROOFS = ['#b4553d', '#8c6a9a', '#4f7896', '#a8743c', '#5e8a63', '#a14b5c'];

  function size(kind) { const s = STYLE[kind] || STYLE.house; return { w: s.w, h: s.h }; }

  /** Window rectangles, shared by the building and its night glow. */
  function windows(kind) {
    const { w, h } = size(kind);
    if (kind === 'watchtower') return [[w / 2 - 14, 72, 28, 30], [w / 2 - 9, 156, 18, 26]];
    if (['bridge', 'garden', 'monument', 'market_stall'].includes(kind)) return [];
    const y = h - 66, out = [[26, y, 34, 34], [w - 60, y, 34, 34]];
    if (w >= 250) out.push([70, y, 30, 34], [w - 100, y, 30, 34]);
    return out;
  }

  function building(s) {
    const st = STYLE[s.kind] || STYLE.house;
    const c = canvas(st.w, st.h), ctx = c.getContext('2d');
    const { w, h } = st;
    const roof = s.kind === 'house' ? HOUSE_ROOFS[s.structure_id % HOUSE_ROOFS.length] : st.roof;

    if (s.kind === 'bridge') {
      box(ctx, 4, 34, w - 8, 60, 14, st.wall);
      for (let x = 12; x < w - 16; x += 18) box(ctx, x, 38, 14, 52, 3, x % 36 < 18 ? '#b98758' : '#9c6f45');
      for (const y of [22, 90]) {
        for (let x = 12; x < w; x += 40) box(ctx, x, y - 8, 8, 26, 3, '#6e4a2e');
        box(ctx, 8, y - 4, w - 16, 7, 3, '#8a5f3b');
      }
    } else if (s.kind === 'garden') {
      box(ctx, 6, 26, w - 12, h - 34, 22, '#6f9c52');
      const random = rng(s.name);
      for (let row = 0; row < 4; row++) {
        box(ctx, 22, 40 + row * 26, w - 44, 16, 8, st.wall);
        for (let x = 32; x < w - 30; x += 18) {
          blob(ctx, x, 46 + row * 26, 7, 6, '#4f8a45');
          blob(ctx, x + 2, 43 + row * 26, 3, 3, ['#f7b9cc', '#ffe27a', '#e9704f', '#ffffff'][Math.floor(random() * 4)]);
        }
      }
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
      poly(ctx, [[30, h - 6], [42, 112], [w - 42, 112], [w - 30, h - 6]], st.wall);
      ctx.strokeStyle = '#8f7b61'; ctx.lineWidth = 2;
      for (let y = 130; y < h - 10; y += 18) { ctx.beginPath(); ctx.moveTo(36, y); ctx.lineTo(w - 36, y); ctx.stroke(); }
      box(ctx, 16, 58, w - 32, 58, 6, shade(st.wall, 0.12));
      box(ctx, 10, 108, w - 20, 12, 4, '#7a5236');
      poly(ctx, [[w / 2, 6], [w - 6, 64], [6, 64]], roof);
      poly(ctx, [[w / 2, 6], [w - 6, 64], [w / 2, 64]], shade(roof, -0.18));
      box(ctx, w / 2 - 14, h - 46, 28, 42, 12, '#6e4a2e');
    } else {
      const wallTop = h * 0.46;
      box(ctx, 12, wallTop, w - 24, h - wallTop - 6, 8, st.wall);
      box(ctx, 12, h - 20, w - 24, 14, 6, shade(st.wall, -0.22));
      // pitched roof: two slopes meeting at a ridge, with tile courses
      const eave = wallTop + 14, ridge = 14;
      poly(ctx, [[2, eave], [w * 0.2, ridge], [w * 0.8, ridge], [w - 2, eave]], roof);
      poly(ctx, [[w * 0.2, ridge], [w * 0.8, ridge], [w * 0.77, ridge + 12], [w * 0.23, ridge + 12]], shade(roof, 0.22));
      shingles(ctx, [[2, eave], [w * 0.23, ridge + 12], [w * 0.77, ridge + 12], [w - 2, eave]], roof, ridge + 12, eave, w, rng('roof' + s.structure_id));
      for (let x = w * 0.2; x < w * 0.8; x += 11) blob(ctx, x + 5, ridge + 3, 6, 5, shade(roof, x % 22 < 11 ? 0.28 : 0.14));
      ctx.fillStyle = 'rgba(30,20,12,0.22)'; ctx.fillRect(14, eave + 4, w - 28, 9); // eave shadow
      for (let y = eave + 18; y < h - 22; y += 11) line(ctx, [[14, y], [w - 14, y]], 'rgba(90,60,30,0.13)', 1.5);
      box(ctx, 2, eave - 5, w - 4, 10, 5, shade(roof, -0.3));
      box(ctx, w * 0.68, ridge - 10, 18, 32, 3, '#8d6a55');
      // door
      box(ctx, w / 2 - 20, h - 58, 40, 52, 18, '#7a4b32');
      blob(ctx, w / 2 + 11, h - 30, 3, 3, '#e8c24a');
      if (st.awning) {
        for (let i = 0; i < 10; i++) {
          const x = 20 + i * (w - 40) / 10, sw = (w - 40) / 10;
          box(ctx, x, h - 80, sw, 12, 0, i % 2 ? '#f6ead2' : st.awning);
          blob(ctx, x + sw / 2, h - 68, sw / 2, 5, i % 2 ? '#f6ead2' : st.awning);
        }
      }
      if (s.kind === 'school') {
        box(ctx, w / 2 - 22, 0, 44, 40, 6, st.wall);
        poly(ctx, [[w / 2 - 28, 10], [w / 2, -14], [w / 2 + 28, 10]], roof);
        blob(ctx, w / 2, 24, 9, 10, '#d9a93a');
      }
      if (s.kind === 'library') {
        poly(ctx, [[w / 2 - 56, h - 74], [w / 2, h - 106], [w / 2 + 56, h - 74]], shade(st.wall, 0.3));
        for (const x of [w / 2 - 48, w / 2 - 32, w / 2 + 22, w / 2 + 38]) box(ctx, x, h - 74, 10, 66, 4, shade(st.wall, 0.45), '#b9ac93');
      }
      if (s.kind === 'clinic') {
        blob(ctx, w / 2, wallTop - 18, 24, 24, '#ffffff');
        box(ctx, w / 2 - 6, wallTop - 34, 12, 32, 3, '#d5483f');
        box(ctx, w / 2 - 16, wallTop - 24, 32, 12, 3, '#d5483f');
      }
      if (s.kind === 'workshop') { blob(ctx, 40, h - 8, 16, 8, '#7a5236'); box(ctx, w - 52, h - 22, 40, 16, 4, '#8a5f3b'); }
    }

    ctx.lineWidth = 3;
    for (const [x, y, ww, wh] of windows(s.kind)) {
      box(ctx, x, y, ww, wh, 7, '#8fc0d4', '#6e4a2e');
      ctx.strokeStyle = '#6e4a2e';
      ctx.beginPath(); ctx.moveTo(x + ww / 2, y); ctx.lineTo(x + ww / 2, y + wh);
      ctx.moveTo(x, y + wh / 2); ctx.lineTo(x + ww, y + wh / 2); ctx.stroke();
      box(ctx, x - 3, y + wh, ww + 6, 6, 3, '#6e4a2e');
    }
    const label = LABEL[s.kind];
    if (label) {
      ctx.font = 'bold 15px Georgia, serif';
      const tw = ctx.measureText(label).width + 18;
      const y = st.awning ? h - 104 : h - 82;
      if (s.kind !== 'library') {
        box(ctx, w / 2 - tw / 2, y, tw, 21, 8, '#5b3d29');
        ctx.fillStyle = '#ffe9b8'; ctx.textAlign = 'center'; ctx.fillText(label, w / 2, y + 16);
      }
    }
    if (!['bridge', 'garden'].includes(s.kind)) sunlight(ctx, w, h);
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
    porch_chairs: [150, 112], window_seat: [100, 100], coat_hook: [56, 100], garden_door: [104, 124], memorial_bench: [104, 80],
    hum_kitchen: [72, 72], hum_garden: [80, 72], hum_stairwell: [88, 80], sports_field: [288, 176], haley_chair: [64, 92],
    fast_lane_bench: [128, 72], miso_sunbeam: [128, 150],
  };

  function bench(ctx, x, y, w, wood) {
    for (const lx of [x + 6, x + w - 12]) box(ctx, lx, y + 10, 6, 18, 2, shade(wood, -0.4));
    for (const dy of [-20, -10]) box(ctx, x, y + dy, w, 7, 3, shade(wood, dy < -15 ? 0.12 : 0));
    box(ctx, x - 3, y + 4, w + 6, 10, 4, shade(wood, 0.2));
    for (const lx of [x + 4, x + w - 9]) box(ctx, lx, y - 24, 5, 30, 2, shade(wood, -0.3));
  }

  function chair(ctx, x, y, wood) {
    box(ctx, x - 14, y - 40, 28, 36, 6, shade(wood, -0.1));
    for (const dx of [-7, 0, 7]) line(ctx, [[x + dx, y - 36], [x + dx, y - 10]], shade(wood, 0.18), 3);
    for (const dx of [-12, 10]) box(ctx, x + dx, y - 2, 4, 18, 1, shade(wood, -0.35));
    box(ctx, x - 17, y - 8, 34, 9, 4, shade(wood, 0.2));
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
      box(ctx, 6, h - 34, w - 12, 30, 4, '#b98758');
      for (let x = 18; x < w - 10; x += 16) line(ctx, [[x, h - 32], [x, h - 6]], '#8f6236', 1.5);
      for (const x of [10, w - 18]) box(ctx, x, 22, 8, h - 30, 2, '#8a5f3b');
      poly(ctx, [[0, 30], [22, 6], [w - 22, 6], [w, 30]], '#8d4a39');
      shingles(ctx, [[0, 30], [22, 6], [w - 22, 6], [w, 30]], '#8d4a39', 6, 30, w, random);
      box(ctx, 0, 28, w, 6, 3, '#6e4a2e');
      chair(ctx, 48, h - 30, wood); chair(ctx, w - 48, h - 30, wood);
      box(ctx, w / 2 - 8, h - 32, 16, 12, 3, '#8a5f3b'); blob(ctx, w / 2, h - 34, 5, 4, '#f1eee8');
    } else if (key === 'window_seat') {
      box(ctx, 6, 8, w - 12, h - 16, 10, '#8a6a47');
      box(ctx, 14, 16, w - 28, h - 48, 16, '#34436b', '#5b3d29');
      blob(ctx, w - 30, 30, 8, 8, '#f6e7b0');
      line(ctx, [[w / 2, 18], [w / 2, h - 34]], '#8a6a47', 3); line(ctx, [[16, 42], [w - 16, 42]], '#8a6a47', 3);
      box(ctx, 8, h - 36, w - 16, 16, 7, '#b06a8c'); blob(ctx, 24, h - 38, 12, 9, '#e8c24a'); box(ctx, w - 42, h - 42, 22, 7, 2, '#4f7cac'); box(ctx, w - 40, h - 49, 20, 7, 2, '#c65f54');
      box(ctx, 8, h - 20, w - 16, 14, 4, '#6e4a2e');
    } else if (key === 'coat_hook') {
      box(ctx, w / 2 - 4, 12, 8, h - 18, 3, '#6e4a2e'); blob(ctx, w / 2, h - 6, 18, 5, '#5b3d29'); blob(ctx, w / 2, 12, 6, 6, '#8a5a36');
      for (const d of [-1, 1]) line(ctx, [[w / 2, 26], [w / 2 + d * 15, 20], [w / 2 + d * 17, 14]], '#5b3d29', 4);
      poly(ctx, [[w / 2 - 18, 22], [w / 2 - 6, 26], [w / 2 - 4, 66], [w / 2 - 26, 64]], '#4f7cac');
      box(ctx, w / 2 + 10, 16, 10, 34, 4, '#d5574a');
    } else if (key === 'garden_door') {
      for (const x of [14, w - 14]) for (let y = 40; y < h; y += 13) blob(ctx, x, y, 15, 11, pick(['#4f8a45', '#5f9e58', '#3f7f47'], random));
      box(ctx, 24, 22, w - 48, h - 26, 28, '#e8e0ce'); box(ctx, 30, 28, w - 60, h - 34, 22, '#4f8fa0');
      for (const dx of [-10, 0, 10]) line(ctx, [[w / 2 + dx, 50], [w / 2 + dx, h - 10]], '#3f7381', 2);
      blob(ctx, w / 2, 48, 11, 11, '#dff0f4'); box(ctx, w / 2 - 2, 40, 4, 16, 1, '#d5483f'); box(ctx, w / 2 - 8, 46, 16, 4, 1, '#d5483f');
      blob(ctx, w / 2 + 14, h - 44, 3.5, 3.5, '#e8c24a');
      for (let i = 0; i < 16; i++) blob(ctx, 20 + i * (w - 40) / 15, 26 - Math.sin(Math.PI * i / 15) * 16, 7, 6, i % 3 ? '#5f9e58' : '#f2b8cc');
    } else if (key === 'memorial_bench') {
      bench(ctx, 14, h - 28, w - 28, '#8a5a36');
      box(ctx, w / 2 - 15, h - 49, 30, 10, 3, '#d9a93a'); line(ctx, [[w / 2 - 9, h - 45], [w / 2 + 9, h - 45]], '#6e4a2e', 1.5);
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
      chair(ctx, w / 2, h - 20, wood);
      poly(ctx, [[w / 2 - 14, 30], [w / 2 - 25, 40], [w / 2 - 19, 48], [w / 2 - 14, 45], [w / 2 - 14, 68], [w / 2 + 14, 68], [w / 2 + 14, 45], [w / 2 + 19, 48], [w / 2 + 25, 40], [w / 2 + 14, 30]], '#f1eee8');
      for (const y of [36, 48, 60]) box(ctx, w / 2 - 14, y, 28, 6, 0, '#2f5fb0');
      ctx.fillStyle = '#c8453c'; ctx.font = 'bold 9px sans-serif'; ctx.textAlign = 'center'; ctx.fillText('ROVERS', w / 2, 57);
    } else if (key === 'fast_lane_bench') {
      box(ctx, 0, h - 16, w, 14, 3, '#6b6a70');
      for (let x = 8; x < w - 14; x += 26) box(ctx, x, h - 10, 14, 3, 1, '#f2d35c');
      bench(ctx, 30, h - 40, w - 60, wood);
    } else if (key === 'miso_sunbeam') {
      blob(ctx, w / 2, h - 22, 46, 18, '#b06a8c'); blob(ctx, w / 2, h - 22, 34, 12, '#e0a7bd');
      blob(ctx, w / 2 - 40, h - 14, 9, 5, '#8fc0d4'); blob(ctx, w / 2 - 40, h - 15, 6, 3, '#f1eee8');
    }
    if (!['sports_field', 'miso_sunbeam'].includes(key)) sunlight(ctx, w, h);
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


  /** Warm light in each window, drawn above the night shade. */
  function glow(kind) {
    const { w, h } = size(kind);
    const c = canvas(w, h), ctx = c.getContext('2d');
    for (const [x, y, ww, wh] of windows(kind)) {
      const g = ctx.createRadialGradient(x + ww / 2, y + wh / 2, 4, x + ww / 2, y + wh / 2, ww * 1.3);
      g.addColorStop(0, 'rgba(255,206,110,0.75)'); g.addColorStop(1, 'rgba(255,170,60,0)');
      ctx.fillStyle = g; ctx.fillRect(x - ww, y - wh, ww * 3, wh * 3);
      box(ctx, x + 3, y + 3, ww - 6, wh - 6, 4, 'rgba(255,222,140,0.9)');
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

  function line(ctx, pts, stroke, width) {
    ctx.strokeStyle = stroke; ctx.lineWidth = width; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    ctx.beginPath();
    pts.forEach((p, i) => i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]));
    ctx.stroke();
  }

  function person(look, frame) {
    const c = canvas(96 * RES, 124 * RES), ctx = c.getContext('2d');
    ctx.scale(RES, RES);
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
    const [liftL, liftR, swing] = GAIT[frame || 0];

    // Height stretches the whole figure from the feet up.
    const tall = has(look.height, /tall/) ? 1 : has(look.height, /short|small|petite/) ? 0.9 : 0.95;
    ctx.translate(0, 120 * (1 - tall)); ctx.scale(1, tall);

    const headX = cx + (slouch ? 2 : 0), headDy = slouch ? 3 : upright ? -1 : 0;

    // hair behind the body
    ctx.save(); ctx.translate(headX - cx, headDy);
    if (has(style, /long|waves|loc/)) box(ctx, cx - 28, 24, 56, 58, 22, shade(hair, -0.15));
    if (has(style, /pony/)) blob(ctx, cx + 28, 50, 10, 24, shade(hair, -0.15), -0.35);
    if (has(style, /braid/)) for (const d of [-1, 1]) for (let i = 0; i < 5; i++) blob(ctx, cx + d * (25 + i), 44 + i * 9, 7, 6, shade(hair, i % 2 ? -0.2 : 0));
    ctx.restore();

    // legs
    const barelegs = dress || has(outfit, /shorts|skirt|mini|bikini/);
    const trousers = overalls ? shade(cloth, -0.15) : has(outfit, /jean|denim/) ? '#3f5f86' : goth || punk ? '#27232b' : '#4a4350';
    [-1, 1].forEach((d, i) => {
      const lift = i ? liftR : liftL, x = cx + d * 9;
      box(ctx, x - 6, 92, 12, 22 - lift, 5, barelegs ? shade(skin, -0.06) : trousers);
      if (!barelegs) line(ctx, [[x - 2, 96], [x - 2, 110 - lift]], shade(trousers, 0.18), 1.5);
      if (!minor && has(outfit, /fishnet|stocking/)) {
        for (let y = 96; y < 112 - lift; y += 4) line(ctx, [[x - 5, y], [x + 5, y + 4]], '#1f1a17aa', 0.8);
        for (let y = 96; y < 112 - lift; y += 4) line(ctx, [[x + 5, y], [x - 5, y + 4]], '#1f1a17aa', 0.8);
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

    // arms, swinging opposite to the legs
    const sleeve = shade(cloth, -0.12);
    const arms = [-1, 1].map(d => ({ d, sx: cx + d * (shoulder - 2), hx: cx + d * (Math.max(shoulder, hip) + 2), hy: 92 - d * swing }));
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
        line(ctx, [[cx + d * (shoulder - 1), 67], [cx + d * (Math.max(shoulder, hip) + 1), 86 - d * swing]], over, 11);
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

    // head
    ctx.save(); ctx.translate(headX - cx, headDy);
    blob(ctx, cx - 24, 42, 5, 7, shade(skin, -0.08)); blob(ctx, cx + 24, 42, 5, 7, shade(skin, -0.08));
    blob(ctx, cx, 39, 24, 24, shade(skin, -0.08));
    blob(ctx, cx - 1.5, 38, 22.5, 23, skin);
    const liner = words(look.eyeliner), makeup = minor ? '' : words(look.makeup);
    for (const d of [-1, 1]) {
      if (has(makeup, /shadow|smoky|goth|glitter/)) blob(ctx, cx + d * 9, 39, 7, 5, has(makeup, /smoky|goth|black/) ? '#2b242299' : '#8a5ea799');
      blob(ctx, cx + d * 9, 42, 4.2, 5, '#fff'); blob(ctx, cx + d * 9, 43, 3, 3.8, eyes);
      blob(ctx, cx + d * 9, 43.5, 1.4, 1.8, '#1f1a17');
      blob(ctx, cx + d * 9 + 1, 41, 1.1, 1.1, '#fff'); blob(ctx, cx + d * 15, 50, 4.5, 2.8, 'rgba(222,104,92,0.32)');
      line(ctx, [[cx + d * 5, 34], [cx + d * 13, 33.5]], shade(hair, -0.2), 1.6);
      if (!minor && (liner || has(makeup, /liner|goth/))) {
        line(ctx, [[cx + d * 5, 39], [cx + d * 9, 36.8], [cx + d * 13.5, 39], [cx + d * (has(liner, /wing|cat|heavy|bold/) ? 18 : 15), 37]],
          color(liner, '#141114'), has(liner, /heavy|thick|bold/) ? 2.6 : 1.7);
      }
    }
    line(ctx, [[cx - 0.5, 46], [cx - 1.5, 49], [cx + 0.5, 49.5]], shade(skin, -0.25), 1);
    if (has(makeup, /lip|goth/)) blob(ctx, cx, 54, 5.5, 2.6, color(makeup.replace(/eye\w*/g, ''), goth || has(makeup, /goth/) ? '#2b2422' : '#a8324a'));
    else { ctx.strokeStyle = shade(skin, -0.5); ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(cx, 49, 6, 0.2 * Math.PI, 0.8 * Math.PI); ctx.stroke(); }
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
    const [liftL, liftR, swing] = GAIT[frame || 0];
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
  const PILLS = { YES: '#3f9b62', NO: '#c65348', ABSTAIN: '#8b8680', PET: '#c98a35', MINOR: '#4c7fb8' };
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

  return { TILE, WORLD_W, WORLD_H, POND, STREAM, PATHS, rng, canvas, color, box, blob, poly, terrain, tree, size, building, glow, site, derivedLook, person, pet, animal, nameplate, softShadow, amenity, sunbeam, RES };
})();
