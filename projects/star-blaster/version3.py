
import pygame
import random

# ---------------- SETUP ---------------- #
pygame.init()

WIDTH, HEIGHT = 700, 600
FPS = 60

WHITE = (255, 255, 255)
BLACK = (15, 15, 25)
RED = (220, 60, 60)
BLUE = (70, 140, 255)
YELLOW = (250, 220, 70)
GREEN = (60, 200, 100)
ORANGE = (255, 150, 40)
CYAN = (80, 230, 240)

screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Star Blaster v3")
clock = pygame.time.Clock()
font = pygame.font.SysFont("consolas", 28)
big_font = pygame.font.SysFont("consolas", 50)

# v2: high score is saved between runs
HIGHSCORE_FILE = "highscore.txt"


def load_highscore():
    try:
        with open(HIGHSCORE_FILE) as f:
            return int(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0


def save_highscore(score):
    try:
        with open(HIGHSCORE_FILE, "w") as f:
            f.write(str(score))
    except OSError:
        pass


# ---------------------------------------------------------------- #
# CLASS 1: Player
# The ship the user controls. Handles movement and shooting.
# ---------------------------------------------------------------- #
class Player:
    def __init__(self):
        self.width = 40
        self.height = 30
        self.x = WIDTH // 2 - self.width // 2
        self.y = HEIGHT - 60
        self.speed = 6
        self.lives = 3
        self.score = 0
        self.shield_timer = 0  # v3: frames of shield left

    def move(self, keys):
        if keys[pygame.K_LEFT] and self.x > 0:
            self.x -= self.speed
        if keys[pygame.K_RIGHT] and self.x < WIDTH - self.width:
            self.x += self.speed

    def get_rect(self):
        return pygame.Rect(self.x, self.y, self.width, self.height)

    def draw(self, surf):
        rect = self.get_rect()
        pygame.draw.polygon(surf, BLUE, [
            (rect.centerx, rect.top),
            (rect.left, rect.bottom),
            (rect.right, rect.bottom),
        ])
        if self.shield_timer > 0:
            pygame.draw.circle(surf, CYAN, rect.center, 32, 2)


# ---------------------------------------------------------------- #
# CLASS 2: Bullet
# A projectile fired by the player. Moves straight up.
# ---------------------------------------------------------------- #
class Bullet:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.width = 4
        self.height = 12
        self.speed = 8
        self.alive = True

    def update(self):
        self.y -= self.speed
        if self.y < 0:
            self.alive = False

    def get_rect(self):
        return pygame.Rect(self.x, self.y, self.width, self.height)

    def draw(self, surf):
        pygame.draw.rect(surf, YELLOW, self.get_rect())


# ---------------------------------------------------------------- #
# CLASS 3: Enemy
# A basic enemy ship that falls down the screen.
# ---------------------------------------------------------------- #
class Enemy:
    def __init__(self, level=1):
        self.width = 35
        self.height = 25
        self.x = random.randint(0, WIDTH - self.width)
        self.y = -40
        self.speed = random.uniform(1.5, 2.5) + (level * 0.2)
        self.alive = True
        self.hp = 1
        self.points = 10

    def hit(self):
        """v3: enemies can take more than one hit. Returns True when destroyed."""
        self.hp -= 1
        if self.hp <= 0:
            self.alive = False
        return not self.alive

    def update(self):
        self.y += self.speed
        if self.y > HEIGHT:
            self.alive = False

    def get_rect(self):
        return pygame.Rect(self.x, self.y, self.width, self.height)

    def draw(self, surf):
        pygame.draw.rect(surf, RED, self.get_rect())


# ---------------------------------------------------------------- #
# v3: TankEnemy (inherits from Enemy)
# Bigger, zigzags sideways, needs 2 hits and is worth 25 points.
# ---------------------------------------------------------------- #
class TankEnemy(Enemy):
    def __init__(self, level=1):
        super().__init__(level)
        self.width = 50
        self.height = 32
        self.x = random.randint(0, WIDTH - self.width)
        self.speed *= 0.7
        self.dx = random.choice([-2, 2])
        self.hp = 2
        self.points = 25

    def update(self):
        super().update()
        self.x += self.dx
        if self.x <= 0 or self.x >= WIDTH - self.width:
            self.dx = -self.dx

    def draw(self, surf):
        color = ORANGE if self.hp == 2 else RED
        pygame.draw.rect(surf, color, self.get_rect(), border_radius=6)


# ---------------------------------------------------------------- #
# CLASS 4: PowerUp
# A falling item that gives the player an extra life if collected.
# ---------------------------------------------------------------- #
class PowerUp:
    def __init__(self):
        self.radius = 10
        self.x = random.randint(self.radius, WIDTH - self.radius)
        self.y = -20
        self.speed = 2
        self.alive = True

    def update(self):
        self.y += self.speed
        if self.y > HEIGHT:
            self.alive = False

    def get_rect(self):
        return pygame.Rect(self.x - self.radius, self.y - self.radius,
                            self.radius * 2, self.radius * 2)

    def draw(self, surf):
        pygame.draw.circle(surf, GREEN, (int(self.x), int(self.y)), self.radius)

    def apply(self, player):
        player.lives += 1


# ---------------------------------------------------------------- #
# v3: ShieldPowerUp (inherits from PowerUp)
# Protects the player from crashes for 5 seconds.
# ---------------------------------------------------------------- #
class ShieldPowerUp(PowerUp):
    def draw(self, surf):
        pygame.draw.circle(surf, CYAN, (int(self.x), int(self.y)), self.radius, 3)

    def apply(self, player):
        player.shield_timer = FPS * 5


# ---------------------------------------------------------------- #
# CLASS 5: GameManager
# Runs the whole game: spawning enemies/powerups, checking collisions,
# tracking score, and drawing the screen (HUD, game over, etc).
# ---------------------------------------------------------------- #
class GameManager:
    def __init__(self):
        self.highscore = load_highscore()
        # v2: scrolling starfield background
        self.stars = [[random.randint(0, WIDTH), random.randint(0, HEIGHT), random.choice([1, 2, 3])]
                      for _ in range(70)]
        self.reset()

    def reset(self):
        self.player = Player()
        self.bullets = []
        self.enemies = []
        self.powerups = []
        self.enemy_timer = 0
        self.powerup_timer = 0
        self.level = 1
        self.game_over = False
        self.paused = False

    def update(self):
        # v2: stars keep moving, even on the game over screen
        for star in self.stars:
            star[1] += star[2]
            if star[1] > HEIGHT:
                star[0], star[1] = random.randint(0, WIDTH), 0

        if self.game_over or self.paused:
            return

        keys = pygame.key.get_pressed()
        self.player.move(keys)

        # spawn enemies over time
        self.enemy_timer += 1
        if self.enemy_timer > max(20, 60 - self.level * 3):
            # v3: from level 2, one enemy in four is a tank
            if self.level >= 2 and random.random() < 0.25:
                self.enemies.append(TankEnemy(self.level))
            else:
                self.enemies.append(Enemy(self.level))
            self.enemy_timer = 0

        # spawn powerups occasionally
        self.powerup_timer += 1
        if self.powerup_timer > 400:
            self.powerups.append(random.choice([PowerUp, ShieldPowerUp])())
            self.powerup_timer = 0

        if self.player.shield_timer > 0:
            self.player.shield_timer -= 1

        for b in self.bullets:
            b.update()
        for e in self.enemies:
            e.update()
        for p in self.powerups:
            p.update()

        self.check_collisions()

        self.bullets = [b for b in self.bullets if b.alive]
        self.enemies = [e for e in self.enemies if e.alive]
        self.powerups = [p for p in self.powerups if p.alive]

        # level up every 100 points
        self.level = 1 + self.player.score // 100

        if self.player.lives <= 0:
            self.game_over = True
            if self.player.score > self.highscore:
                self.highscore = self.player.score
                save_highscore(self.highscore)

    def shoot(self):
        if not self.game_over and not self.paused:
            self.bullets.append(Bullet(self.player.x + self.player.width // 2 - 2,
                                        self.player.y))

    def check_collisions(self):
        # bullet hits enemy
        for b in self.bullets:
            for e in self.enemies:
                if b.alive and e.alive and b.get_rect().colliderect(e.get_rect()):
                    b.alive = False
                    if e.hit():
                        self.player.score += e.points

        # enemy hits player
        for e in self.enemies:
            if e.alive and e.get_rect().colliderect(self.player.get_rect()):
                e.alive = False
                if self.player.shield_timer == 0:
                    self.player.lives -= 1

        # player collects powerup
        for p in self.powerups:
            if p.alive and p.get_rect().colliderect(self.player.get_rect()):
                p.alive = False
                p.apply(self.player)

    def draw(self, surf):
        surf.fill(BLACK)
        for x, y, size in self.stars:
            shade = 80 + size * 50
            pygame.draw.circle(surf, (shade, shade, shade), (x, y), size // 2 + 1)

        if not self.game_over:
            self.player.draw(surf)
        for b in self.bullets:
            b.draw(surf)
        for e in self.enemies:
            e.draw(surf)
        for p in self.powerups:
            p.draw(surf)

        score_text = font.render(f"Score: {self.player.score}", True, WHITE)
        lives_text = font.render(f"Lives: {self.player.lives}", True, WHITE)
        level_text = font.render(f"Level: {self.level}", True, WHITE)
        surf.blit(score_text, (10, 10))
        surf.blit(lives_text, (10, 40))
        surf.blit(level_text, (10, 70))
        best_text = font.render(f"Best: {self.highscore}", True, YELLOW)
        surf.blit(best_text, (WIDTH - best_text.get_width() - 10, 10))

        if self.paused and not self.game_over:
            pause_text = big_font.render("PAUSED", True, WHITE)
            surf.blit(pause_text, pause_text.get_rect(center=(WIDTH // 2, HEIGHT // 2)))

        if self.game_over:
            over_text = big_font.render("GAME OVER", True, RED)
            restart_text = font.render("Press R to restart", True, WHITE)
            surf.blit(over_text, over_text.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 20)))
            surf.blit(restart_text, restart_text.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 30)))


# ---------------- MAIN LOOP ---------------- #
def main():
    game = GameManager()
    running = True

    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE:
                    game.shoot()
                elif event.key == pygame.K_p and not game.game_over:
                    game.paused = not game.paused
                elif event.key == pygame.K_r and game.game_over:
                    game.reset()
                elif event.key == pygame.K_ESCAPE:
                    running = False

        game.update()
        game.draw(screen)
        pygame.display.flip()
        clock.tick(FPS)

    pygame.quit()


if __name__ == "__main__":
    main()
