# Star Blaster

A simple 2D space shooter built with **Python** and **Pygame**.

No image files needed — everything is drawn with basic shapes
(rectangles, triangles, circles), so there's nothing extra to submit or
that can go missing.

---

## 1. Game Concept

You control a ship at the bottom of the screen. Enemy ships fall from the
top — shoot them before they reach you or crash into you. Green circles
are power-ups that give you an extra life. Your score increases as you
destroy enemies, and the game gets slightly harder (more enemies, faster)
as your score goes up. Lose all your lives and it's game over.

---

## 2. How to Run

### Requirements
- Python 3.8+
- Pygame: `pip install pygame`

### Run it
```bash
python game.py
```

### Controls
| Key          | Action        |
|--------------|---------------|
| LEFT / RIGHT  | Move the ship |
| SPACE          | Shoot         |
| R               | Restart after Game Over |
| ESC             | Quit          |

---

## 3. Custom Classes (5 total)

1. **`Player`** – The ship the user controls. Handles movement and stores
   lives/score.
2. **`Bullet`** – A projectile fired by the player. Moves upward until it
   leaves the screen.
3. **`Enemy`** – Falls from the top of the screen at a random position
   and speed (speed increases slightly with level).
4. **`PowerUp`** – A green circle that falls down the screen and gives the
   player an extra life when collected.
5. **`GameManager`** – Runs everything: spawns enemies and power-ups,
   checks collisions, tracks score/level, and draws the HUD and
   game-over screen.

---

## 4. File Structure
```
simple_shooter/
├── game.py       # Full source code
└── README.md     # This file
```
