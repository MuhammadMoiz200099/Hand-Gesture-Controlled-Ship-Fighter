from __future__ import annotations

import math
import random
import sys
import time
from dataclasses import dataclass
from typing import List

import cv2
import pygame

from hand_tracker import HandTracker

SCREEN_W, SCREEN_H = 1280, 720
TARGET_FPS = 240
SHIP_SMOOTHING = 18.0
BULLET_SPEED = 900.0
ENEMY_SPEED_MIN = 120.0
ENEMY_SPEED_MAX = 280.0
ENEMY_SPAWN_EVERY = 0.6
AUTO_FIRE_EVERY = 0.18
KEY_SPEED = 700.0


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def exp_smooth(current: float, target: float, smoothing: float, dt: float) -> float:
    alpha = 1.0 - math.exp(-smoothing * dt)
    return current + (target - current) * alpha


@dataclass
class Bullet:
    x: float
    y: float
    vy: float = -BULLET_SPEED
    alive: bool = True

    def update(self, dt: float) -> None:
        self.y += self.vy * dt
        if self.y < -20:
            self.alive = False

    def rect(self) -> pygame.Rect:
        return pygame.Rect(int(self.x) - 3, int(self.y) - 10, 6, 18)


@dataclass
class Enemy:
    x: float
    y: float
    vy: float
    size: int = 36
    alive: bool = True

    def update(self, dt: float) -> None:
        self.y += self.vy * dt
        if self.y > SCREEN_H + 40:
            self.alive = False

    def rect(self) -> pygame.Rect:
        s = self.size
        return pygame.Rect(int(self.x) - s // 2, int(self.y) - s // 2, s, s)


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    color: tuple

    def update(self, dt: float) -> None:
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.life -= dt


def make_ship_surface() -> pygame.Surface:
    s = pygame.Surface((64, 64), pygame.SRCALPHA)
    pygame.draw.polygon(s, (90, 200, 255), [(32, 4), (60, 56), (32, 46), (4, 56)])
    pygame.draw.polygon(s, (40, 120, 200), [(32, 14), (52, 52), (32, 42), (12, 52)])
    pygame.draw.circle(s, (240, 240, 255), (32, 28), 6)
    pygame.draw.circle(s, (120, 180, 230), (32, 28), 6, 1)
    pygame.draw.rect(s, (255, 180, 60), (24, 50, 4, 8))
    pygame.draw.rect(s, (255, 180, 60), (36, 50, 4, 8))
    return s


def make_enemy_surface(size: int = 36) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.polygon(
        s, (230, 80, 90),
        [(size // 2, size - 4), (size - 4, 8), (size // 2, 18), (4, 8)],
    )
    pygame.draw.circle(s, (40, 0, 0), (size // 2, size // 2), 4)
    return s


def make_starfield(n: int = 140):
    return [
        [random.uniform(0, SCREEN_W), random.uniform(0, SCREEN_H), random.uniform(20, 180)]
        for _ in range(n)
    ]


def main() -> int:
    pygame.init()
    pygame.display.set_caption("Hand-Motion Ship Fighter")
    flags = pygame.DOUBLEBUF | pygame.HWSURFACE
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags, vsync=1)
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("consolas", 20)
    big_font = pygame.font.SysFont("consolas", 48, bold=True)

    ship_img = make_ship_surface()
    enemy_img = make_enemy_surface()
    ship_w, ship_h = ship_img.get_size()

    tracker = HandTracker(keep_preview=True, verbose=True).start()
    show_preview = True

    ship_x = SCREEN_W * 0.5
    ship_y = SCREEN_H * 0.8
    target_x = ship_x
    target_y = ship_y

    bullets: List[Bullet] = []
    enemies: List[Enemy] = []
    particles: List[Particle] = []
    stars = make_starfield()

    score = 0
    lives = 3
    last_spawn = 0.0
    last_fire = 0.0
    fullscreen = False
    game_over = False

    last_time = time.perf_counter()

    while True:
        now = time.perf_counter()
        dt = now - last_time
        last_time = now
        if dt > 0.1:
            dt = 0.1

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                tracker.stop()
                pygame.quit()
                return 0
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    tracker.stop()
                    pygame.quit()
                    return 0
                if event.key == pygame.K_p:
                    show_preview = not show_preview
                    if not show_preview:
                        try:
                            cv2.destroyWindow("Camera")
                        except Exception:
                            pass
                if event.key == pygame.K_f:
                    fullscreen = not fullscreen
                    flags2 = (pygame.FULLSCREEN | pygame.DOUBLEBUF | pygame.HWSURFACE) if fullscreen else (pygame.DOUBLEBUF | pygame.HWSURFACE)
                    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags2, vsync=1)
                if event.key == pygame.K_SPACE:
                    bullets.append(Bullet(ship_x, ship_y - ship_h * 0.4))
                if event.key == pygame.K_r and game_over:
                    bullets.clear(); enemies.clear(); particles.clear()
                    score = 0; lives = 3; game_over = False

        hx, hy, detected = tracker.position()
        if detected:
            target_x = hx * SCREEN_W
            target_y = hy * SCREEN_H

        keys = pygame.key.get_pressed()
        kx = (1 if keys[pygame.K_RIGHT] or keys[pygame.K_d] else 0) - \
             (1 if keys[pygame.K_LEFT]  or keys[pygame.K_a] else 0)
        ky = (1 if keys[pygame.K_DOWN]  or keys[pygame.K_s] else 0) - \
             (1 if keys[pygame.K_UP]    or keys[pygame.K_w] else 0)
        if kx or ky:
            target_x += kx * KEY_SPEED * dt
            target_y += ky * KEY_SPEED * dt

        target_x = max(ship_w * 0.5, min(SCREEN_W - ship_w * 0.5, target_x))
        target_y = max(ship_h * 0.5, min(SCREEN_H - ship_h * 0.5, target_y))

        if not game_over:
            ship_x = exp_smooth(ship_x, target_x, SHIP_SMOOTHING, dt)
            ship_y = exp_smooth(ship_y, target_y, SHIP_SMOOTHING, dt)

            last_fire += dt
            if last_fire >= AUTO_FIRE_EVERY:
                last_fire = 0.0
                bullets.append(Bullet(ship_x, ship_y - ship_h * 0.4))

            last_spawn += dt
            if last_spawn >= ENEMY_SPAWN_EVERY:
                last_spawn = 0.0
                ex = random.uniform(40, SCREEN_W - 40)
                ev = random.uniform(ENEMY_SPEED_MIN, ENEMY_SPEED_MAX)
                enemies.append(Enemy(ex, -30, ev))

            for b in bullets:
                b.update(dt)
            for e in enemies:
                e.update(dt)

            ship_rect = pygame.Rect(int(ship_x - ship_w * 0.4), int(ship_y - ship_h * 0.4),
                                    int(ship_w * 0.8), int(ship_h * 0.8))
            for e in enemies:
                if not e.alive:
                    continue
                er = e.rect()
                for b in bullets:
                    if b.alive and er.colliderect(b.rect()):
                        b.alive = False
                        e.alive = False
                        score += 10
                        for _ in range(18):
                            ang = random.uniform(0, math.tau)
                            spd = random.uniform(60, 260)
                            particles.append(Particle(
                                e.x, e.y,
                                math.cos(ang) * spd, math.sin(ang) * spd,
                                life=random.uniform(0.25, 0.6),
                                max_life=0.6,
                                color=(255, random.randint(140, 220), 60),
                            ))
                        break
                if e.alive and er.colliderect(ship_rect):
                    e.alive = False
                    lives -= 1
                    for _ in range(28):
                        ang = random.uniform(0, math.tau)
                        spd = random.uniform(80, 320)
                        particles.append(Particle(
                            ship_x, ship_y,
                            math.cos(ang) * spd, math.sin(ang) * spd,
                            life=random.uniform(0.3, 0.8), max_life=0.8,
                            color=(120, 200, 255),
                        ))
                    if lives <= 0:
                        game_over = True

            bullets = [b for b in bullets if b.alive]
            enemies = [e for e in enemies if e.alive]
            for p in particles:
                p.update(dt)
            particles = [p for p in particles if p.life > 0]

            for s in stars:
                s[1] += s[2] * dt
                if s[1] > SCREEN_H:
                    s[0] = random.uniform(0, SCREEN_W)
                    s[1] = 0
                    s[2] = random.uniform(20, 180)

        screen.fill((6, 8, 22))
        for s in stars:
            shade = int(min(255, 80 + s[2]))
            screen.set_at((int(s[0]), int(s[1])), (shade, shade, shade))

        for p in particles:
            a = max(0.0, p.life / p.max_life)
            r = max(1, int(3 * a))
            col = (int(p.color[0] * a), int(p.color[1] * a), int(p.color[2] * a))
            pygame.draw.circle(screen, col, (int(p.x), int(p.y)), r)

        for b in bullets:
            pygame.draw.rect(screen, (255, 240, 120), b.rect())

        for e in enemies:
            screen.blit(enemy_img, (int(e.x - e.size / 2), int(e.y - e.size / 2)))

        screen.blit(ship_img, (int(ship_x - ship_w / 2), int(ship_y - ship_h / 2)))

        fps = clock.get_fps()
        cam_fps = tracker.snapshot().fps
        hud = f"Score: {score}   Lives: {lives}   Game FPS: {fps:5.1f}   Cam FPS: {cam_fps:5.1f}   Hand: {'OK' if detected else '-'}"
        screen.blit(font.render(hud, True, (220, 230, 240)), (10, 8))
        screen.blit(font.render("Hand controls ship | WASD/Arrows = fallback | P preview  F fullscreen  ESC/Q quit",
                                True, (140, 150, 170)),
                    (10, SCREEN_H - 26))

        if game_over:
            text = big_font.render("GAME OVER", True, (255, 90, 90))
            sub = font.render("Press R to restart, ESC to quit", True, (220, 220, 220))
            screen.blit(text, text.get_rect(center=(SCREEN_W // 2, SCREEN_H // 2 - 20)))
            screen.blit(sub, sub.get_rect(center=(SCREEN_W // 2, SCREEN_H // 2 + 30)))

        pygame.display.flip()

        if show_preview:
            snap = tracker.snapshot()
            if snap.frame_bgr is not None:
                cv2.imshow("Camera", snap.frame_bgr)
                cv2.waitKey(1)

        clock.tick(TARGET_FPS)


if __name__ == "__main__":
    sys.exit(main())
