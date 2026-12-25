/* Shared headset kit for the quest/ games: session, rig, hands, laser menu, messages, comfort shading and fades.
   Space: rig (moved by the game) > base (recentring) > headset and controllers. All poses handed out are in rig space, facing -z. */
export function makeKit(T, renderer, scene, opt = {}) {
  const eye = opt.eye ?? 1.62, style = Object.assign({ ink: '#fff8ea', deep: '#10202f', hot: '#e8412b', font: 'system-ui', big: 'system-ui' }, opt.style);
  const V = (x = 0, y = 0, z = 0) => new T.Vector3(x, y, z), clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const rig = new T.Group(), base = new T.Group(), cam = new T.PerspectiveCamera(70, 1, opt.near ?? .1, opt.far ?? 9000);
  rig.add(base); base.add(cam); rig.visible = false; scene.add(rig);
  const hand = () => ({ ok: false, pos: V(), aim: V(), dir: V(0, 0, -1), trigger: 0, squeeze: 0, x: 0, y: 0, down: [], hit: [], pad: null });
  const K = { on: false, rig, base, cam, hands: { left: hand(), right: hand() }, head: V(0, eye, 0), headDir: V(0, 0, -1), session: null, supported: false, shadeOn: true };
  let settle = 0, ended = null, loop = null;

  /* ---- session ---- */
  K.check = async () => { try { K.supported = !!navigator.xr && await navigator.xr.isSessionSupported('immersive-vr') } catch (e) { K.supported = false } return K.supported };
  K.enter = async (onFrame, onEnd) => {
    const s = await navigator.xr.requestSession('immersive-vr', { optionalFeatures: ['local-floor'] });
    loop = onFrame; ended = onEnd; K.ready = false; renderer.xr.enabled = true; renderer.xr.setReferenceSpaceType('local-floor');
    if (opt.scale) renderer.xr.setFramebufferScaleFactor(opt.scale);
    let last = 0;
    renderer.setAnimationLoop((t, f) => { if (!f || !K.on) return; const dt = clamp((t - last) / 1000, .001, .05); last = t; read(f, dt); loop(dt); });
    s.addEventListener('end', () => { K.on = false; rig.visible = false; K.session = null; setTimeout(() => { renderer.setAnimationLoop(null); renderer.xr.enabled = false; ended?.() }, 0) });
    s.addEventListener('visibilitychange', () => { if (s.visibilityState !== 'visible') K.onHide?.() });
    try { await renderer.xr.setSession(s) } catch (e) { try { await s.end() } catch (_) { } throw e }
    renderer.xr.setFoveation(1);
    try { const r = s.supportedFrameRates; if (r && [...r].includes(72)) await s.updateTargetFrameRate(72) } catch (e) { }
    renderer.xr.getReferenceSpace()?.addEventListener?.('reset', () => settle = .15);
    K.session = s; settle = .4; rig.visible = true; K.on = true;
  };
  K.exit = () => K.session?.end();

  /* ---- poses ---- */
  const q = new T.Quaternion(), e = new T.Euler(0, 0, 0, 'YXZ'), raw = V(), rawQ = new T.Quaternion();
  /* put the rider's eyes at the game's eye height, over the origin; yaw only when asked, so a glance never turns the game */
  K.recenter = yaw => { if (yaw) base.rotation.set(0, -e.setFromQuaternion(rawQ).y, 0); base.updateMatrix(); base.position.copy(raw).applyQuaternion(base.quaternion).negate(); base.position.y += eye; base.updateMatrix(); K.head.set(0, eye, 0) };
  function read(f, dt) {
    const ref = renderer.xr.getReferenceSpace(), vp = f.getViewerPose(ref); if (!vp) return;
    const p = vp.transform.position, o = vp.transform.orientation; raw.set(p.x, p.y, p.z); rawQ.set(o.x, o.y, o.z, o.w);
    if (settle > 0 && (settle -= dt) <= 0 || !K.ready) { K.recenter(true); K.ready = true }
    K.head.copy(raw).applyMatrix4(base.matrix); K.headDir.set(0, 0, -1).applyQuaternion(rawQ).applyQuaternion(base.quaternion);
    for (const n of ['left', 'right']) K.hands[n].ok = false;
    for (const s of K.session.inputSources) {
      const h = K.hands[s.handedness]; if (!h) continue; const g = s.gripSpace && f.getPose(s.gripSpace, ref), a = f.getPose(s.targetRaySpace, ref);
      if (a) { h.ok = true; h.aim.copy(a.transform.position).applyMatrix4(base.matrix); q.copy(a.transform.orientation); h.dir.set(0, 0, -1).applyQuaternion(q).applyQuaternion(base.quaternion); h.pos.copy(h.aim) }
      if (g) h.pos.copy(g.transform.position).applyMatrix4(base.matrix);
      const pad = h.pad = s.gamepad; if (!pad) continue; const b = i => pad.buttons[i];
      h.trigger = b(0)?.value || 0; h.squeeze = b(1)?.value || 0; const dead = v => Math.abs(v || 0) < .16 ? 0 : v; h.x = dead(pad.axes[2] ?? pad.axes[0]); h.y = dead(pad.axes[3] ?? pad.axes[1]);
      for (let i = 0; i < 6; i++) { const d = i < 2 ? (b(i)?.value || 0) > .6 : !!b(i)?.pressed; h.hit[i] = d && !h.down[i]; h.down[i] = d }
    }
    for (const n of ['left', 'right']) if (!K.hands[n].ok) { const h = K.hands[n]; h.trigger = h.squeeze = h.x = h.y = 0; h.hit.fill(false); h.down.fill(false) }
    menuTick(); toastTick(dt); shadeTick(dt);
  }
  /* 0 trigger, 1 grip, 3 stick click, 4 A or X, 5 B or Y */
  K.hit = i => K.hands.left.hit[i] || K.hands.right.hit[i];
  K.stick = () => { const l = K.hands.left, r = K.hands.right; return { x: Math.abs(l.x) > Math.abs(r.x) ? l.x : r.x, y: Math.abs(l.y) > Math.abs(r.y) ? l.y : r.y } };
  K.haptic = (amp, ms, side) => { for (const n of side ? [side] : ['left', 'right']) { const a = K.hands[n].pad?.hapticActuators?.[0]; try { a?.pulse?.(clamp(amp, 0, 1), ms)?.catch?.(() => { }) } catch (x) { } } };

  /* ---- canvas cards ---- */
  K.card = (w, h, wide, tall, o = {}) => {
    const c = document.createElement('canvas'); c.width = w; c.height = h; const x = c.getContext('2d'), t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4;
    const m = new T.Mesh(new T.PlaneGeometry(wide, tall), new T.MeshBasicMaterial({ map: t, transparent: true, depthTest: o.over ? false : true, depthWrite: false, toneMapped: false, fog: false })); m.renderOrder = o.over ? 990 : 5; m.frustumCulled = false;
    return { m, x, w, h, draw(fn) { x.clearRect(0, 0, w, h); fn(x, w, h); t.needsUpdate = true } };
  };
  const round = (x, a, b, w, h, r) => { x.beginPath(); x.roundRect(a, b, w, h, r); };
  const wrap = (x, s, w) => { const out = []; let l = ''; for (const k of s.split(' ')) { const n = l ? l + ' ' + k : k; if (l && x.measureText(n).width > w) { out.push(l); l = k } else l = n } if (l) out.push(l); return out };

  /* ---- menu board, worked with a laser from either hand ---- */
  const board = K.card(1024, 840, 1.9, 1.56, { over: true }); board.m.position.set(0, eye - .02, -2.1); board.m.visible = false; rig.add(board.m);
  const lasers = ['left', 'right'].map(() => { const g = new T.CylinderGeometry(.0025, .0025, 1, 6); g.rotateX(Math.PI / 2); g.translate(0, 0, -.5); const m = new T.Mesh(g, new T.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: .75, depthTest: false, fog: false, toneMapped: false })), d = new T.Mesh(new T.CircleGeometry(.014, 20), m.material); m.renderOrder = 991; d.renderOrder = 992; m.frustumCulled = d.frustumCulled = false; rig.add(m, d); m.visible = d.visible = false; return { m, d } });
  let menu = null, sig = '', spots = [], hover = null;
  /* {title, lines:[], rows:[[{id,label,main}]], pick(id)} or null to hide */
  K.menu = m => { menu = m; if (!m) { board.m.visible = false; lasers.forEach(l => l.m.visible = l.d.visible = false); hover = null; sig = ''; return } board.m.visible = true; paint() };
  function paint() {
    const s = JSON.stringify([menu.title, menu.lines, menu.rows, hover]); if (s === sig) return; sig = s;
    board.draw((x, w, h) => {
      x.fillStyle = style.deep; x.globalAlpha = .9; round(x, 4, 4, w - 8, h - 8, 28); x.fill(); x.globalAlpha = 1; x.fillStyle = style.ink; x.textBaseline = 'alphabetic'; x.textAlign = 'left';
      let y = 128, size = 124; x.font = `800 ${size}px ${style.big}`; while (x.measureText(menu.title).width > w - 104 && size > 50) x.font = `800 ${size -= 6}px ${style.big}`; x.fillText(menu.title, 52, y); y += 58;
      x.font = `600 32px ${style.font}`; for (const l of menu.lines) if (l) { for (const k of wrap(x, l, w - 104)) { x.fillText(k, 52, y); y += 41 } y += 7 }
      spots = []; const bh = 82, gap = 14; let by = h - 44 - menu.rows.length * (bh + gap) + gap;
      for (const row of menu.rows) { const tot = row.reduce((a, b) => a + (b.w || 1), 0), free = w - 104 - gap * (row.length - 1); let bx = 52;
        for (const b of row) { const bw = free * (b.w || 1) / tot, hot = hover === b.id; if (b.id) { x.fillStyle = b.main ? style.hot : style.ink; x.globalAlpha = b.main ? 1 : hot ? .34 : .16; round(x, bx, by, bw, bh, 14); x.fill(); x.globalAlpha = 1; if (hot) { x.lineWidth = 5; x.strokeStyle = style.ink; x.stroke() } spots.push([b.id, bx, by, bw, bh]) }
          x.fillStyle = b.main ? style.mainInk || style.ink : style.ink; x.textAlign = 'center'; x.font = `${b.main ? 700 : 600} ${b.main ? 40 : 31}px ${style.font}`; x.fillText(b.label, bx + bw / 2, by + bh / 2 + (b.main ? 14 : 11), bw - 20); x.textAlign = 'left'; bx += bw + gap }
        by += bh + gap }
    });
  }
  const at = V();
  function menuTick() {
    if (!menu) return; let h2 = null, pick = null;
    ['left', 'right'].forEach((n, i) => { const h = K.hands[n], L = lasers[i], z = board.m.position.z; let hit = null, len = 1.2; const show = h.ok; L.m.visible = show; L.d.visible = false; if (!show) return;
      if (h.dir.z < -.05) { const t = (z - h.aim.z) / h.dir.z; at.copy(h.aim).addScaledVector(h.dir, t); const u = ((at.x - board.m.position.x) / 1.9 + .5) * 1024, v = (.5 - (at.y - board.m.position.y) / 1.56) * 840;
        if (t > 0 && u > 0 && u < 1024 && v > 0 && v < 840) { len = t; L.d.visible = true; L.d.position.copy(at); L.d.position.z += .004; for (const [id, a, b, w, k] of spots) if (u >= a && u <= a + w && v >= b && v <= b + k) hit = id } }
      L.m.position.copy(h.aim); L.m.scale.z = len; L.m.quaternion.setFromUnitVectors(V(0, 0, -1), h.dir);
      if (hit) { h2 = hit; if (h.hit[0]) { pick = hit; h.hit[0] = false } } });
    if (h2 !== hover) { if (h2) K.haptic(.15, 12); hover = h2 } paint(); if (pick) { K.haptic(.5, 30); menu.pick(pick) }
  }
  K.repaint = () => { sig = ''; noteS = '' };
  K.inMenu = () => !!menu;

  /* ---- short messages that float ahead ---- */
  const note = K.card(1024, 200, 1.7, .332, { over: true }); note.m.position.set(0, eye + .42, -2.6); note.m.renderOrder = 1001; note.m.visible = false; rig.add(note.m); let noteT = 0, noteS = '';
  K.say = (s, t = 1.3) => { noteT = t; note.m.visible = true; if (s === noteS) return; noteS = s; note.draw((x, w, h) => { x.textAlign = 'center'; x.lineJoin = 'round'; let z = 92; const f = () => x.font = `800 ${z}px ${style.big}`; f(); while (x.measureText(s).width > w - 60 && z > 34) { z -= 4; f() } x.lineWidth = 14; x.strokeStyle = 'rgba(8,18,28,.75)'; x.strokeText(s, w / 2, h / 2 + z * .33); x.fillStyle = style.ink; x.fillText(s, w / 2, h / 2 + z * .33) }) };
  const toastTick = dt => { if (noteT > 0) { noteT -= dt; note.m.material.opacity = clamp(noteT * 4, 0, 1); if (noteT <= 0) note.m.visible = false } };

  /* ---- comfort: the edges of the view darken with speed and turning; the same shell fades to black ---- */
  const sh = { k: { value: 0 }, f: { value: 0 } }; let wantK = 0, wantF = 0, rate = 6;
  const shell = new T.Mesh(new T.SphereGeometry(1, 40, 28), new T.ShaderMaterial({ side: T.BackSide, transparent: true, depthTest: false, depthWrite: false, fog: false, uniforms: sh,
    vertexShader: 'varying vec3 p;void main(){p=position;gl_Position=projectionMatrix*vec4(position,1.);}',
    fragmentShader: 'uniform float k,f;varying vec3 p;void main(){float a=acos(clamp(-normalize(p).z,-1.,1.));float r=mix(1.25,.50,k);gl_FragColor=vec4(.01,.02,.03,max(f,smoothstep(r-.16,r+.10,a)*step(.01,k)));}' }));
  shell.frustumCulled = false; shell.renderOrder = 1000; cam.add(shell);
  K.shade = v => wantK = K.shadeOn ? clamp(v, 0, 1) : 0;
  K.fade = (v, r = 6, now) => { wantF = v; rate = r; if (now) sh.f.value = v };
  const shadeTick = dt => { sh.k.value += (wantK - sh.k.value) * Math.min(1, dt * 5); const d = wantF - sh.f.value, m = rate * dt; sh.f.value += clamp(d, -m, m); shell.visible = sh.k.value > .012 || sh.f.value > .004 };

  /* ---- frame-time watch: calls lighter(n) when the headset cannot keep up ---- */
  let ft = 0, fn = 0, lv = 0; K.watch = (dt, lighter) => { ft += dt; if (++fn < 120) return; const a = ft / fn; ft = fn = 0; if (a > .0165 && lv < 3) lighter(++lv) };
  return K;
}
