// Gold ring production line: discrete simulation drawn on a canvas.
(() => {
  // ---------- constants ----------
  const LANES = [
    { key: "band",  name: "Band",  defect: 5,  escape: "porosity in band" },
    { key: "head",  name: "Head",  defect: 7,  escape: "weak solder on head" },
    { key: "stone", name: "Stone", defect: 10, escape: "loose stone" },
    { key: "box",   name: "Box",   defect: 4,  escape: "damaged box" },   // used at packaging
  ];
  const RING_LANES = 3;       // band, head and stone go into the ring; the box is used at packaging
  const CYCLE = 1.0;          // s per part per lane (max 1 part/s)
  const TRAVEL = 2.5;         // s on a lane conveyor
  const SPACING = 0.14;       // min gap between parts on a conveyor (fraction)
  const BUFFER = 5;           // places per buffer
  const ASSEMBLE = 2.0;       // s to solder head + set stone (bottleneck)
  const MOVE = 1.0;           // s between stations
  const INSPECT = 1.0, PACK = 1.0;
  const QC_DETECT = 0.95;     // QC gate catches 95 % of defects
  const SCRATCH = 0.02;       // polish scratch found at final inspection
  const FAULTS = ["Furnace over-temperature", "Head lane jam", "Polisher emergency stop", "Stone feeder empty"];

  // ---------- DOM ----------
  const $ = id => document.getElementById(id);
  const canvas = $("line"), ctx = canvas.getContext("2d");
  const W = 1000, H = 400;

  // ---------- state ----------
  let S;
  function fresh() {
    const target = clampInt($("target").value, 1, 500, 30);
    return {
      mode: "standby",           // standby | running | stopped | fault | complete
      time: 0, runTime: 0, faultTime: 0,
      temp: 22, target, finalFault: 0,
      lanes: LANES.map((l, i) => ({
        ...l, defect: clampInt($("def-" + l.key).value, 0, 100, l.defect) / 100,
        timer: 0, items: [], buffer: [], made: 0, rejected: 0, blocked: false, flash: 0, idx: i,
      })),
      asm: { busy: false, t: 0, ring: null },
      rings: [],                 // rings between assembly and packing
      built: 0, rejected: 0, packed: 0, rejFlash: 0,
    };
  }
  const clampInt = (v, lo, hi, d) => { v = parseInt(v, 10); return Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : d; };

  // ---------- log ----------
  function log(msg, kind = "") {
    const t = Math.floor(S.time), mm = String(Math.floor(t / 60)).padStart(2, "0"), ss = String(t % 60).padStart(2, "0");
    const li = document.createElement("li");
    li.className = kind;
    li.innerHTML = `<span>${mm}:${ss}</span>${msg}`;
    const ul = $("log"); ul.prepend(li);
    while (ul.children.length > 60) ul.lastChild.remove();
  }

  // ---------- controls ----------
  function setMode(m) { S.mode = m; renderStatus(); }
  $("start").onclick = () => {
    if (S.mode === "fault") { log("Clear the fault before starting.", "bad"); return; }
    if (S.mode === "complete") { log("Batch is complete. Select Reset & apply for a new batch.", "warn"); return; }
    if (S.mode !== "running") { setMode("running"); log("Line started."); }
  };
  $("stop").onclick = () => { if (S.mode === "running") { setMode("stopped"); log("Line stopped by operator.", "warn"); } };
  $("fault").onclick = () => {
    if (S.mode === "fault" || S.mode === "complete") return;
    const f = FAULTS[Math.floor(Math.random() * FAULTS.length)];
    setMode("fault"); log(`FAULT: ${f}. Line halted.`, "bad");
  };
  $("clear").onclick = () => { if (S.mode === "fault") { setMode("stopped"); log("Fault cleared. Press Start to resume."); } };
  $("reset").onclick = () => { S = fresh(); $("log").innerHTML = ""; log(`Reset. Target ${S.target} rings · defects Band ${pct(S.lanes[0].defect)}, Head ${pct(S.lanes[1].defect)}, Stone ${pct(S.lanes[2].defect)}, Box ${pct(S.lanes[3].defect)}.`); renderStatus(); };
  const pct = x => Math.round(x * 100) + "%";

  // ---------- simulation step ----------
  function step(dt) {
    S.time += dt;
    const running = S.mode === "running";
    if (S.mode === "fault") S.faultTime += dt;
    if (running) S.runTime += dt;

    // furnace temperature
    const goal = running ? 1080 : (S.mode === "fault" ? 300 : 22);
    S.temp += (goal - S.temp) * Math.min(1, dt * (running ? 0.35 : 0.08));

    S.lanes.forEach(l => { l.flash = Math.max(0, l.flash - dt); });
    S.rejFlash = Math.max(0, S.rejFlash - dt);
    if (!running) return;

    // lanes
    for (const l of S.lanes) {
      // move parts, keeping gaps; front part stops at the QC gate
      for (let k = 0; k < l.items.length; k++) {
        const it = l.items[k];
        const limit = k === 0 ? 1 : l.items[k - 1].p - SPACING;
        it.p = Math.min(limit, it.p + dt / TRAVEL);
      }
      // QC gate
      l.blocked = false;
      while (l.items.length && l.items[0].p >= 1) {
        const it = l.items[0];
        if (it.defect && Math.random() < QC_DETECT) {
          l.items.shift(); l.rejected++; l.flash = 0.4;
        } else if (l.buffer.length < BUFFER) {
          l.items.shift(); l.buffer.push(it);
        } else { l.blocked = true; break; }
      }
      // make a new part if there is room at the start of the conveyor
      l.timer += dt;
      const room = !l.items.length || l.items[l.items.length - 1].p > SPACING;
      if (l.timer >= CYCLE && room) {
        l.timer = 0; l.made++;
        l.items.push({ p: 0, defect: Math.random() < l.defect });
      } else if (l.timer >= CYCLE) l.timer = CYCLE;
    }

    // assembly
    const A = S.asm;
    if (A.busy) {
      A.t += dt;
      if (A.t >= ASSEMBLE) {
        A.busy = false; S.built++;
        S.rings.push({ stage: "toInspect", t: 0, escape: A.ring.escape });
      }
    } else if (S.lanes.slice(0, RING_LANES).every(l => l.buffer.length)) {
      const parts = S.lanes.slice(0, RING_LANES).map(l => l.buffer.shift());
      const bad = parts.map((p, i) => p.defect ? S.lanes[i].escape : null).find(Boolean);
      A.busy = true; A.t = 0; A.ring = { escape: bad || null };
    }

    // rings downstream
    for (const r of S.rings) {
      r.t += dt;
      if (r.stage === "toInspect" && r.t >= MOVE) { r.stage = "inspect"; r.t = 0; }
      else if (r.stage === "inspect" && r.t >= INSPECT) {
        let reason = r.escape;
        if (!reason && Math.random() < SCRATCH) reason = "polish scratch";
        if (reason) { r.stage = "done"; S.rejected++; S.rejFlash = 0.6; log(`Ring #${S.built} rejected at inspection: ${reason}.`, "bad"); }
        else { r.stage = "toPack"; r.t = 0; }
      }
      else if (r.stage === "toPack" && r.t >= MOVE) {
        // packaging needs a ring box from the box lane
        const boxLane = S.lanes[RING_LANES];
        if (!boxLane.buffer.length) { r.t = MOVE; continue; }   // wait for a box
        const box = boxLane.buffer.shift();
        if (box.defect) { boxLane.rejected++; boxLane.flash = 0.4; log("Box rejected at packaging: damaged box, replaced.", "bad"); r.t = MOVE; continue; }
        r.stage = "pack"; r.t = 0;
      }
      else if (r.stage === "pack" && r.t >= PACK) {
        r.stage = "done"; S.packed++;
        if (S.packed % 10 === 0 && S.packed < S.target) log(`${S.packed} rings packed.`, "ok");
        if (S.packed >= S.target) { setMode("complete"); log(`Batch complete: ${S.packed} good rings packed.`, "ok"); }
      }
    }
    S.rings = S.rings.filter(r => r.stage !== "done");

    // blocked-feed warnings: short waits are normal (assembly is the bottleneck),
    // so only warn when a lane stays blocked for 6 s.
    for (const l of S.lanes) {
      l.blockedFor = l.blocked ? (l.blockedFor || 0) + dt : 0;
      if (l.blockedFor >= 6 && !l.warned) {
        const starved = S.lanes.filter(o => !o.buffer.length).map(o => o.name);
        log(`${l.name} lane blocked: buffer full${starved.length ? `, assembly waiting for ${starved.join(" + ")}` : ""}.`, "warn");
        l.warned = true;
      }
      if (!l.blocked) l.warned = false;
    }
  }

  // ---------- KPIs ----------
  function kpis() {
    const planned = S.runTime + S.faultTime;
    const avail = planned ? S.runTime / planned : 0;
    const ideal = S.runTime / ASSEMBLE;
    const perf = ideal >= 1 ? Math.min(1, S.built / ideal) : 0;
    const inspected = S.packed + S.rejected + S.rings.filter(r => r.stage === "toPack" || r.stage === "pack").length;
    const good = inspected - S.rejected;
    const qual = inspected ? good / inspected : 0;
    return { avail, perf, qual, oee: avail * perf * qual };
  }

  // ---------- drawing ----------
  const C = {
    belt: "#26324d", beltLine: "#33415f", text: "#c9d3e6", dim: "#7f8ca8",
    gold: "#e7c25a", goldDark: "#b8860b", stone: "#cfe6ff", bad: "#ff6b5a", ok: "#58d39a",
  };
  const laneY = [70, 150, 230, 310];
  const X0 = 110, X1 = 440, GATE = 455, BUF0 = 490, MAINY = 170;
  const ASMX = 700, INSX = 815, PACKX = 930;

  function part(kind, x, y, defect) {
    ctx.save();
    if (kind === "band") {
      ctx.strokeStyle = defect ? "#a07c3a" : C.gold; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.arc(x, y, 8, 0, Math.PI * 2); ctx.stroke();
    } else if (kind === "head") {
      ctx.fillStyle = defect ? "#a07c3a" : C.gold;
      ctx.beginPath(); ctx.moveTo(x - 9, y - 4); ctx.lineTo(x + 9, y - 4); ctx.lineTo(x + 5, y + 5); ctx.lineTo(x - 5, y + 5); ctx.closePath(); ctx.fill();
      ctx.fillRect(x - 9, y - 9, 2, 5); ctx.fillRect(x + 7, y - 9, 2, 5);
    } else if (kind === "stone") {
      ctx.fillStyle = defect ? "#8aa0b8" : C.stone;
      ctx.beginPath(); ctx.moveTo(x - 8, y - 3); ctx.lineTo(x - 4, y - 8); ctx.lineTo(x + 4, y - 8); ctx.lineTo(x + 8, y - 3); ctx.lineTo(x, y + 8); ctx.closePath(); ctx.fill();
    } else if (kind === "box") {
      // velvet ring box: dark red body with a gold lid line
      ctx.fillStyle = defect ? "#5a3a3a" : "#a8324a";
      ctx.fillRect(x - 8, y - 6, 16, 13);
      ctx.fillStyle = C.gold; ctx.fillRect(x - 8, y - 2, 16, 2);
    } else if (kind === "ring") {
      ctx.strokeStyle = C.gold; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.arc(x, y + 3, 9, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = C.stone;
      ctx.beginPath(); ctx.moveTo(x - 6, y - 8); ctx.lineTo(x + 6, y - 8); ctx.lineTo(x, y - 1); ctx.closePath(); ctx.fill();
    }
    ctx.restore();
  }

  function belt(x1, x2, y, moving) {
    ctx.fillStyle = C.belt; roundRect(x1, y + 10, x2 - x1, 10, 5); ctx.fill();
    ctx.strokeStyle = C.beltLine; ctx.lineWidth = 2;
    const off = moving ? (S.time * 40) % 20 : 0;
    for (let x = x1 + 6 + off; x < x2 - 4; x += 20) { ctx.beginPath(); ctx.moveTo(x, y + 12); ctx.lineTo(x, y + 18); ctx.stroke(); }
  }
  function roundRect(x, y, w, h, r) { ctx.beginPath(); ctx.roundRect ? ctx.roundRect(x, y, w, h, r) : ctx.rect(x, y, w, h); }
  function label(t, x, y, color = C.text, align = "center", size = 13) {
    ctx.fillStyle = color; ctx.font = `600 ${size}px Consolas, monospace`; ctx.textAlign = align; ctx.textBaseline = "middle"; ctx.fillText(t, x, y);
  }
  function station(x, name, active, progress, color = C.gold) {
    ctx.strokeStyle = active ? color : "#3f4d6e"; ctx.lineWidth = 2;
    roundRect(x - 34, MAINY - 46, 68, 56, 8); ctx.stroke();
    ctx.fillStyle = "#1b2640"; ctx.fill();
    if (active) { ctx.fillStyle = color; ctx.fillRect(x - 30, MAINY + 4, 60 * Math.min(1, progress), 3); }
    label(name, x, MAINY - 62, C.dim, "center", 12);
  }

  function draw() {
    const moving = S.mode === "running";
    ctx.clearRect(0, 0, W, H);
    label("LANE", 30, 30, C.dim, "left", 11);
    label("QC", GATE, 30, C.dim, "center", 11);
    label("BUFFER", BUF0 + 50, 30, C.dim, "center", 11);

    S.lanes.forEach((l, i) => {
      const y = laneY[i];
      label(l.name, 30, y + 14, C.text, "left", 14);
      belt(X0, X1 + 10, y, moving && !l.blocked);
      // gate
      ctx.fillStyle = l.flash > 0 ? C.bad : ((l.blockedFor || 0) >= 6 ? "#e0a03a" : "#3f4d6e");
      ctx.fillRect(GATE - 2, y - 8, 4, 30);
      // parts on belt
      l.items.forEach(it => part(l.key, X0 + 10 + it.p * (X1 - X0 - 10), y, it.defect));
      // buffer slots
      for (let s = 0; s < BUFFER; s++) {
        const bx = BUF0 + s * 22;
        ctx.strokeStyle = "#3f4d6e"; ctx.lineWidth = 1.5; roundRect(bx - 9, y + 2, 18, 22, 4); ctx.stroke();
        if (l.buffer[s]) part(l.key, bx, y + 13, false);
      }
      label(`${l.buffer.length}/${BUFFER}`, BUF0 + 5 * 22 + 6, y + 13, l.buffer.length === BUFFER ? "#e0a03a" : C.dim, "left", 12);
      // feeder line to assembly
      ctx.strokeStyle = "#33415f"; ctx.lineWidth = 2; ctx.setLineDash([4, 4]);
      const toX = i < RING_LANES ? ASMX - 40 : PACKX;     // the box goes to packaging
      const toY = i < RING_LANES ? MAINY - 18 : MAINY + 30;
      ctx.beginPath(); ctx.moveTo(BUF0 + 5 * 22 + 40, y + 13); ctx.lineTo(toX, toY); ctx.stroke(); ctx.setLineDash([]);
    });

    // main line
    belt(ASMX - 40, PACKX + 50, MAINY + 14, moving);
    const A = S.asm;
    station(ASMX, "ASSEMBLY", A.busy, A.t / ASSEMBLE);
    const insp = S.rings.find(r => r.stage === "inspect");
    station(INSX, "INSPECTION", !!insp, insp ? insp.t / INSPECT : 0, "#8fb8ff");
    const pk = S.rings.find(r => r.stage === "pack");
    station(PACKX, "POLISH + PACK", !!pk, pk ? pk.t / PACK : 0, C.ok);

    if (A.busy) part("ring", ASMX, MAINY - 18);
    for (const r of S.rings) {
      let x = null;
      if (r.stage === "toInspect") x = ASMX + (INSX - ASMX) * (r.t / MOVE);
      if (r.stage === "inspect") x = INSX;
      if (r.stage === "toPack") x = INSX + (PACKX - INSX) * (r.t / MOVE);
      if (r.stage === "pack") x = PACKX;
      if (x !== null) part("ring", x, MAINY - 18);
    }

    // reject bin and packed count
    ctx.strokeStyle = S.rejFlash > 0 ? C.bad : "#e0a03a"; ctx.lineWidth = 2;
    roundRect(INSX - 40, 288, 80, 34, 6); ctx.stroke();
    label("REJECT BIN", INSX, 274, C.dim, "center", 11);
    label(String(S.rejected), INSX, 305, S.rejFlash > 0 ? C.bad : C.text, "center", 15);
    ctx.strokeStyle = C.ok; roundRect(PACKX - 40, 288, 80, 34, 6); ctx.stroke();
    label("PACKED", PACKX, 274, C.dim, "center", 11);
    label(`${S.packed}/${S.target}`, PACKX, 305, C.ok, "center", 15);

    // furnace
    label(`FURNACE ${Math.round(S.temp)} °C`, ASMX, 305, S.temp > 900 ? C.gold : C.dim, "center", 12);
  }

  // ---------- DOM updates ----------
  const STATUS = {
    standby: ["Standby", "#7f8ca8"], running: ["Running", "#58d39a"], stopped: ["Stopped", "#e0a03a"],
    fault: ["Fault", "#ff6b5a"], complete: ["Batch complete", "#e7c25a"],
  };
  function renderStatus() {
    const [t, c] = STATUS[S.mode];
    $("status").textContent = t; $("status").style.color = c; $("status-dot").style.background = c;
  }
  function renderStats() {
    const k = kpis();
    const made = S.lanes.reduce((a, l) => a + l.made, 0);
    const rej = S.lanes.reduce((a, l) => a + l.rejected, 0) + S.rejected;
    $("k-made").textContent = made;
    $("k-rej").textContent = rej;
    $("k-built").textContent = S.built;
    $("k-avail").textContent = (k.avail * 100).toFixed(1) + "%";
    $("k-perf").textContent = (k.perf * 100).toFixed(1) + "%";
    $("k-qual").textContent = (k.qual * 100).toFixed(1) + "%";
    $("k-oee").textContent = (k.oee * 100).toFixed(1) + "%";
    $("progress-text").textContent = `${S.packed} / ${S.target} rings packed`;
    $("progress-bar").style.width = Math.min(100, (S.packed / S.target) * 100) + "%";
    $("temp").textContent = Math.round(S.temp) + " °C";
    S.lanes.forEach(l => {
      $("lane-" + l.key).textContent = `${l.made} made · ${l.rejected} QC rejects${(l.blockedFor || 0) >= 6 ? " · BLOCKED" : ""}`;
    });
  }

  // ---------- canvas sizing (sharp on HiDPI) ----------
  function fit() {
    const dpr = window.devicePixelRatio || 1;
    canvas.width = W * dpr; canvas.height = H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  window.addEventListener("resize", fit);

  // ---------- loop ----------
  let last = performance.now();
  function frame(now) {
    let dt = Math.min(0.1, (now - last) / 1000); last = now;
    dt *= Number($("speed").value);
    // sub-step for accuracy at high speed
    const n = Math.ceil(dt / 0.05);
    for (let i = 0; i < n; i++) step(dt / n);
    draw(); renderStats();
    requestAnimationFrame(frame);
  }

  S = fresh(); fit(); renderStatus();
  log("Ready for production. Press Start.");
  requestAnimationFrame(frame);
})();
