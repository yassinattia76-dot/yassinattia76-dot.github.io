// Star Blaster: browser port of game.py (same five classes, same rules).
(() => {
  const canvas = document.getElementById("game");
  const ctx = canvas.getContext("2d");
  const WIDTH = 700, HEIGHT = 600, FPS = 60;

  const WHITE = "#ffffff", BLACK = "#0f0f19", RED = "#dc3c3c",
        BLUE = "#468cff", YELLOW = "#fadc46", GREEN = "#3cc864";

  const rand = (a, b) => a + Math.random() * (b - a);
  const randint = (a, b) => Math.floor(rand(a, b + 1));
  const hit = (a, b) => a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;

  // CLASS 1: Player
  class Player {
    constructor() {
      this.width = 40; this.height = 30;
      this.x = WIDTH / 2 - this.width / 2; this.y = HEIGHT - 60;
      this.speed = 6; this.lives = 3; this.score = 0;
    }
    move(keys) {
      if (keys.left && this.x > 0) this.x -= this.speed;
      if (keys.right && this.x < WIDTH - this.width) this.x += this.speed;
    }
    rect() { return { x: this.x, y: this.y, w: this.width, h: this.height }; }
    draw() {
      const r = this.rect();
      ctx.fillStyle = BLUE;
      ctx.beginPath();
      ctx.moveTo(r.x + r.w / 2, r.y);
      ctx.lineTo(r.x, r.y + r.h);
      ctx.lineTo(r.x + r.w, r.y + r.h);
      ctx.closePath(); ctx.fill();
    }
  }

  // CLASS 2: Bullet
  class Bullet {
    constructor(x, y) { this.x = x; this.y = y; this.width = 4; this.height = 12; this.speed = 8; this.alive = true; }
    update() { this.y -= this.speed; if (this.y < 0) this.alive = false; }
    rect() { return { x: this.x, y: this.y, w: this.width, h: this.height }; }
    draw() { ctx.fillStyle = YELLOW; ctx.fillRect(this.x, this.y, this.width, this.height); }
  }

  // CLASS 3: Enemy
  class Enemy {
    constructor(level = 1) {
      this.width = 35; this.height = 25;
      this.x = randint(0, WIDTH - this.width); this.y = -40;
      this.speed = rand(1.5, 2.5) + level * 0.2; this.alive = true;
    }
    update() { this.y += this.speed; if (this.y > HEIGHT) this.alive = false; }
    rect() { return { x: this.x, y: this.y, w: this.width, h: this.height }; }
    draw() { ctx.fillStyle = RED; ctx.fillRect(this.x, this.y, this.width, this.height); }
  }

  // CLASS 4: PowerUp
  class PowerUp {
    constructor() {
      this.radius = 10;
      this.x = randint(this.radius, WIDTH - this.radius); this.y = -20;
      this.speed = 2; this.alive = true;
    }
    update() { this.y += this.speed; if (this.y > HEIGHT) this.alive = false; }
    rect() { return { x: this.x - this.radius, y: this.y - this.radius, w: this.radius * 2, h: this.radius * 2 }; }
    draw() { ctx.fillStyle = GREEN; ctx.beginPath(); ctx.arc(this.x, this.y, this.radius, 0, Math.PI * 2); ctx.fill(); }
    apply(player) { player.lives += 1; }
  }

  // CLASS 5: GameManager
  class GameManager {
    constructor() { this.best = Number(safeGet("starblaster-best") || 0); this.reset(); }
    reset() {
      this.player = new Player();
      this.bullets = []; this.enemies = []; this.powerups = [];
      this.enemyTimer = 0; this.powerupTimer = 0;
      this.level = 1; this.gameOver = false;
    }
    update(keys) {
      if (this.gameOver) return;
      this.player.move(keys);

      this.enemyTimer += 1;
      if (this.enemyTimer > Math.max(20, 60 - this.level * 3)) {
        this.enemies.push(new Enemy(this.level)); this.enemyTimer = 0;
      }
      this.powerupTimer += 1;
      if (this.powerupTimer > 400) { this.powerups.push(new PowerUp()); this.powerupTimer = 0; }

      this.bullets.forEach(b => b.update());
      this.enemies.forEach(e => e.update());
      this.powerups.forEach(p => p.update());
      this.checkCollisions();

      this.bullets = this.bullets.filter(b => b.alive);
      this.enemies = this.enemies.filter(e => e.alive);
      this.powerups = this.powerups.filter(p => p.alive);

      this.level = 1 + Math.floor(this.player.score / 100);
      if (this.player.lives <= 0) {
        this.gameOver = true;
        if (this.player.score > this.best) { this.best = this.player.score; safeSet("starblaster-best", this.best); }
      }
    }
    shoot() {
      if (!this.gameOver) this.bullets.push(new Bullet(this.player.x + this.player.width / 2 - 2, this.player.y));
    }
    checkCollisions() {
      const pr = this.player.rect();
      for (const b of this.bullets) for (const e of this.enemies) {
        if (b.alive && e.alive && hit(b.rect(), e.rect())) { b.alive = false; e.alive = false; this.player.score += 10; }
      }
      for (const e of this.enemies) if (e.alive && hit(e.rect(), pr)) { e.alive = false; this.player.lives -= 1; }
      for (const p of this.powerups) if (p.alive && hit(p.rect(), pr)) { p.alive = false; p.apply(this.player); }
    }
    draw() {
      ctx.fillStyle = BLACK; ctx.fillRect(0, 0, WIDTH, HEIGHT);
      if (!this.gameOver) this.player.draw();
      this.bullets.forEach(b => b.draw());
      this.enemies.forEach(e => e.draw());
      this.powerups.forEach(p => p.draw());

      ctx.fillStyle = WHITE; ctx.font = "24px Consolas, monospace"; ctx.textAlign = "left"; ctx.textBaseline = "top";
      ctx.fillText(`Score: ${this.player.score}`, 10, 10);
      ctx.fillText(`Lives: ${this.player.lives}`, 10, 40);
      ctx.fillText(`Level: ${this.level}`, 10, 70);
      ctx.textAlign = "right";
      ctx.fillText(`Best: ${this.best}`, WIDTH - 10, 10);

      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      if (this.gameOver) {
        ctx.fillStyle = RED; ctx.font = "bold 50px Consolas, monospace";
        ctx.fillText("GAME OVER", WIDTH / 2, HEIGHT / 2 - 20);
        ctx.fillStyle = WHITE; ctx.font = "24px Consolas, monospace";
        ctx.fillText("Press R to restart", WIDTH / 2, HEIGHT / 2 + 30);
      } else if (!started) {
        ctx.fillStyle = "rgba(15,15,25,.7)"; ctx.fillRect(0, HEIGHT / 2 - 60, WIDTH, 110);
        ctx.fillStyle = WHITE; ctx.font = "bold 34px Consolas, monospace";
        ctx.fillText("STAR BLASTER", WIDTH / 2, HEIGHT / 2 - 20);
        ctx.font = "20px Consolas, monospace";
        ctx.fillText("Click here, then press SPACE to start", WIDTH / 2, HEIGHT / 2 + 20);
      } else if (paused) {
        ctx.fillStyle = WHITE; ctx.font = "bold 34px Consolas, monospace";
        ctx.fillText("PAUSED", WIDTH / 2, HEIGHT / 2);
      }
    }
  }

  function safeGet(k) { try { return localStorage.getItem(k); } catch { return null; } }
  function safeSet(k, v) { try { localStorage.setItem(k, v); } catch { /* storage unavailable */ } }

  // ---------- input ----------
  const keys = { left: false, right: false };
  let started = false, paused = false;
  const game = new GameManager();

  function press(action) {
    if (action === "shoot") { if (!started) started = true; else if (!paused) game.shoot(); }
    if (action === "restart" && game.gameOver) game.reset();
    if (action === "pause" && started && !game.gameOver) paused = !paused;
  }

  canvas.addEventListener("keydown", e => {
    if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", " "].includes(e.key)) e.preventDefault();
    if (e.key === "ArrowLeft") keys.left = true;
    if (e.key === "ArrowRight") keys.right = true;
    if (e.key === " " && !e.repeat) press("shoot");
    if (e.key === "r" || e.key === "R") press("restart");
    if (e.key === "p" || e.key === "P" || e.key === "Escape") press("pause");
  });
  canvas.addEventListener("keyup", e => {
    if (e.key === "ArrowLeft") keys.left = false;
    if (e.key === "ArrowRight") keys.right = false;
  });
  canvas.addEventListener("blur", () => { keys.left = keys.right = false; if (started && !game.gameOver) paused = true; });
  canvas.addEventListener("pointerdown", () => canvas.focus());

  // on-screen buttons for touch screens
  document.querySelectorAll("[data-key]").forEach(btn => {
    const k = btn.dataset.key;
    const down = e => { e.preventDefault(); if (k === "left" || k === "right") keys[k] = true; else press(k); };
    const up = e => { e.preventDefault(); if (k === "left" || k === "right") keys[k] = false; };
    btn.addEventListener("pointerdown", down);
    btn.addEventListener("pointerup", up);
    btn.addEventListener("pointerleave", up);
  });

  // ---------- fixed 60 FPS loop ----------
  let last = performance.now(), acc = 0;
  const step = 1000 / FPS;
  function frame(now) {
    acc += Math.min(now - last, 250); last = now;
    while (acc >= step) { if (started && !paused) game.update(keys); acc -= step; }
    game.draw();
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();
