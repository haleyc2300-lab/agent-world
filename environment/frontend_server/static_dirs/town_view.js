// ============================================================
// Town viewer: Phaser scene, WebSocket feed, sidebar and inspect drawer.
// ============================================================
const { TILE, WORLD_W, WORLD_H } = TownArt;
const DEPTH = { ground: 0, water: 1, decor: 2, shadow: 3, world: 10, shade: 5000, glow: 5001, plate: 6000, bubble: 7000 };
const MIN_ZOOM = 0.3, MAX_ZOOM = 3.0;

let worldState = { clock: { day: 1, hour: 6, minute: 0 }, agents: [], all_agents: [], recent_events: [], town: null };
let gameScene = null;
let lastEvents = new Set();
let selectedAgent = null;
let detailAgent = null;
let currentZoom = 0.6;
const agentEventLogs = {};

const tilePx = (x, y) => ({ x: x * TILE + TILE / 2, y: y * TILE + TILE });
const town = () => worldState.town || { resources: {}, citizens: {}, structures: [], wildlife: [], events: [] };
const citizen = id => town().citizens[id];

/** Active residents, plus living society citizens who are away (drawn faded). */
function residents() {
  const active = worldState.agents || [];
  const seen = new Set(active.map(a => a.id));
  const away = (worldState.all_agents || []).filter(a => {
    const c = citizen(a.id);
    return !seen.has(a.id) && c && c.alive !== false;
  });
  return active.concat(away);
}

function lookOf(agent) {
  const c = citizen(agent.id);
  const chosen = c && c.appearance && Object.keys(c.appearance).length ? c.appearance : null;
  // A closet change before choosing looks only records the outfit, so fill in the rest.
  const minor = !!c && ['infant', 'child', 'teen'].includes(c.age_stage);
  return { ...TownArt.derivedLook(agent.name), ...chosen, minor };
}

function pillOf(c) {
  if (!c) return '';
  if (c.pet) return 'PET';
  if (c.vote_status === 'ineligible_minor') return 'MINOR';
  return c.vote ? c.vote.toUpperCase() : '';
}

/** Display scale for a person texture, which is painted at TownArt.RES resolution. */
function scaleOf(c) {
  const stage = c && c.age_stage;
  return 0.64 / TownArt.RES * ({ infant: 0.5, child: 0.7, teen: 0.86 }[stage] || 1);
}

function textureFor(scene, key, make) {
  if (!scene.textures.exists(key)) scene.textures.addCanvas(key, make());
  return key;
}

function personTextures(scene, agent) {
  const c = citizen(agent.id), pet = c && c.pet;
  const look = pet ? c.appearance || {} : lookOf(agent);
  const sig = (pet ? 'pet:' : 'person:') + agent.name + JSON.stringify(look);
  return [0, 1, 2, 3, 4].map(f => textureFor(scene, sig + ':' + f,
    () => pet ? TownArt.pet(agent.name, f, look) : TownArt.person(look, f)));
}

// ============================================================
// SCENE
// ============================================================
class TownScene extends Phaser.Scene {
  constructor() { super({ key: 'TownScene' }); }

  create() {
    gameScene = this;
    this.people = {};
    this.buildings = {};
    this.animals = {};
    this.season = null;
    this.trees = [];
    this.amenities = {};
    this.sunShadows = [];
    textureFor(this, 'softshadow', () => TownArt.softShadow());
    this.center = { x: 68 * TILE, y: 44 * TILE };

    const ground = this.textures.createCanvas('ground', WORLD_W / 2, WORLD_H / 2);
    this.ground = ground;
    this.add.image(0, 0, 'ground').setOrigin(0).setScale(2).setDepth(DEPTH.ground);
    this.ripples = this.add.graphics().setDepth(DEPTH.water);
    this.festive = this.add.graphics().setDepth(DEPTH.glow);
    this.bunting = this.add.graphics().setDepth(DEPTH.shade - 1);
    this.shade = this.add.rectangle(0, 0, WORLD_W, WORLD_H, 0x10153a, 0).setOrigin(0).setDepth(DEPTH.shade);
    this.lamps = [[47, 41], [47, 51], [58, 34], [72, 35], [96, 34], [50, 55], [70, 58], [88, 58], [34, 45], [110, 30]].map(([x, y]) => {
      this.add.rectangle(x * TILE, y * TILE, 6, 44, 0x4a3b2e).setOrigin(0.5, 1).setDepth(DEPTH.world + y * TILE);
      this.add.circle(x * TILE, y * TILE - 46, 8, 0xffd98a).setDepth(DEPTH.world + y * TILE);
      return this.add.image(x * TILE, y * TILE - 44, textureFor(this, 'halo', () => this.halo())).setDepth(DEPTH.glow).setBlendMode('ADD').setAlpha(0);
    });

    this.setSeason('spring');
    this.plantTrees();

    const cam = this.cameras.main;
    cam.setBounds(0, 0, WORLD_W, WORLD_H);
    cam.setZoom(currentZoom);
    cam.centerOn(this.center.x, this.center.y);
    this.cursors = this.input.keyboard.createCursorKeys();
    updateZoomLabel();

    this.input.on('wheel', (p, objects, dx, dy) => setZoom(currentZoom + (dy > 0 ? -0.1 : 0.1)));
    let drag = null;
    this.input.on('pointerdown', p => { drag = { x: p.x, y: p.y, moved: 0 }; this.tweens.killTweensOf(this.center); });
    this.input.on('pointermove', p => {
      if (!drag || !p.isDown) return;
      this.center.x += (drag.x - p.x) / currentZoom;
      this.center.y += (drag.y - p.y) / currentZoom;
      drag.moved += Math.abs(drag.x - p.x) + Math.abs(drag.y - p.y);
      drag.x = p.x; drag.y = p.y;
    });
    this.input.on('pointerup', (p, over) => {
      if (drag && drag.moved < 6 && over.length) {
        const id = over[over.length - 1].getData('agent');
        if (id) { this.selectAgent(id); openAgentDetail(id); }
      }
      drag = null;
    });

    connectWS();
    initMinimap();
  }

  halo() {
    const c = TownArt.canvas(220, 220), ctx = c.getContext('2d');
    const g = ctx.createRadialGradient(110, 110, 4, 110, 110, 110);
    g.addColorStop(0, 'rgba(255,196,96,0.55)'); g.addColorStop(1, 'rgba(255,170,60,0)');
    ctx.fillStyle = g; ctx.fillRect(0, 0, 220, 220);
    return c;
  }

  setSeason(season) {
    if (season === this.season) return;
    this.season = season;
    TownArt.terrain(this.ground.getCanvas(), season);
    this.ground.refresh();
    for (const t of this.trees) t.setTexture(this.treeKey(t.getData('variant')));
    drawMinimapBase();
  }

  treeKey(variant) {
    return textureFor(this, `tree-${this.season}-${variant}`, () => TownArt.tree(this.season, variant));
  }

  plantTrees() {
    const random = TownArt.rng('forest');
    // groves as [x0, y0, x1, y1, how many], in tiles
    const groves = [[26, 5, 43, 12, 40], [50, 5, 61, 10, 18], [112, 2, 140, 17, 70], [126, 18, 140, 42, 34],
      [1, 22, 13, 42, 38], [4, 44, 15, 62, 30], [1, 64, 18, 98, 80], [0, 80, 50, 100, 150], [42, 84, 98, 100, 140],
      [100, 66, 118, 76, 40], [120, 84, 140, 100, 70], [136, 60, 140, 82, 16], [2, 2, 20, 14, 14], [64, 3, 104, 9, 14],
      [42, 66, 48, 80, 12], [63, 66, 67, 80, 8], [81, 66, 85, 80, 8]];
    const spots = [];
    for (const [x0, y0, x1, y1, n] of groves) {
      for (let i = 0; i < n; i++) spots.push([x0 + random() * (x1 - x0), y0 + random() * (y1 - y0)]);
    }
    for (const [x, y] of spots.sort((a, b) => a[1] - b[1])) {
      if (Math.hypot(x - TownArt.POND.x, y - TownArt.POND.y) < 6) continue;
      const variant = Math.floor(random() * 3), scale = 0.75 + random() * 0.45;
      const shadow = this.shadow(x * TILE, y * TILE, 90 * scale, 34 * scale);
      const tree = this.add.image(x * TILE, y * TILE + 6, this.treeKey(variant))
        .setOrigin(0.5, 0.92).setScale(scale).setDepth(DEPTH.world + y * TILE);
      tree.setData({ variant, phase: random() * 6.28, shadow });
      this.trees.push(tree);
    }
  }

  /** A soft contact shadow that leans away from the sun. */
  shadow(x, y, w, h, lean = true) {
    const image = this.add.image(x, y, 'softshadow').setDisplaySize(w, h).setDepth(DEPTH.shadow);
    if (lean) this.sunShadows.push({ image, x, w, h });
    return image;
  }

  // ---------- community spaces ----------
  syncAmenities() {
    for (const a of town().amenities || []) {
      if (this.amenities[a.key]) { this.amenities[a.key].data = a; continue; }
      const { x, y } = tilePx(a.x, a.y);
      const flat = a.key === 'sports_field' || a.key === 'miso_sunbeam';
      const image = this.add.image(x, y, textureFor(this, 'amenity-' + a.key, () => TownArt.amenity(a.key)))
        .setOrigin(0.5, flat ? 0.75 : 1).setDepth(flat ? DEPTH.decor : DEPTH.world + y - 6);
      if (!flat) this.shadow(x, y - 4, image.width * 1.1, 30);
      const label = this.label(x, y + 14, a.name, '#fff3d0').setFontSize(12).setVisible(false);
      const entry = this.amenities[a.key] = { data: a, image, label };
      image.setInteractive({ useHandCursor: true });
      image.on('pointerover', () => {
        const names = entry.data.names && entry.data.names.length ? '\n' + entry.data.names.join(' · ') : '';
        label.setText(`${entry.data.name}\n${entry.data.description}${names}`).setAlign('center').setWordWrapWidth(280).setOrigin(0.5, 0).setVisible(true);
      });
      image.on('pointerout', () => label.setVisible(false));
      if (a.key === 'miso_sunbeam') {
        this.sunbeam = this.add.image(x, y + 34, textureFor(this, 'sunbeam', () => TownArt.sunbeam()))
          .setOrigin(0.56, 1).setDepth(DEPTH.glow - 1).setBlendMode('ADD');
      }
    }
  }

  /** Flags strung between neighbouring buildings while a festival or town event is on. */
  syncBunting() {
    const res = town().resources || {};
    const on = !!res.holiday_name || (town().events || []).some(e => Math.abs(e.tick_id - res.tick_id) <= 4);
    const done = (town().structures || []).filter(s => s.progress_pct >= 100 && !['bridge', 'garden', 'monument', 'watchtower'].includes(s.kind))
      .sort((a, b) => a.x - b.x);
    const signature = on + done.map(s => s.structure_id).join();
    if (signature === this.buntingSignature) return;
    this.buntingSignature = signature;
    const g = this.bunting; g.clear();
    if (!on) return;
    const colors = [0xe9605a, 0xf2c14a, 0x5aa9c9, 0x8cbf5a, 0xd58ac0];
    for (const a of done) {
      const b = done.filter(s => s.x > a.x && s.x - a.x < 18 && Math.abs(s.y - a.y) < 8).sort((p, q) => p.x - q.x)[0];
      if (!b) continue;
      const end = (s, side) => ({ x: s.x * TILE + side * TownArt.size(s.kind).w * 0.4, y: tilePx(s.x, s.y).y - TownArt.size(s.kind).h * 0.55 });
      const p = end(a, 1), q = end(b, -1), n = Math.max(6, Math.round(Math.hypot(q.x - p.x, q.y - p.y) / 22));
      let last = p;
      for (let i = 1; i <= n; i++) {
        const t = i / n, x = p.x + (q.x - p.x) * t, y = p.y + (q.y - p.y) * t + Math.sin(Math.PI * t) * 34;
        g.lineStyle(2, 0x3a2c20, 0.85); g.lineBetween(last.x, last.y, x, y);
        const mx = (last.x + x) / 2, my = (last.y + y) / 2;
        g.fillStyle(colors[i % colors.length], 1); g.fillTriangle(mx - 8, my, mx + 8, my, mx, my + 18);
        last = { x, y };
      }
    }
  }

  // ---------- structures ----------
  syncStructures() {
    const list = town().structures || [];
    for (const t of this.trees) {
      const x = t.x / TILE, y = (t.y - 6) / TILE;
      // Hide trees that would cover a building, including one planned in a grove.
      t.setVisible(!list.some(s => Math.abs(x - s.x) < TownArt.size(s.kind).w / TILE / 2 + 2 && y > s.y - TownArt.size(s.kind).h / TILE - 1 && y < s.y + 4));
    }
    const agentsById = Object.fromEntries((worldState.all_agents || []).map(a => [a.id, a]));
    for (const s of list) {
      const sig = [s.kind, s.x, s.y, s.progress_pct, s.status, s.condition_pct < 40, (s.builder_ids || []).join()].join('|');
      let b = this.buildings[s.structure_id];
      if (b && b.sig === sig) continue;
      if (b) this.dropBuilding(s.structure_id);
      b = this.buildings[s.structure_id] = { sig, parts: [], hammers: [] };
      const x = s.x * TILE, y = s.y * TILE, size = TownArt.size(s.kind);
      const add = part => { b.parts.push(part); return part; };
      const flat = ['bridge', 'garden'].includes(s.kind);
      const depth = flat ? DEPTH.decor : DEPTH.world + y - 24;
      if (!flat) add(this.shadow(x, y - 4, size.w * 1.3, 66));

      if (s.progress_pct >= 100) {
        const image = add(this.add.image(x, y, textureFor(this, `b-${s.structure_id}-${s.kind}`, () => TownArt.building(s))).setOrigin(0.5, 1).setDepth(depth));
        if (s.status === 'damaged') {
          image.setTint(0xb0a49a);
          add(this.label(x, y - size.h - 6, `${s.name} · damaged`, '#ffd0c4'));
        }
        b.glow = add(this.add.image(x, y, textureFor(this, 'glow-' + s.kind, () => TownArt.glow(s.kind))).setOrigin(0.5, 1).setDepth(DEPTH.glow).setBlendMode('ADD').setAlpha(0));
      } else {
        const key = textureFor(this, `site-${s.structure_id}-${s.progress_pct}`, () => TownArt.site(s));
        add(this.add.image(x, y + 8, key).setOrigin(0.5, 1).setDepth(depth));
        const bar = add(this.add.graphics().setDepth(DEPTH.plate));
        const top = y - size.h - 18;
        bar.fillStyle(0x231c16, 0.85); bar.fillRoundedRect(x - 80, top, 160, 18, 9);
        if (s.progress_pct > 0) { bar.fillStyle(0xf2b33d, 1); bar.fillRoundedRect(x - 77, top + 3, Math.max(12, 154 * s.progress_pct / 100), 12, 6); }
        const label = add(this.label(x, top - 12, `${s.name} · ${s.progress_pct}%`, '#ffe9b8'));
        this.tweens.add({ targets: [bar, label], y: '-=6', duration: 1100, yoyo: true, repeat: -1, ease: 'Sine.easeInOut' });
        // builder avatars up on the scaffolding, hammering
        (s.builder_ids || []).slice(0, 4).forEach((id, i) => {
          const agent = agentsById[id];
          if (!agent) return;
          const bx = x - size.w / 2 + 30 + i * (size.w - 60) / 3, by = y - 30 - (i % 2) * 44;
          add(this.add.image(bx, by, personTextures(this, agent)[0]).setOrigin(0.5, 1).setScale(scaleOf(citizen(id)) * 0.85).setDepth(depth + 1));
          const hammer = add(this.add.container(bx + 18, by - 26).setDepth(depth + 2));
          hammer.add([this.add.rectangle(0, -9, 4, 22, 0x8a5a36), this.add.rectangle(0, -21, 18, 9, 0x6b7078)]);
          this.tweens.add({ targets: hammer, angle: { from: -40, to: 55 }, duration: 320, yoyo: true, repeat: -1, delay: i * 130 });
        });
      }
    }
    const ids = new Set(list.map(s => String(s.structure_id)));
    for (const id of Object.keys(this.buildings)) if (!ids.has(id)) this.dropBuilding(id);
  }

  dropBuilding(id) {
    for (const part of this.buildings[id].parts) { this.tweens.killTweensOf(part); part.destroy(); }
    this.sunShadows = this.sunShadows.filter(s => !this.buildings[id].parts.includes(s.image));
    delete this.buildings[id];
  }

  label(x, y, text, fill) {
    return this.add.text(x, y, text, { fontFamily: 'sans-serif', fontSize: '15px', fontStyle: 'bold', color: fill, stroke: '#2a2018', strokeThickness: 4 })
      .setOrigin(0.5).setDepth(DEPTH.plate).setResolution(2);
  }

  // ---------- wildlife ----------
  syncWildlife() {
    const seen = new Set();
    for (const w of town().wildlife || []) {
      const home = tilePx(w.x, w.y);
      for (let i = 0; i < Math.min(w.count, 6); i++) {
        const key = w.id + '-' + i;
        seen.add(key);
        let a = this.animals[key];
        if (!a) {
          const random = TownArt.rng(key);
          const sprite = this.add.image(home.x, home.y, textureFor(this, 'wild-' + w.species, () => TownArt.animal(w.species)))
            .setScale(w.species === 'deer' ? 0.95 : w.species === 'fox' ? 0.8 : w.species === 'bee' ? 0.35 : 0.6).setOrigin(0.5, 0.9);
          const shadow = this.add.ellipse(home.x, home.y, sprite.displayWidth * 0.6, 9, 0x1d3018, 0.25).setDepth(DEPTH.shadow);
          a = this.animals[key] = {
            sprite, shadow, species: w.species, x: home.x, y: home.y, phase: random() * 6.28,
            dx: (random() - 0.5) * 140, dy: (random() - 0.5) * 100,
          };
        }
        a.tx = home.x; a.ty = home.y;
      }
    }
    for (const key of Object.keys(this.animals)) {
      if (seen.has(key)) continue;
      this.animals[key].sprite.destroy(); this.animals[key].shadow.destroy();
      delete this.animals[key];
    }
  }

  // ---------- people ----------
  syncPeople() {
    const list = residents(), seen = new Set(), stacked = {};
    for (const agent of list) {
      seen.add(agent.id);
      const c = citizen(agent.id);
      const pos = tilePx(agent.x, agent.y);
      // Fan out residents who share a tile so each stays visible and clickable.
      const n = stacked[agent.x + ',' + agent.y] = (stacked[agent.x + ',' + agent.y] || 0) + 1;
      if (n > 1) { pos.x += (n % 2 ? -1 : 1) * Math.ceil((n - 1) / 2) * 76; pos.y += (n % 2) * 10; }
      let p = this.people[agent.id];
      if (!p) {
        p = this.people[agent.id] = {
          x: pos.x, y: pos.y, phase: TownArt.rng(agent.name)() * 6.28, bubble: null, lastAction: null,
          shadow: this.shadow(pos.x, pos.y, 46, 18, false),
          ring: this.add.ellipse(pos.x, pos.y, 52, 24).setStrokeStyle(3, 0xffd45a).setVisible(false).setDepth(DEPTH.shadow + 1),
          sprite: this.add.image(pos.x, pos.y, personTextures(this, agent)[0]).setOrigin(0.5, 0.94),
          plate: this.add.image(pos.x, pos.y, '__DEFAULT').setOrigin(0.5, 0).setScale(0.5).setDepth(DEPTH.plate),
        };
        p.sprite.setInteractive({ useHandCursor: true }).setData('agent', agent.id);
      }
      p.textures = personTextures(this, agent);
      p.scale = scaleOf(c);
      p.shadow.setDisplaySize(160 * p.scale, 56 * p.scale);
      p.plate.setTexture(textureFor(this, `plate:${agent.name}:${pillOf(c)}`, () => TownArt.nameplate(agent.name, pillOf(c))));
      const away = agent.status === 'offline';
      p.sprite.setAlpha(away ? 0.78 : 1); p.plate.setAlpha(away ? 0.85 : 1);
      p.ring.setVisible(agent.id === selectedAgent);
      p.tx = pos.x; p.ty = pos.y;
      p.row = (n - 1) % 3; // stagger nameplates of neighbours

      const act = agent.current_action || '';
      if (act.startsWith('saying: "') && act !== p.lastAction) {
        p.lastAction = act;
        this.showSpeechBubble(agent.id, act.slice(9, -1));
      }
    }
    for (const id of Object.keys(this.people)) {
      if (seen.has(id)) continue;
      const p = this.people[id];
      for (const part of [p.sprite, p.shadow, p.ring, p.plate, p.bubble]) if (part) part.destroy();
      delete this.people[id];
    }
  }

  showSpeechBubble(id, text) {
    const p = this.people[id];
    if (!p) return;
    if (p.bubble) p.bubble.destroy();
    const short = text.length > 120 ? text.slice(0, 120) + '…' : text;
    const txt = this.add.text(0, -16, short, { fontFamily: 'sans-serif', fontSize: '13px', color: '#2a2018', wordWrap: { width: 260 } })
      .setOrigin(0.5, 1).setResolution(2);
    const w = txt.width + 22, h = txt.height + 16;
    const bg = this.add.graphics();
    bg.fillStyle(0xfffaf0, 0.96); bg.fillRoundedRect(-w / 2, -h - 8, w, h, 12); bg.fillTriangle(-6, -9, 6, -9, 0, 1);
    const bubble = p.bubble = this.add.container(p.x, p.y - 86, [bg, txt]).setDepth(DEPTH.bubble);
    this.tweens.add({ targets: bubble, alpha: 0, delay: 6000, duration: 1500, onComplete: () => { bubble.destroy(); if (p.bubble === bubble) p.bubble = null; } });
  }

  selectAgent(id) {
    selectedAgent = id;
    for (const [n, p] of Object.entries(this.people)) p.ring.setVisible(n === id);
    const p = this.people[id];
    if (p) this.tweens.add({ targets: this.center, x: p.x + drawerOverlap() / 2 / currentZoom, y: p.y - 30, duration: 500, ease: 'Sine.easeInOut' });
    document.querySelectorAll('#agent-list li').forEach(li => li.classList.toggle('selected', li.dataset.agent === id));
  }

  // ---------- per frame ----------
  update(time, delta) {
    const cam = this.cameras.main, step = 600 * delta / 1000 / currentZoom;
    if (this.cursors.left.isDown) this.center.x -= step;
    if (this.cursors.right.isDown) this.center.x += step;
    if (this.cursors.up.isDown) this.center.y -= step;
    if (this.cursors.down.isDown) this.center.y += step;
    const hw = cam.width / currentZoom / 2, hh = cam.height / currentZoom / 2;
    this.center.x = Phaser.Math.Clamp(this.center.x, Math.min(hw, WORLD_W / 2), Math.max(WORLD_W - hw, WORLD_W / 2));
    this.center.y = Phaser.Math.Clamp(this.center.y, Math.min(hh, WORLD_H / 2), Math.max(WORLD_H - hh, WORLD_H / 2));
    cam.centerOn(this.center.x, this.center.y);

    const windy = ['wind', 'storm'].includes((town().resources || {}).weather);
    const sway = windy ? 4.5 : 1.6;
    for (const t of this.trees) t.angle = Math.sin(time / (windy ? 420 : 900) + t.getData('phase')) * sway;

    this.drawRipples(time);

    for (const p of Object.values(this.people)) {
      const dx = p.tx - p.x, dy = p.ty - p.y, distance = Math.hypot(dx, dy);
      const walking = distance > 1.5;
      if (walking) {
        const move = Math.min(distance, Math.max(90, distance * 1.2) * delta / 1000);
        p.x += dx / distance * move; p.y += dy / distance * move;
      }
      const bob = walking ? Math.abs(Math.sin(time / (95 * 4) * Math.PI)) * 3.5 : 0;
      const breath = walking ? 1 : 1 + Math.sin(time / 650 + p.phase) * 0.014;
      p.sprite.setTexture(p.textures[walking ? [3, 1, 3, 0, 4, 2, 4, 0][Math.floor(time / 95) % 8] : 0]);
      p.sprite.setPosition(p.x, p.y - bob).setScale(walking && dx < -4 ? -p.scale : p.scale, p.scale * breath)
        .setAngle(walking ? Math.sin(time / 120) * 2 : 0).setDepth(DEPTH.world + p.y);
      p.shadow.setPosition(p.x, p.y);
      p.ring.setPosition(p.x, p.y);
      const plate = Phaser.Math.Clamp(0.45 / currentZoom, 0.5, 1); // readable zoomed out
      p.plate.setScale(plate).setPosition(p.x, p.y + 3 + p.row * 31 * plate);
      if (p.bubble) p.bubble.setPosition(p.x, p.y - 86);
    }

    for (const a of Object.values(this.animals)) {
      a.x += (a.tx - a.x) * Math.min(1, delta / 1500);
      a.y += (a.ty - a.y) * Math.min(1, delta / 1500);
      const slow = a.species === 'bee' ? 500 : 3200;
      const wx = Math.sin(time / slow + a.phase), wy = Math.cos(time / (slow * 1.3) + a.phase);
      let x = a.x + a.dx + wx * 46, y = a.y + a.dy + wy * 28;
      const hop = a.species === 'bee' ? 26 + Math.sin(time / 90 + a.phase) * 5
        : a.species === 'duck' ? Math.sin(time / 500 + a.phase) * 2
        : Math.max(0, Math.sin(time / 260 + a.phase)) * (a.species === 'rabbit' || a.species === 'sparrow' ? 8 : 2);
      const flip = Math.cos(time / slow + a.phase) < 0;
      a.sprite.setPosition(x, y - hop).setFlipX(flip).setDepth(DEPTH.world + y);
      a.shadow.setPosition(x, y);
    }
  }

  drawRipples(time) {
    if (time - (this.lastRipple || 0) < 60) return;
    this.lastRipple = time;
    const g = this.ripples; g.clear();
    if (this.season === 'winter') return;
    const { POND, STREAM } = TownArt;
    for (let i = 0; i < 7; i++) {
      const t = (time / 2600 + i / 7) % 1;
      const x = (POND.x + Math.sin(i * 2.4) * POND.rx * 0.55) * TILE, y = (POND.y + Math.cos(i * 1.7) * POND.ry * 0.5) * TILE;
      g.lineStyle(2, 0xffffff, 0.55 * (1 - t)); g.strokeEllipse(x, y, 12 + t * 50, 5 + t * 20);
    }
    // wavering reflections that glint on the pond
    for (let i = 0; i < 14; i++) {
      const x = (POND.x + Math.sin(i * 5.1) * POND.rx * 0.66) * TILE + Math.sin(time / 900 + i) * 9;
      const y = (POND.y + Math.cos(i * 3.3) * POND.ry * 0.62) * TILE;
      g.fillStyle(0xeaf8ff, 0.12 + 0.22 * Math.max(0, Math.sin(time / 700 + i * 2)));
      g.fillEllipse(x, y, 30 + Math.sin(time / 500 + i) * 10, 3);
    }
    for (let s = 0; s < STREAM.length - 1; s++) {
      for (let i = 0; i < 5; i++) {
        const t = (time / 4200 + i / 5 + s * 0.13) % 1;
        const x = (STREAM[s][0] + (STREAM[s + 1][0] - STREAM[s][0]) * t) * TILE + Math.sin(i * 9) * 14;
        const y = (STREAM[s][1] + (STREAM[s + 1][1] - STREAM[s][1]) * t) * TILE;
        g.lineStyle(2, 0xffffff, 0.5 * Math.sin(t * Math.PI)); g.beginPath();
        g.arc(x, y, 9, 0.25 * Math.PI, 0.75 * Math.PI); g.strokePath();
      }
    }
  }

  // ---------- light ----------
  applyLight() {
    const res = town().resources || {};
    this.setSeason(res.season || 'spring');
    const hour = worldState.clock.hour + worldState.clock.minute / 60;
    // [hour, color, strength], blended between neighbours
    const keys = [[0, 0x0d1240, 0.52], [5, 0x1b2150, 0.45], [6.5, 0xff9a5a, 0.16], [8.5, 0xfff2d0, 0], [16.5, 0xfff2d0, 0],
      [18.5, 0xff7a33, 0.2], [20, 0x2a2060, 0.38], [24, 0x0d1240, 0.52]];
    let i = 0;
    while (i < keys.length - 2 && hour >= keys[i + 1][0]) i++;
    const [h0, c0, a0] = keys[i], [h1, c1, a1] = keys[i + 1];
    const t = Phaser.Math.Clamp((hour - h0) / (h1 - h0), 0, 1);
    const mix = Phaser.Display.Color.Interpolate.ColorWithColor(Phaser.Display.Color.ValueToColor(c0), Phaser.Display.Color.ValueToColor(c1), 100, t * 100);
    let color = Phaser.Display.Color.GetColor(mix.r, mix.g, mix.b), alpha = a0 + (a1 - a0) * t;

    const overcast = { rain: 0.14, storm: 0.28, fog: 0.04, snow: 0.04 }[res.weather] || 0;
    if (overcast > alpha) { color = 0x3a4660; alpha = overcast; }
    this.shade.setFillStyle(color, alpha);

    // The sun rises in the east, so morning shadows lean west and evening ones east.
    const sun = hour > 5.5 && hour < 19.5 && !overcast ? 1 : 0.25;
    const lean = Phaser.Math.Clamp((hour - 12) / 6, -1, 1) * sun;
    for (const s of this.sunShadows) {
      const stretch = 1 + Math.abs(lean) * 0.45;
      s.image.setDisplaySize(s.w * stretch, s.h).setX(s.x + lean * s.w * 0.24).setAlpha(0.65 + sun * 0.35);
    }
    if (this.sunbeam) this.sunbeam.setAlpha(hour >= 6 && hour < 18 && !overcast ? 0.65 : 0.2);

    const dark = hour < 6 || hour >= 18.5 ? 1 : hour < 7.5 || hour >= 17 ? 0.6 : overcast > 0.1 ? 0.5 : 0.18;
    for (const b of Object.values(this.buildings)) if (b.glow) b.glow.setAlpha(dark);
    for (const lamp of this.lamps) lamp.setAlpha(dark > 0.5 ? dark : 0);
    this.drawHoliday(res.holiday_name);
    weather.set(res.weather, res.season);
    this.syncBunting();
    birdsong.hour(hour);
  }

  drawHoliday(name) {
    if (name === this.holiday) return;
    this.holiday = name;
    const g = this.festive; g.clear();
    if (!name) return;
    const colors = {
      'Bloom Day': [0xff9ec4, 0xfff08a, 0xb9f28a], 'Lantern Night': [0xffb347, 0xff6b4a, 0xffe08a],
      'Harvest Supper': [0xffa23a, 0xd9522b, 0xffd35c], 'Longnight': [0x8fd4ff, 0xffffff, 0xc7a6ff],
    }[name] || [0xffd35c, 0xff8a5c, 0x8fd4ff];
    // strings of lanterns across the square and main street
    for (const [a, b] of [[[42, 42], [52, 42]], [[42, 49], [52, 49]], [[60, 32], [70, 33]], [[70, 33], [80, 34]], [[80, 34], [90, 33]]]) {
      const ax = a[0] * TILE, ay = a[1] * TILE - 70, bx = b[0] * TILE, by = b[1] * TILE - 70;
      g.lineStyle(2, 0x3a2c20, 0.8); g.beginPath(); g.moveTo(ax, ay);
      for (let i = 1; i <= 10; i++) g.lineTo(ax + (bx - ax) * i / 10, ay + (by - ay) * i / 10 + Math.sin(Math.PI * i / 10) * 30);
      g.strokePath();
      for (let i = 1; i < 10; i++) {
        const x = ax + (bx - ax) * i / 10, y = ay + (by - ay) * i / 10 + Math.sin(Math.PI * i / 10) * 30 + 8;
        g.fillStyle(colors[i % colors.length], 0.28); g.fillCircle(x, y, 17);
        g.fillStyle(colors[i % colors.length], 1); g.fillEllipse(x, y, 12, 16);
      }
    }
  }
}

// ============================================================
// WEATHER (screen-space canvas above the game)
// ============================================================
const weather = (() => {
  const canvas = document.getElementById('weather-fx');
  const ctx = canvas.getContext('2d');
  let kind = 'clear', season = 'spring';
  const drops = Array.from({ length: 260 }, () => ({ x: Math.random(), y: Math.random(), s: 0.5 + Math.random() }));
  function frame(time) {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    ctx.clearRect(0, 0, w, h);
    const wrap = v => ((v % 1) + 1) % 1;
    if (kind === 'rain' || kind === 'storm') {
      ctx.strokeStyle = 'rgba(200,225,255,0.45)'; ctx.lineWidth = 1.3; ctx.beginPath();
      for (const d of drops) {
        const x = wrap(d.x - time / 9000) * w, y = wrap(d.y + time * d.s / 900) * h;
        ctx.moveTo(x, y); ctx.lineTo(x - 4, y + 14 * d.s);
      }
      ctx.stroke();
      if (kind === 'storm' && time % 7000 < 120) { ctx.fillStyle = 'rgba(235,240,255,0.35)'; ctx.fillRect(0, 0, w, h); }
    } else if (kind === 'snow') {
      ctx.fillStyle = 'rgba(255,255,255,0.9)';
      for (const d of drops) {
        ctx.beginPath();
        ctx.arc(wrap(d.x + Math.sin(time / 1500 + d.y * 20) * 0.015) * w, wrap(d.y + time * d.s / 9000) * h, 1.2 + d.s * 1.6, 0, Math.PI * 2);
        ctx.fill();
      }
    } else if (kind === 'fog') {
      for (let i = 0; i < 9; i++) {
        const x = wrap(i * 0.37 + time / 60000) * (w + 500) - 250, y = wrap(i * 0.61) * h;
        const g = ctx.createRadialGradient(x, y, 0, x, y, 260);
        g.addColorStop(0, 'rgba(228,232,235,0.4)'); g.addColorStop(1, 'rgba(228,232,235,0)');
        ctx.fillStyle = g; ctx.fillRect(x - 260, y - 260, 520, 520);
      }
    } else if (kind === 'heat') {
      ctx.fillStyle = `rgba(255,170,60,${0.08 + Math.sin(time / 900) * 0.025})`; ctx.fillRect(0, 0, w, h);
    }
    // drifting petals or leaves
    const leaf = season === 'autumn' ? '#d9772f' : season === 'spring' ? '#f7b9cc' : null;
    if (leaf && kind !== 'rain' && kind !== 'storm') {
      ctx.fillStyle = leaf;
      const n = kind === 'wind' ? 70 : 24;
      for (let i = 0; i < n; i++) {
        const d = drops[i], x = wrap(d.x + time * d.s / (kind === 'wind' ? 5000 : 22000)) * w;
        const y = wrap(d.y + time * d.s / 16000 + Math.sin(time / 700 + i) * 0.01) * h;
        ctx.beginPath(); ctx.ellipse(x, y, 4.5, 2.5, time / 500 + i, 0, Math.PI * 2); ctx.fill();
      }
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
  return { set(k, s) { kind = k || 'clear'; season = s || 'spring'; } };
})();

// ============================================================
// BIRDSONG (synthesised; silent until the button is clicked)
// ============================================================
const birdsong = (() => {
  const button = document.getElementById('birdsong');
  let audio = null, on = false, hour = 6, timer = null;
  const morning = () => hour >= 5 && hour < 10.5;
  function chirp() {
    const start = audio.currentTime + 0.05, base = 2400 + Math.random() * 1600;
    for (let i = 0; i < 2 + Math.floor(Math.random() * 4); i++) {
      const at = start + i * 0.13, osc = audio.createOscillator(), gain = audio.createGain();
      osc.frequency.setValueAtTime(base, at);
      osc.frequency.exponentialRampToValueAtTime(base * (1.15 + Math.random() * 0.3), at + 0.08);
      gain.gain.setValueAtTime(0.0001, at);
      gain.gain.exponentialRampToValueAtTime(0.025, at + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.1);
      osc.connect(gain).connect(audio.destination);
      osc.start(at); osc.stop(at + 0.12);
    }
  }
  function loop() {
    if (!on) return;
    if (morning()) chirp();
    timer = setTimeout(loop, 700 + Math.random() * 2600);
  }
  function label() {
    button.textContent = !on ? 'Birdsong off' : morning() ? 'Birdsong on' : 'Birdsong on (mornings)';
    button.setAttribute('aria-pressed', on);
  }
  button.addEventListener('click', () => {
    on = !on;
    clearTimeout(timer);
    if (on) { audio = audio || new AudioContext(); audio.resume(); loop(); }
    else if (audio) audio.suspend();
    label();
  });
  return { hour(h) { hour = h; label(); } };
})();

// ============================================================
// MINIMAP
// ============================================================
const minimapBase = TownArt.canvas(200, 143);

function drawMinimapBase() {
  if (!gameScene) return;
  minimapBase.getContext('2d').drawImage(gameScene.ground.getCanvas(), 0, 0, 200, 143);
}

function initMinimap() {
  const canvas = document.getElementById('minimap');
  canvas.addEventListener('click', e => {
    const rect = canvas.getBoundingClientRect();
    gameScene.center.x = (e.clientX - rect.left) / rect.width * WORLD_W;
    gameScene.center.y = (e.clientY - rect.top) / rect.height * WORLD_H;
  });
  setInterval(drawMinimap, 300);
}

function drawMinimap() {
  const canvas = document.getElementById('minimap'), ctx = canvas.getContext('2d');
  const sx = canvas.width / WORLD_W, sy = canvas.height / WORLD_H;
  ctx.drawImage(minimapBase, 0, 0);
  for (const s of town().structures || []) {
    const size = TownArt.size(s.kind);
    ctx.fillStyle = s.progress_pct < 100 ? '#f2b33d' : '#8d4a39';
    ctx.fillRect(s.x * TILE * sx - size.w * sx / 2, (s.y * TILE - size.h * 0.7) * sy, size.w * sx, size.h * 0.7 * sy);
  }
  for (const a of residents()) {
    ctx.beginPath();
    ctx.arc(a.x * TILE * sx, a.y * TILE * sy, a.id === selectedAgent ? 4 : 2.5, 0, Math.PI * 2);
    ctx.fillStyle = a.id === selectedAgent ? '#ffd700' : '#ffffff';
    ctx.fill(); ctx.strokeStyle = '#000'; ctx.lineWidth = 0.7; ctx.stroke();
  }
  const view = gameScene.cameras.main.worldView;
  ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5;
  ctx.strokeRect(view.x * sx, view.y * sy, view.width * sx, view.height * sy);
}

// ============================================================
// ZOOM AND RESIZE
// ============================================================
function setZoom(value) {
  currentZoom = Math.round(Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, value)) * 10) / 10;
  if (gameScene) gameScene.cameras.main.setZoom(currentZoom);
  updateZoomLabel();
}
function updateZoomLabel() { document.getElementById('zoom-label').textContent = currentZoom.toFixed(1) + 'x'; }
document.getElementById('zoom-in').addEventListener('click', () => setZoom(currentZoom + 0.2));
document.getElementById('zoom-out').addEventListener('click', () => setZoom(currentZoom - 0.2));

// ============================================================
// WEBSOCKET + SIDEBAR
// ============================================================
function esc(t) {
  return String(t).replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
}

function connectWS() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${proto}://${location.host}/ws/world/`);
  const status = document.getElementById('status');
  ws.onopen = () => { status.innerHTML = '<span class="connected">Connected</span>'; };
  ws.onclose = () => {
    status.innerHTML = '<span class="disconnected">Disconnected - reconnecting...</span>';
    setTimeout(connectWS, 3000);
  };
  ws.onerror = () => ws.close();
  ws.onmessage = e => {
    const data = JSON.parse(e.data);
    if (data.type !== 'world_state') return;
    worldState = data;
    gameScene.syncStructures();
    gameScene.syncWildlife();
    gameScene.syncAmenities();
    gameScene.syncPeople();
    gameScene.applyLight();
    updateHeader();
    updateAgentList();

    for (const evt of data.recent_events || []) {
      const key = evt.timestamp + evt.type + evt.description;
      if (lastEvents.has(key)) continue;
      lastEvents.add(key);
      addEventToFeed(evt);
      const said = evt.type === 'message' && (evt.description || '').match(/^(.+?):\s(.+)$/);
      const speaker = said && (worldState.all_agents || []).find(a => a.name === said[1]);
      if (speaker) gameScene.showSpeechBubble(speaker.id, said[2]);
    }
    if (lastEvents.size > 200) lastEvents = new Set([...lastEvents].slice(-100));
    if (detailAgent) { updateAgentDetail(); loadDossier(); }
  };
}

function updateHeader() {
  const c = worldState.clock, r = town().resources || {};
  document.getElementById('clock').textContent =
    `Day ${c.day}, ${String(c.hour).padStart(2, '0')}:${String(c.minute).padStart(2, '0')}`;
  document.getElementById('town-line').textContent = r.season
    ? `${r.holiday_name ? r.holiday_name + ' · ' : ''}${r.season}, ${r.weather}, ${r.temperature_c}°C · food ${r.food} · materials ${r.materials} · treasury ${r.treasury} · hygiene ${r.hygiene} · fire safety ${r.fire_safety} · utilities ${r.utilities}`
    : '';
}

let listSignature = '';
function updateAgentList() {
  const agents = residents();
  const signature = JSON.stringify(agents.map(a => [a.id, a.name, a.current_action, a.zone, lookOf(a), citizen(a.id)?.pet]));
  if (signature === listSignature) return; // keep the list still so it stays clickable
  listSignature = signature;
  const list = document.getElementById('agent-list');
  list.innerHTML = '';
  document.getElementById('agent-count').textContent = `(${agents.length})`;
  for (const a of agents) {
    const li = document.createElement('li');
    li.dataset.agent = a.id;
    if (a.id === selectedAgent) li.classList.add('selected');
    li.onclick = () => gameScene.selectAgent(a.id);

    const portrait = document.createElement('canvas');
    portrait.width = 56; portrait.height = 56;
    portrait.className = 'agent-portrait';
    portrait.getContext('2d').drawImage(portraitOf(a), 6 * TownArt.RES, 0, 84 * TownArt.RES, 84 * TownArt.RES, 0, 0, 56, 56);

    const info = document.createElement('div');
    info.className = 'agent-info';
    info.innerHTML = `<span class="agent-name">${esc(a.name)}</span><span class="agent-action">${esc(a.current_action || (a.status === 'offline' ? 'away' : 'idle'))}</span>`;

    const zone = document.createElement('span');
    zone.className = 'agent-zone';
    zone.textContent = a.zone || '?';

    const button = document.createElement('button');
    button.className = 'agent-detail-btn';
    button.title = `Inspect ${a.name}`;
    button.innerHTML = '&#9776;';
    button.onclick = e => { e.stopPropagation(); gameScene.selectAgent(a.id); openAgentDetail(a.id); };

    li.append(portrait, info, zone, button);
    list.appendChild(li);
  }
}

function portraitOf(agent) {
  const c = citizen(agent.id);
  return c?.pet ? TownArt.pet(agent.name, 0, c.appearance) : TownArt.person(lookOf(agent), 0);
}

const EVENT_CLASS = { message: 'ev-msg', emote: 'ev-emote', move: 'ev-move', world_event: 'ev-world', whisper: 'ev-whisper', town: 'ev-world' };

function eventHtml(type, description) {
  const cls = EVENT_CLASS[type];
  return cls ? `<span class="${cls}">${esc(description)}</span>` : `<span class="ev-type">[${esc(type)}]</span> ${esc(description)}`;
}

function addEventToFeed(evt) {
  const feed = document.getElementById('event-feed');
  const div = document.createElement('div');
  div.className = 'event-item';
  const desc = evt.description || '';
  div.innerHTML = eventHtml(evt.type, desc);
  feed.appendChild(div);
  feed.scrollTop = feed.scrollHeight;
  while (feed.children.length > 100) feed.removeChild(feed.firstChild);
  const names = (worldState.all_agents || []).map(a => a.name);
  for (const agent of residents()) {
    if (!mentions(desc, agent.name, names)) continue;
    const log = agentEventLogs[agent.id] = agentEventLogs[agent.id] || [];
    log.push({ type: evt.type, description: desc });
    if (log.length > 50) log.shift();
  }
}

/** Whether text names this resident, not a longer name that contains theirs. */
function mentions(text, name, names) {
  for (const other of names) if (other !== name && other.includes(name)) text = text.split(other).join(' ');
  return text.includes(name);
}

// ============================================================
// INSPECT DRAWER
// ============================================================
let drawerTab = 'overview';
let dossier = null, dossierError = '', dossierLoading = null;

/** How much of the map the drawer covers: it lies over the sidebar first. */
function drawerOverlap() {
  const drawer = document.getElementById('agent-detail').offsetWidth;
  const sidebar = document.getElementById('sidebar').offsetWidth;
  return drawer >= window.innerWidth ? 0 : Math.max(0, drawer - sidebar);
}

const detailedAgent = () => (worldState.all_agents || []).find(a => a.id === detailAgent);

function openAgentDetail(id) {
  if (id !== detailAgent) { dossier = null; dossierError = ''; civicSignature = ''; }
  detailAgent = id;
  document.getElementById('agent-detail').classList.add('visible');
  showTab(drawerTab);
  loadDossier();
}

function closeAgentDetail() {
  detailAgent = null;
  selectedAgent = null;
  if (gameScene) for (const p of Object.values(gameScene.people)) p.ring.setVisible(false);
  document.getElementById('agent-detail').classList.remove('visible');
}
window.addEventListener('keydown', e => { if (e.key === 'Escape') closeAgentDetail(); });

function showTab(tab) {
  drawerTab = tab;
  for (const b of document.querySelectorAll('#detail-tabs button')) b.setAttribute('aria-selected', b.dataset.tab === tab);
  drawerSignature = '';
  updateAgentDetail();
  document.getElementById('detail-body').scrollTop = 0;
}
for (const b of document.querySelectorAll('#detail-tabs button')) b.onclick = () => showTab(b.dataset.tab);

/** Society residents have a dossier; built-in ones do not. */
async function loadDossier() {
  const agent = detailedAgent();
  if (!agent || !citizen(agent.id) || dossierLoading === agent.id) return;
  dossierLoading = agent.id;
  try {
    const response = await fetch(`/api/residents/${encodeURIComponent(agent.id)}/dossier/`);
    if (!response.ok) throw new Error(response.status);
    const data = await response.json();
    if (detailedAgent()?.id === data.citizen_id) { dossier = data; dossierError = ''; }
  } catch (e) {
    if (detailedAgent()?.id === agent.id) dossierError = 'Could not load this record. Retrying.';
  } finally {
    if (dossierLoading === agent.id) dossierLoading = null;
    updateAgentDetail();
  }
}

const row = (label, value) => `<div class="row"><span>${esc(label)}</span><span>${value}</span></div>`;
const section = (title, html) => `<section><h4>${esc(title)}</h4>${html}</section>`;
const muted = text => `<span class="muted">${esc(text)}</span>`;
const swatch = value => `<i class="dot" style="background:${esc(TownArt.color(value, '#888888'))}"></i>${esc(value || '—')}`;
const list = (items, render, empty) => items && items.length ? items.map(render).join('') : muted(empty);
const signed = n => `${n > 0 ? '+' : ''}${esc(n)}`;
const tone = n => n > 0 ? 'rel-positive' : n < 0 ? 'rel-negative' : 'rel-neutral';
const card = (meta, body, extra = '') => `<div class="card ${extra}"><div class="meta">${meta}</div>${body}</div>`;

const BADGES = {
  registered: ['ok', 'Registered voter'], not_registered: ['todo', 'Not registered'],
  ineligible_pet: ['', 'Ineligible: pet'], ineligible_minor: ['', 'Ineligible: minor'], deceased: ['', 'Deceased'],
};
function voterBadge(registration) {
  const [cls, text] = BADGES[registration.status] || ['', `Ineligible: ${registration.status}`];
  return `<span class="badge ${cls}">${esc(text)}</span>`;
}

function relationshipsHtml(agent) {
  const names = worldState.id_to_name || {};
  const rels = dossier ? dossier.relationships : Object.entries(agent.relationships || {})
    .map(([id, score]) => ({ name: names[id] || id, score })).sort((a, b) => b.score - a.score);
  return section('Relationships', list(rels, r => {
    const more = [r.trust != null ? `trust ${signed(r.trust)}` : '', r.attachment != null ? `attachment ${signed(r.attachment)}` : ''].filter(Boolean).join(' · ');
    return `<div class="card">${row(r.name, `<span class="${tone(r.score)}">${signed(r.score)}</span>`)}`
      + (more ? `<div class="meta">${more}</div>` : '') + (r.reason ? `<div>${esc(r.reason)}</div>` : '') + '</div>';
  }, 'No relationships yet'));
}

function overviewTab(agent, c) {
  const now = section('Now', row('Doing', esc(agent.current_action || 'idle')) + row('Status', esc(agent.status || 'unknown')));
  if (!c) return now + section('Resident', muted('A built-in Oak Hill resident, with no life record.')) + relationshipsHtml(agent);
  const parts = [now];
  if (c.alive === false) parts.push(section('Passed away', esc(c.cause_of_death || 'unknown')));
  if (dossier) {
    parts.push(section('Wellbeing', row('Health', esc(`${dossier.health} / 100${dossier.illness ? `, ${dossier.illness}` : ''}`))
      + row('Weight', esc(`${dossier.fitness_weight} kg`)) + row('Money', esc(dossier.personal_funds))));
    parts.push(section('Voter registration', voterBadge(dossier.voter_registration)));
  }
  parts.push(relationshipsHtml(agent));
  const family = c.family || {};
  const kin = [['Parents', family.parents], ['Siblings', family.siblings], ['Children', family.children]]
    .map(([label, names]) => row(label, names && names.length ? esc(names.join(', ')) : muted('none'))).join('');
  parts.push(section('Family tree', kin + row('Household', c.household ? esc(c.household) : muted('none'))));
  parts.push(section('Marriage', c.marriage
    ? row(c.marriage.status, esc(c.marriage.partner)) + (c.marriage.shared_name ? row('Shared name', esc(c.marriage.shared_name)) : '')
    : muted('Single')));
  parts.push(section('Job', row('Work', c.job ? esc(c.job) : muted('none')) + row('Age', esc(c.age !== undefined ? `${c.age} (${c.age_stage})` : c.age_stage))
    + row('At school', c.school ? 'yes' : 'no') + (c.goal ? row('Goal', esc(c.goal)) : '')));
  parts.push(section('Mood', ['love', 'hate', 'anger', 'surprise'].map(m =>
    row(m, `<span class="meter"><i style="width:${Math.max(0, Math.min(100, Number((c.mood || {})[m]) || 0))}%"></i></span>`)).join('')));
  parts.push(section('Books', list(c.books, b => row(b.title, esc([b.topic, b.wrote ? 'wrote' : '', b.holds ? 'holding' : ''].filter(Boolean).join(' · '))), 'No books yet')));
  if (c.home) parts.push(section('Home', row('Doors', c.home.lockable_doors ? 'lockable' : 'no lock yet') + row('Showers', esc(c.home.showers))));
  const care = (town().pet_care || {})[agent.id];
  if (c.pet) parts.push(section('Care roster', row('Carers', care && care.carers.length ? esc(care.carers.join(', ')) : muted('no one yet'))
    + row('Last fed', care && care.last_fed_tick != null ? `tick ${esc(care.last_fed_tick)}` : muted('not yet'))));
  const cases = (town().cases || []).filter(k => k.accused_id === agent.id);
  if (cases.length) parts.push(section('Cases', cases.map(k => card(`case ${esc(k.case_id)} · tick ${esc(k.tick_id)}`,
    `<div>${esc(k.kind)}, ${esc(k.status)}</div><div class="meta">${esc(k.label || '')}${k.penalty ? ` · ${esc(k.penalty)}` : ''} · restitution ${esc(k.restitution_status)}</div>`)).join('')));
  const repairs = (town().repairs || []).filter(r => r.citizen_ids.includes(agent.id));
  parts.push(section('Repairs and restitution', list(repairs, r => card(`tick ${esc(r.tick_id)} · ${esc(r.kind)}`, `<div>${esc(r.description)}</div>`), 'None recorded')));
  const ledger = c.ledger || {};
  parts.push(section('Ledger', ['votes', 'donations', 'hygiene', 'soup'].map(k => row(k, esc(ledger[k] ?? 0))).join('')));
  return parts.join('');
}

function bodyRows(look) {
  const text = v => Array.isArray(v) ? v.join(', ') : typeof v === 'boolean' ? (v ? 'yes' : '') : v;
  return [['Height', 'height'], ['Shoulders', 'shoulders'], ['Waist', 'waist'], ['Hips', 'hips'], ['Posture', 'posture'],
    ['Face', 'face_shape'], ['Tattoos', 'tattoos'], ['Piercings', 'piercings'], ['Makeup', 'makeup'], ['Eyeliner', 'eyeliner'],
    ['Scars', 'scars'], ['Freckles', 'freckles'], ['Nails', 'nails'], ['Footwear', 'footwear'], ['Outerwear', 'outerwear'],
    ['Jewelry', 'jewelry'], ['Garden dirt', 'garden_dirt'], ['Paint on hands', 'paint_stained_hands']]
    .filter(([, key]) => text(look[key])).map(([label, key]) => row(label, esc(text(look[key])))).join('')
    + Object.entries(look.micro_details_json || {}).map(([k, v]) => row(k.replaceAll('_', ' '), esc(v))).join('');
}

function closetTab(agent, c) {
  if (!c) return section('Closet', muted('Built-in residents have no closet.'));
  const look = c.appearance || {};
  if (c.pet) return section('Appearance', Object.entries(look).map(([k, v]) => row(k.replaceAll('_', ' '), esc(v))).join('') || muted('No record yet.'));
  const appearance = section('Active look', Object.keys(look).length
    ? row('Outfit', look.outfit_style || look.outfit_color ? swatch(look.outfit_color) + ' ' + esc(look.outfit_style || '') : muted('none chosen'))
      + (look.hair_color ? row('Hair', swatch(look.hair_color) + ' ' + esc(look.hair_style || '')) + row('Skin', swatch(look.skin_tone)) + row('Eyes', swatch(look.eye_color))
        + row('Build', esc(look.build || '—')) + row('Accessories', esc((look.accessories || []).join(', ') || 'none')) : '')
      + (look.self_description ? `<div><em>“${esc(look.self_description)}”</em></div>` : '')
      + row('Chosen by', c.chosen ? 'themselves' : muted('not yet'))
    : muted('Has not chosen a look yet.'));
  const details = bodyRows(look);
  const body = details ? section('Body and small details', details) : '';
  if (!dossier) return appearance + body;
  const active = dossier.active_outfit?.outfit_id;
  const owned = dossier.wardrobe_json;
  return appearance + body + section(`Closet (${owned.length})`, list(owned, o => {
    if (o.item) return `<div class="card">${esc(o.name)}</div>`;
    const described = `${o.outfit_color} ${o.outfit_style}`.trim();
    const note = [o.name === described ? '' : esc(described), o.outfit_id === active ? 'wearing' : ''].filter(Boolean).join(' · ');
    return `<div class="card ${o.outfit_id === active ? 'active' : ''}"><div class="row"><span><i class="dot" style="background:${esc(TownArt.color(o.outfit_color, '#888888'))}"></i>${esc(o.name)}</span><span>${note}</span></div></div>`;
  }, 'Empty: nothing chosen yet'));
}

function postHtml(p) {
  const likes = p.likes_json.length;
  return card(`${esc(p.author_name)} · tick ${esc(p.tick_id)}`,
    `<div>${esc(p.body)}</div><div class="meta" title="${esc(p.liked_by.join(', '))}">${likes} like${likes === 1 ? '' : 's'}</div>`);
}

function phoneTab(agent, c) {
  if (!c) return section('Phone', muted('Built-in residents have no phone.'));
  if (!dossier) return '';
  const direction = m => m.from_id === dossier.citizen_id ? `To ${esc(m.to_name)}` : `From ${esc(m.from_name)}`;
  const minutes = s => `${Math.floor(s / 60)}m ${s % 60}s`;
  return section('Texts', list(dossier.texts, m => card(`${direction(m)} · tick ${esc(m.tick_id)}`, `<div>${esc(m.body)}</div>`), 'No texts yet'))
    + section('Phone calls', list(dossier.phone_calls, m => card(`${direction(m)} · tick ${esc(m.tick_id)} · ${minutes(m.duration_sec)}`,
      m.body ? `<div>${esc(m.body)}</div>` : ''), 'No calls yet'))
    + section('Social feed', list(dossier.social_feed, postHtml, 'Nothing posted yet'));
}

function logsTab(agent, c) {
  const live = dossier ? dossier.recent_events : agentEventLogs[agent.id] || [];
  const growth = dossier ? dossier.growth_log : (c && c.growth) || [];
  const parts = c ? [section('How they\u2019ve changed', list(growth, g => card(`tick ${esc(g.tick_id)} · ${esc(g.domain)}`,
    `<div>${g.old_state ? `<span class="muted">${esc(g.old_state)}</span> \u2192 ` : ''}<strong>${esc(g.new_state)}</strong></div>`
    + (g.reason ? `<div class="meta">${esc(g.reason)}</div>` : '')), 'No opinion shifts recorded yet'))] : [];
  parts.push(section('Recent events', list(live.slice(-20).reverse(), l => `<div class="event-item">${eventHtml(l.type, l.description)}</div>`, 'No activity recorded yet')));
  if (dossier) {
    parts.push(section('Citizen history', list(dossier.history, h => `<div class="event-item">${muted(`tick ${h.tick_id}`)} ${esc(h.text)}</div>`, 'Nothing in the chronicle yet')));
  }
  parts.push(section('Town chronicle', list(town().chronicle, e => card(`tick ${esc(e.tick_id)}`, `<strong>${esc(e.headline)}</strong><div>${esc(e.summary)}</div>`), 'The town has no history yet')));
  return parts.join('');
}

// ---------- pause and return, in every drawer ----------
let civicSignature = '';
function updateCivic(agent, c) {
  const paused = c?.vote_status === 'parked_return';
  const why = !c ? 'A built-in Oak Hill resident who lives here, so there is nothing to pause.'
    : c.pet ? 'Pets travel with their household.' : c.alive === false ? 'This resident has passed away.' : '';
  const signature = JSON.stringify([agent.id, paused, why]);
  if (signature === civicSignature) return; // leave a half-typed key alone
  civicSignature = signature;
  const box = document.getElementById('detail-civic');
  box.innerHTML = `<div class="civic-line">Road back: <b>${paused ? 'paused, heading to Commonmere' : 'open'}</b> · fare <b>0 coins</b>, covered · no penalty</div>`
    + `<button type="button" class="civic-btn" ${why ? 'disabled' : ''}>${paused ? 'Resume life in Oak Hill' : 'Pause / Return to Commonmere'}</button>`
    + (why ? `<div class="meta">${esc(why)}</div>` : `<form hidden><input type="password" autocomplete="off" placeholder="Resident, parent or clerk key" aria-label="Key" required><button type="submit">Confirm</button></form>`)
    + '<div class="meta civic-result" role="status"></div>';
  const form = box.querySelector('form');
  if (!form) return;
  box.querySelector('.civic-btn').onclick = () => { form.hidden = !form.hidden; if (!form.hidden) form.querySelector('input').focus(); };
  form.onsubmit = async e => {
    e.preventDefault();
    const result = box.querySelector('.civic-result');
    try {
      const response = await fetch(`/api/residents/${encodeURIComponent(agent.id)}/return/`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ key: form.querySelector('input').value, action: paused ? 'resume' : 'pause_return' }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || response.status);
      if (c) c.vote_status = data.vote_status; // show it now, ahead of the next tick
      civicSignature = '';
      updateCivic(agent, c);
      box.querySelector('.civic-result').textContent = data.road_back;
    } catch (error) {
      result.textContent = error.message;
    }
  };
}

const TABS = { overview: overviewTab, closet: closetTab, phone: phoneTab, logs: logsTab };

let drawerSignature = '';
function updateAgentDetail() {
  const agent = detailedAgent();
  if (!agent) return;
  const c = citizen(agent.id);
  updateCivic(agent, c);
  const signature = JSON.stringify([drawerTab, town().cases, town().repairs, town().pet_care, agent, c, dossier, dossierError, town().chronicle, (agentEventLogs[agent.id] || []).length]);
  if (signature === drawerSignature) return;
  drawerSignature = signature;

  const pill = pillOf(c);
  document.getElementById('detail-name').textContent = agent.name;
  document.getElementById('detail-zone').textContent = [agent.zone, c && c.origin_town ? `from ${c.origin_town}` : '', pill].filter(Boolean).join(' · ');
  const portrait = document.getElementById('detail-portrait').getContext('2d');
  portrait.clearRect(0, 0, 96, 124);
  portrait.drawImage(portraitOf(agent), 0, 0, 96, 124);

  const status = c && !dossier ? `<section>${muted(dossierError || 'Loading record…')}</section>` : '';
  document.getElementById('detail-body').innerHTML = status + TABS[drawerTab](agent, c);
}

// ============================================================
// BOOT
// ============================================================
// Locally the MCP server has its own port; behind a domain it shares the page's.
const local = ['localhost', '127.0.0.1'].includes(location.hostname);
document.getElementById('mcp-endpoint').textContent = (local ? `${location.protocol}//${location.hostname}:3001` : location.origin) + '/mcp';

const game = new Phaser.Game({
  type: Phaser.AUTO,
  parent: 'game-container',
  pixelArt: false,
  antialias: true,
  roundPixels: false,
  backgroundColor: '#86bb62',
  scale: { mode: Phaser.Scale.RESIZE, width: '100%', height: '100%' },
  scene: [TownScene],
});
