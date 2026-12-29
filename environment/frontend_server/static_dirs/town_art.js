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

    // water with a sandy bank
    strokeStream(ctx, 96, season === 'winter' ? '#c2ccd2' : '#d9c68f');
    strokeStream(ctx, 70, season === 'winter' ? '#a9cbdd' : '#63aac4');
    strokeStream(ctx, 34, season === 'winter' ? '#bedae8' : '#4f97b8');
    blob(ctx, POND.x * TILE, POND.y * TILE, POND.rx * TILE + 14, POND.ry * TILE + 14, season === 'winter' ? '#c2ccd2' : '#d9c68f');
    const water = ctx.createRadialGradient(POND.x * TILE, POND.y * TILE, 10, POND.x * TILE, POND.y * TILE, POND.rx * TILE);
    water.addColorStop(0, season === 'winter' ? '#c9e2ee' : '#3f87ab'); water.addColorStop(1, season === 'winter' ? '#a9cbdd' : '#77bdd0');
    blob(ctx, POND.x * TILE, POND.y * TILE, POND.rx * TILE, POND.ry * TILE, water);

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
      ctx.strokeStyle = shade(roof, -0.2); ctx.lineWidth = 2;
      for (let y = ridge + 24; y < eave; y += 13) {
        const t = (eave - y) / (eave - ridge), x0 = 2 + t * (w * 0.2 - 2);
        ctx.beginPath();
        for (let x = x0; x < w - x0; x += 16) ctx.arc(x + 8, y - 4, 9, 0.2 * Math.PI, 0.8 * Math.PI);
        ctx.stroke();
      }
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

  /** A 96x124 portrait; frame 0 stands, 1 and 2 are mid-step. */
  function person(look, frame) {
    const c = canvas(96, 124), ctx = c.getContext('2d');
    const skin = color(look.skin_tone, '#d9a06f'), hair = color(look.hair_color, '#5a3a28');
    const cloth = color(look.outfit_color, '#8a8f99'), eyes = color(look.eye_color, '#4a3426');
    const build = String(look.build || 'average').toLowerCase();
    let half = { slim: 17, average: 21, athletic: 23, sturdy: 26, heavy: 30 }[build] || 21;
    if (look.weight > 0) half = Math.max(15, Math.min(34, half + (look.weight - 70) * 0.12 * (look.age >= 18 ? 1 : 0)));
    const style = String(look.hair_style || 'short').toLowerCase();
    const outfit = String(look.outfit_style || 'shirt').toLowerCase();
    const acc = (look.accessories || []).map(a => String(a).toLowerCase());
    const cx = 48;

    // hair behind the body
    if (style === 'long') box(ctx, cx - 28, 24, 56, 58, 22, shade(hair, -0.15));
    if (style === 'ponytail') blob(ctx, cx + 28, 50, 10, 24, shade(hair, -0.15), -0.35);
    if (style === 'braids') for (const d of [-1, 1]) for (let i = 0; i < 5; i++) blob(ctx, cx + d * (25 + i), 44 + i * 9, 7, 6, shade(hair, i % 2 ? -0.2 : 0));

    // legs and shoes
    const lift = [[0, 0], [5, 0], [0, 5]][frame || 0];
    [-1, 1].forEach((d, i) => {
      box(ctx, cx + d * 9 - 6, 92, 12, 22 - lift[i], 5, outfit === 'overalls' ? shade(cloth, -0.15) : '#4a4350');
      blob(ctx, cx + d * 10, 115 - lift[i], 9, 5, '#35291f');
    });

    // arms
    for (const d of [-1, 1]) {
      box(ctx, cx + d * half - 6, 64, 12, 28, 6, shade(cloth, -0.12));
      blob(ctx, cx + d * half, 92, 6, 6, skin);
    }
    // torso
    const grad = ctx.createLinearGradient(cx - half, 0, cx + half, 0);
    grad.addColorStop(0, shade(cloth, 0.14)); grad.addColorStop(1, shade(cloth, -0.16));
    if (outfit === 'dress' || outfit === 'robe') {
      poly(ctx, [[cx - half + 5, 62], [cx + half - 5, 62], [cx + half + 7, 104], [cx - half - 7, 104]], grad);
      box(ctx, cx - half, 60, half * 2, 24, 11, grad);
      if (outfit === 'robe') box(ctx, cx - 4, 62, 8, 42, 3, shade(cloth, 0.35));
    } else {
      box(ctx, cx - half, 60, half * 2, outfit === 'coat' ? 44 : 38, 13, grad);
      if (outfit === 'coat') {
        box(ctx, cx - 2, 62, 4, 40, 2, shade(cloth, -0.35));
        for (const y of [72, 84]) blob(ctx, cx + 6, y, 2.5, 2.5, '#e8d7a8');
      }
      if (outfit === 'overalls') {
        box(ctx, cx - half + 4, 62, half * 2 - 8, 14, 3, '#efe3c6');
        box(ctx, cx - half + 8, 74, half * 2 - 16, 24, 5, cloth);
        for (const d of [-1, 1]) box(ctx, cx + d * 11 - 3, 62, 6, 16, 2, shade(cloth, -0.1));
      }
    }
    if (acc.includes('apron')) box(ctx, cx - half + 8, 74, half * 2 - 16, 28, 6, '#f2e8d2', '#c9b896');
    if (acc.includes('satchel')) {
      ctx.strokeStyle = '#6e4a2e'; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(cx - half + 4, 62); ctx.lineTo(cx + half - 2, 86); ctx.stroke();
      box(ctx, cx + half - 10, 82, 18, 17, 5, '#8a5a36');
    }
    if (acc.includes('scarf')) { box(ctx, cx - 17, 58, 34, 11, 5, '#d5574a'); box(ctx, cx + 5, 64, 9, 20, 4, '#c24a40'); }

    // head
    blob(ctx, cx - 24, 42, 5, 7, shade(skin, -0.08)); blob(ctx, cx + 24, 42, 5, 7, shade(skin, -0.08));
    blob(ctx, cx, 39, 24, 24, skin);
    for (const d of [-1, 1]) {
      blob(ctx, cx + d * 9, 42, 4.2, 5, '#fff'); blob(ctx, cx + d * 9, 43, 3, 3.8, eyes);
      blob(ctx, cx + d * 9 + 1, 41, 1.1, 1.1, '#fff'); blob(ctx, cx + d * 15, 50, 4.5, 2.8, 'rgba(222,104,92,0.32)');
    }
    ctx.strokeStyle = shade(skin, -0.5); ctx.lineWidth = 2; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.arc(cx, 49, 6, 0.2 * Math.PI, 0.8 * Math.PI); ctx.stroke();

    // hair on top
    if (style !== 'bald') {
      ctx.fillStyle = hair;
      ctx.beginPath();
      ctx.moveTo(cx - 25, 42);
      ctx.bezierCurveTo(cx - 32, 4, cx + 32, 4, cx + 25, 42);
      ctx.quadraticCurveTo(cx + 22, 24, cx + 8, 28);
      ctx.quadraticCurveTo(cx - 6, 33, cx - 19, 27);
      ctx.quadraticCurveTo(cx - 23, 31, cx - 25, 42);
      ctx.fill();
      blob(ctx, cx - 8, 19, 9, 4, shade(hair, 0.22), -0.35);
      if (style === 'bun') blob(ctx, cx, 10, 12, 10, hair);
      if (style === 'curly') for (let a = 0; a <= 8; a++) {
        const t = Math.PI * (1 + a / 8);
        blob(ctx, cx + Math.cos(t) * 23, 34 + Math.sin(t) * 21, 8.5, 8.5, a % 2 ? hair : shade(hair, 0.1));
      }
    }

    if (acc.includes('glasses')) {
      ctx.strokeStyle = '#2f2f38'; ctx.lineWidth = 2;
      for (const d of [-1, 1]) { ctx.beginPath(); ctx.arc(cx + d * 9, 42.5, 7, 0, Math.PI * 2); ctx.stroke(); }
      ctx.beginPath(); ctx.moveTo(cx - 2, 42); ctx.lineTo(cx + 2, 42); ctx.stroke();
    }
    if (acc.includes('hat')) { blob(ctx, cx, 21, 33, 7, '#c99a55'); box(ctx, cx - 18, 3, 36, 19, 10, '#d9ad68'); box(ctx, cx - 18, 15, 36, 5, 2, '#8d3f35'); }
    if (acc.includes('flower')) {
      for (let a = 0; a < 5; a++) blob(ctx, cx + 19 + Math.cos(a * 1.26) * 5, 24 + Math.sin(a * 1.26) * 5, 4.5, 4.5, '#f59bb8');
      blob(ctx, cx + 19, 24, 3.5, 3.5, '#ffe27a');
    }
    return c;
  }

  function pet(name, frame) {
    const c = canvas(96, 124), ctx = c.getContext('2d');
    const r = rng(name), cat = r() < 0.6;
    const fur = pick(['#d98f45', '#8d8a86', '#3c3532', '#eee3d0', '#b0764a'], r);
    const lift = [[0, 0], [5, 0], [0, 5]][frame || 0];
    ctx.strokeStyle = fur; ctx.lineWidth = 9; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(70, 96); ctx.quadraticCurveTo(92, 88, cat ? 80 : 90, cat ? 62 : 76); ctx.stroke();
    [34, 62].forEach((x, i) => box(ctx, x - 6, 100, 12, 17 - lift[i], 5, shade(fur, -0.18)));
    blob(ctx, 50, 96, 28, 18, fur);
    blob(ctx, 40, 72, 23, 21, fur);
    for (const d of [-1, 1]) {
      if (cat) poly(ctx, [[40 + d * 8, 55], [40 + d * 23, 44], [40 + d * 21, 68]], fur);
      else blob(ctx, 40 + d * 22, 72, 8, 17, shade(fur, -0.3), d * -0.3);
      blob(ctx, 40 + d * 8, 70, 3.2, 4, '#1f1a17'); blob(ctx, 40 + d * 8 + 1, 68.5, 1, 1, '#fff');
    }
    blob(ctx, 40, 81, 10, 7, shade(fur, 0.4)); blob(ctx, 40, 78, 3.5, 2.8, '#4a2f2a');
    box(ctx, 24, 89, 32, 6, 3, '#c8453c');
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

  return { TILE, WORLD_W, WORLD_H, POND, STREAM, PATHS, rng, canvas, color, box, blob, poly, terrain, tree, size, building, glow, site, derivedLook, person, pet, animal, nameplate };
})();
