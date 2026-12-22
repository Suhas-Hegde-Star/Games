#!/usr/bin/env python3
"""
STARFALL DEFENDER
=================
A massively upgraded version of the Module 6 spaceship game.

Controls
  Arrows / WASD ....... move (left/right AND up/down in the lower zone)
  Space / Z (hold) .... fire
  Shift (hold) ........ focus: slow precise movement + shows your tiny hitbox
  B / X ............... BOMB - wipes every enemy bullet on screen
  E ................... swap bullet skin (uses your bullet.png)
  Esc / P ............. pause            M ..... mute
  F1 .................. toggle cheats  (F2 weapon up, F3 +10s, F4 invincible)

Images: it looks for player.png, enemy.png, ufo.png, bullet.png and image.png in
./assets, next to this file, then in your original "Spaceship Game" folder.
Anything missing is drawn with built-in shapes instead, so it always runs.
"""
import json
import math
import os
import random
from array import array

import pygame
from pygame.math import Vector2 as V

pygame.mixer.pre_init(44100, -16, 1, 512)
pygame.init()

WIDTH, HEIGHT = 960, 720
FPS = 60
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Starfall Defender")
clock = pygame.time.Clock()

HERE = os.path.dirname(os.path.abspath(__file__))
ASSET_DIRS = [
    os.path.join(HERE, "assets"),
    HERE,
    r"C:\Users\madhu\OneDrive\Documents\Python Courses\Module 6\Spaceship Game",
]
SAVE_PATH = os.path.join(HERE, "starfall_save.json")


def make_font(size, bold=True):
    return pygame.font.SysFont("arial,helvetica,dejavusans", size, bold=bold)


F_TINY, F_SMALL, F_MED, F_BIG, F_HUGE = (make_font(s) for s in (14, 18, 26, 46, 80))

WHITE = (255, 255, 255)
BLACK = (4, 4, 12)
CYAN = (0, 230, 255)
YELLOW = (255, 225, 60)
ORANGE = (255, 150, 40)
RED = (255, 60, 80)
PURPLE = (170, 100, 255)
PINK = (255, 90, 200)
MAGENTA = (255, 40, 170)
GREEN = (70, 240, 120)
GOLD = (255, 200, 60)
GREY = (130, 140, 170)


# ================================================================ helpers
def clamp(x, a, b):
    return a if x < a else b if x > b else x


def darken(c, amt=60):
    return tuple(max(0, v - amt) for v in c)


def safe_norm(v):
    length = v.length()
    return v / length if length > 1e-6 else V(0, 1)


def bez(p0, p1, p2, p3, t):
    u = 1 - t
    return p0 * (u * u * u) + p1 * (3 * u * u * t) + p2 * (3 * u * t * t) + p3 * (t * t * t)


def blit_text(surf, s, font, color, pos, anchor="topleft", shadow=True, alpha=255):
    img = font.render(s, True, color)
    rect = img.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    if shadow:
        sh = font.render(s, True, (0, 0, 0))
        if alpha < 255:
            sh.set_alpha(alpha)
        surf.blit(sh, rect.move(2, 2))
    if alpha < 255:
        img.set_alpha(alpha)
    surf.blit(img, rect)
    return rect


_GLOW = {}


def glow(surf, color, pos, radius, strength=0.55):
    radius = max(2, int(radius))
    key = (color, radius, strength)
    g = _GLOW.get(key)
    if g is None:
        g = pygame.Surface((radius * 2, radius * 2))
        g.fill((0, 0, 0))
        for i in range(radius, 0, -1):
            k = (1 - i / radius) ** 1.8 * strength
            pygame.draw.circle(g, (int(color[0] * k), int(color[1] * k), int(color[2] * k)), (radius, radius), i)
        _GLOW[key] = g
    surf.blit(g, (pos[0] - radius, pos[1] - radius), special_flags=pygame.BLEND_RGB_ADD)


# ================================================================ images
def load_image(name):
    for d in ASSET_DIRS:
        path = os.path.join(d, name)
        if os.path.isfile(path):
            try:
                return pygame.image.load(path).convert_alpha()
            except pygame.error:
                pass
    return None


def tint(img, color):
    try:
        g = pygame.transform.grayscale(img)
    except AttributeError:
        g = img.copy()
    g.fill((70, 70, 70), special_flags=pygame.BLEND_RGB_ADD)
    g.fill(color, special_flags=pygame.BLEND_RGB_MULT)
    return g


def whiten(img):
    s = img.copy()
    s.fill((255, 255, 255), special_flags=pygame.BLEND_RGB_MAX)
    return s


def fallback_player(size):
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size / 2
    pygame.draw.polygon(s, (200, 210, 235), [(c, 2), (c + 10, c), (size - 4, size - 10), (c, size - 18), (4, size - 10), (c - 10, c)])
    pygame.draw.polygon(s, (255, 90, 80), [(c, 2), (c + 6, 16), (c - 6, 16)])
    pygame.draw.circle(s, (80, 200, 255), (int(c), int(c)), 6)
    return s


def fallback_enemy(size):
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size // 2
    pygame.draw.ellipse(s, (240, 240, 240), (6, 8, size - 12, size - 20))
    for dx in (-14, -5, 5, 14):
        pygame.draw.line(s, (220, 220, 220), (c + dx, size - 16), (c + dx * 1.3, size - 3), 4)
    for dx in (-8, 8):
        pygame.draw.circle(s, (30, 30, 30), (c + dx, c - 4), 4)
    return s


def fallback_ufo(size):
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (120, 230, 200), (size * 0.3, size * 0.15, size * 0.4, size * 0.45))
    pygame.draw.ellipse(s, (130, 120, 200), (2, size * 0.4, size - 4, size * 0.3))
    return s


class Sprites:
    def __init__(self):
        p = load_image("player.png")
        self.player = pygame.transform.smoothscale(p, (58, 58)) if p else fallback_player(58)
        self.player_icon = pygame.transform.smoothscale(self.player, (24, 24))
        self.player_tilt = {a: pygame.transform.rotozoom(self.player, a, 1.0) for a in range(-14, 15, 2)}

        e = load_image("enemy.png")
        self.enemy_base = e if e else fallback_enemy(64)
        self.enemy = {}
        for kind, d in ETYPES.items():
            size = int(46 * d["scale"])
            img = pygame.transform.smoothscale(self.enemy_base, (size, size))
            if d["color"] is not None or e is None:
                img = tint(img, d["color"] or ORANGE)
            self.enemy[kind] = (img, whiten(img))
        boss = tint(pygame.transform.smoothscale(self.enemy_base, (190, 190)), MAGENTA)
        self.boss = (boss, whiten(boss))

        u = load_image("ufo.png")
        self.ufo = pygame.transform.smoothscale(u, (60, 60)) if u else fallback_ufo(60)
        self.ufo_white = whiten(self.ufo)

        b = load_image("bullet.png")
        self.bullet = pygame.transform.smoothscale(b, (18, 26)) if b else None

        bg = load_image("image.png") or load_image("background.png")
        self.background = None
        if bg:
            scale = max(WIDTH / bg.get_width(), HEIGHT / bg.get_height())
            bg = pygame.transform.smoothscale(bg, (int(bg.get_width() * scale) + 1, int(bg.get_height() * scale) + 1))
            bg = bg.subsurface(pygame.Rect(0, 0, WIDTH, HEIGHT)).copy()
            bg.fill((150, 150, 170), special_flags=pygame.BLEND_RGB_MULT)   # darken so bullets pop
            tile = pygame.Surface((WIDTH, HEIGHT * 2))
            tile.blit(bg, (0, 0))
            tile.blit(pygame.transform.flip(bg, False, True), (0, HEIGHT))   # mirrored = seamless loop
            self.background = tile


# ================================================================ sound (synthesised)
class Sfx:
    def __init__(self):
        self.sounds, self.enabled = {}, True
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            init = pygame.mixer.get_init()
            if not init or abs(init[1]) != 16:
                return
            self.rate, _, self.channels = init
            pygame.mixer.set_num_channels(32)
        except pygame.error:
            return
        t = self._tone
        self.sounds = {
            "shoot": t(1300, 0.05, "square", -700, 0.035),
            "hit": t(2600, 0.04, "noise", 0, 0.08),
            "explode": t(1000, 0.3, "noise", -800, 0.25),
            "big": t(700, 0.9, "noise", -650, 0.4),
            "die": t(300, 0.8, "saw", -260, 0.3),
            "bomb": t(1400, 1.0, "noise", -1300, 0.45),
            "power": t(500, 0.3, "square", 900, 0.12),
            "oneup": t(700, 0.55, "square", 1000, 0.14),
            "shield": t(1600, 0.18, "sine", -1000, 0.15),
            "graze": t(2400, 0.03, "sine", 0, 0.04),
            "warn": t(880, 0.35, "square", 0, 0.07),
            "laser": t(160, 1.0, "saw", -70, 0.18),
            "ufo": t(500, 0.5, "sine", 400, 0.08),
            "wave": t(300, 0.5, "sine", 500, 0.2),
            "boss": t(55, 1.3, "saw", 30, 0.3),
            "eshoot": t(600, 0.06, "saw", -250, 0.04),
        }

    def _tone(self, freq, dur, wave, slide=0.0, vol=0.2):
        n = max(1, int(self.rate * dur))
        buf = array("h")
        phase, lp = 0.0, 0.0
        attack = self.rate * 0.004
        for i in range(n):
            t = i / n
            f = max(20.0, freq + slide * t)
            phase += f / self.rate
            if wave == "noise":
                lp += (random.uniform(-1, 1) - lp) * min(1.0, f / 4000)
                s = lp * 2.5
            elif wave == "square":
                s = 1.0 if (phase % 1.0) < 0.5 else -1.0
            elif wave == "saw":
                s = 2.0 * (phase % 1.0) - 1.0
            else:
                s = math.sin(phase * math.tau)
            env = min(1.0, i / attack) * (1 - t) ** 2
            buf.extend([int(clamp(s * env * vol, -1.0, 1.0) * 32767)] * self.channels)
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def play(self, name):
        if self.enabled and name in self.sounds:
            self.sounds[name].play()


# ================================================================ effects
class Particle:
    __slots__ = ("pos", "vel", "life", "max_life", "color", "size", "drag")

    def __init__(self, pos, vel, life, color, size, drag=0.92):
        self.pos, self.vel = V(pos), V(vel)
        self.life = self.max_life = life
        self.color, self.size, self.drag = color, size, drag

    def update(self, dt):
        self.pos += self.vel * dt
        self.vel *= self.drag ** (dt * 60)
        self.life -= dt

    def draw(self, surf):
        r = self.size * self.life / self.max_life
        if r >= 0.5:
            pygame.draw.circle(surf, self.color, (int(self.pos.x), int(self.pos.y)), max(1, int(r)))


class FloatText:
    def __init__(self, pos, s, color, font=None, life=0.9):
        self.pos, self.vel = V(pos), V(0, -70)
        self.life = self.max_life = life
        font = font or F_SMALL
        self.img = font.render(s, True, color)
        self.shadow = font.render(s, True, (0, 0, 0))

    def update(self, dt):
        self.pos += self.vel * dt
        self.life -= dt

    def draw(self, surf):
        a = int(255 * clamp(self.life / self.max_life * 2, 0, 1))
        self.img.set_alpha(a)
        self.shadow.set_alpha(a)
        r = self.img.get_rect(center=(int(self.pos.x), int(self.pos.y)))
        surf.blit(self.shadow, r.move(2, 2))
        surf.blit(self.img, r)


class Ring:
    def __init__(self, pos, max_r, color, life=0.4, width=5):
        self.pos, self.max_r, self.color, self.width = V(pos), max_r, color, width
        self.life = self.max_life = life

    def update(self, dt):
        self.life -= dt

    def draw(self, surf):
        k = 1 - max(0.0, self.life) / self.max_life
        r = int(self.max_r * (1 - (1 - k) ** 3))
        w = max(1, int(self.width * (1 - k) + 1))
        if r > w:
            pygame.draw.circle(surf, self.color, (int(self.pos.x), int(self.pos.y)), r, w)


class Starfield:
    SPEEDS = (35, 95, 230)
    COLORS = ((90, 100, 140), (160, 170, 210), (230, 240, 255))

    def __init__(self):
        self.stars = [[random.uniform(0, WIDTH), random.uniform(0, HEIGHT), layer]
                      for layer, n in ((0, 80), (1, 45), (2, 22)) for _ in range(n)]

    def update(self, dt, warp):
        for s in self.stars:
            s[1] += self.SPEEDS[s[2]] * warp * dt
            if s[1] > HEIGHT + 10:
                s[0], s[1] = random.uniform(0, WIDTH), random.uniform(-40, -5)

    def draw(self, surf, warp):
        for x, y, layer in self.stars:
            col = self.COLORS[layer]
            streak = self.SPEEDS[layer] * warp * 0.025
            if streak > 3:
                pygame.draw.line(surf, col, (x, y), (x, y - streak), 1 + layer // 2)
            else:
                pygame.draw.circle(surf, col, (int(x), int(y)), 1 + layer // 2)


# ================================================================ projectiles
class Shot:
    __slots__ = ("pos", "vel", "dmg", "missile", "target", "life", "dead")

    def __init__(self, pos, vel, dmg=1, missile=False):
        self.pos, self.vel, self.dmg, self.missile = V(pos), V(vel), dmg, missile
        self.target = None
        self.life = 2.5
        self.dead = False

    def update(self, g, dt):
        if self.missile:
            if self.target is None or self.target.dead:
                self.target = g.nearest_target(self.pos)
            if self.target is not None:
                want = safe_norm(self.target.pos - self.pos) * 640
                self.vel += (want - self.vel) * min(1.0, dt * 5)
            g.particles.append(Particle(self.pos, V(random.uniform(-20, 20), 60), 0.25, ORANGE, 4))
        self.pos += self.vel * dt
        self.life -= dt
        if self.life <= 0 or self.pos.y < -30 or not -30 < self.pos.x < WIDTH + 30 or self.pos.y > HEIGHT + 30:
            self.dead = True

    def draw(self, surf, skin):
        x, y = self.pos
        if self.missile:
            glow(surf, ORANGE, (x, y), 14, 0.6)
            d = safe_norm(self.vel)
            side = V(-d.y, d.x)
            tip, l, r = self.pos + d * 9, self.pos - d * 6 + side * 5, self.pos - d * 6 - side * 5
            pygame.draw.polygon(surf, (255, 200, 120), [tip, l, r])
        elif skin is not None:
            surf.blit(skin, skin.get_rect(center=(int(x), int(y))))
        else:
            glow(surf, YELLOW, (x, y), 12, 0.5)
            pygame.draw.line(surf, YELLOW, (x, y), (x - self.vel.x * 0.02, y - self.vel.y * 0.02), 5)
            pygame.draw.line(surf, WHITE, (x, y), (x - self.vel.x * 0.012, y - self.vel.y * 0.012), 2)


class EBullet:
    __slots__ = ("pos", "vel", "r", "color", "grazed", "dead")

    def __init__(self, pos, vel, r=6, color=PINK):
        self.pos, self.vel, self.r, self.color = V(pos), V(vel), r, color
        self.grazed = False
        self.dead = False

    def update(self, dt):
        self.pos += self.vel * dt
        if not (-40 < self.pos.x < WIDTH + 40 and -60 < self.pos.y < HEIGHT + 40):
            self.dead = True

    def draw(self, surf):
        p = (int(self.pos.x), int(self.pos.y))
        glow(surf, self.color, p, self.r * 3, 0.6)
        pygame.draw.circle(surf, self.color, p, self.r)
        pygame.draw.circle(surf, WHITE, p, max(2, self.r - 3))


class Laser:
    """Boss beam: blinking warning column first, then a screen-tall death ray."""
    _beam = {}

    def __init__(self, x, warn=1.0, fire=1.0, w=46):
        self.x, self.warn, self.fire, self.w = x, warn, fire, w
        self.t = 0.0
        self.fired = False
        self.dead = False

    def update(self, g, dt):
        self.t += dt
        if not self.fired and self.t >= self.warn:
            self.fired = True
            g.sfx.play("laser")
            g.add_shake(8)
        if self.t >= self.warn + self.fire:
            self.dead = True
        elif self.fired and g.player.alive and abs(g.player.pos.x - self.x) < self.w * 0.4 + g.player.hit_r:
            g.hurt_player()

    def draw(self, surf, top, t):
        top = int(top)
        if not self.fired:
            if int(t * 16) % 2:
                pygame.draw.line(surf, RED, (self.x, top), (self.x, HEIGHT), 2)
            col = pygame.Surface((self.w, HEIGHT - top), pygame.SRCALPHA)
            col.fill((255, 40, 80, 55))
            surf.blit(col, (self.x - self.w / 2, top))
            return
        k = min(1.0, (self.t - self.warn) / 0.08) * min(1.0, (self.warn + self.fire - self.t) / 0.15)
        w = max(2, int(self.w * k * (1 + 0.08 * math.sin(t * 60))))
        beam = Laser._beam.get(w)
        if beam is None:
            beam = pygame.Surface((w * 2, 1))
            for i in range(w * 2):
                d = abs(i - w) / w
                inten = max(0.0, 1 - d) ** 1.5
                beam.set_at((i, 0), (int(255 * inten), int(120 * inten ** 2 + 135 * inten ** 6), int(200 * inten)))
            Laser._beam[w] = beam
        tall = pygame.transform.scale(beam, (w * 2, HEIGHT - top))
        surf.blit(tall, (self.x - w, top), special_flags=pygame.BLEND_RGB_ADD)


# ================================================================ enemies
ETYPES = {
    #               hp  colour (None = your sprite's own colours)   score  size  fire chance
    "drone":    dict(hp=1, color=None, score=100, scale=1.0, fire=0.35),
    "gunner":   dict(hp=2, color=CYAN, score=150, scale=1.0, fire=0.9),
    "kamikaze": dict(hp=1, color=RED, score=200, scale=0.9, fire=0.0),
    "shield":   dict(hp=4, color=GOLD, score=250, scale=1.1, fire=0.4),
    "tank":     dict(hp=8, color=PURPLE, score=500, scale=1.35, fire=0.7),
}


class Enemy:
    def __init__(self, kind, col, row, delay, wave, temp=False):
        d = ETYPES[kind]
        self.kind, self.col, self.row = kind, col, row
        self.max_hp = self.hp = d["hp"] + (wave // 6 if kind != "drone" else 0)
        self.score, self.fire_rate = d["score"], d["fire"]
        self.r = int(19 * d["scale"])
        self.delay = delay
        self.temp = temp                       # boss minions: no formation slot
        self.state, self.t, self.dur = "enter", 0.0, 1.8
        self.p0 = self.p1 = self.p2 = V()
        self.p3 = None                         # None = fly to formation slot
        self.pos = V(-200, -200)
        self.prev = V(self.pos)
        self.fire_cd = random.uniform(1.5, 5.0)
        self.flash = 0.0
        self.angle = 0.0
        self.dead = False
        self.shots_left = 0
        self.next_shot = 0.0

    @property
    def active(self):
        return self.delay <= 0

    def start_dive(self, g):
        p = g.player.pos
        self.state, self.t = "dive", 0.0
        self.p0 = V(self.pos)
        if self.kind == "kamikaze":
            self.dur = 1.4
            self.p1 = self.pos + V(0, -70)
            self.p2 = V(p.x, p.y - 40)
            self.p3 = V(p.x + (p.x - self.pos.x) * 0.3, HEIGHT + 90)
        else:
            side = random.choice((-1, 1))
            self.dur = 2.4
            self.p1 = self.pos + V(side * 220, 160)
            self.p2 = V(p.x - side * 160, p.y - 120)
            self.p3 = V(p.x + side * 120, HEIGHT + 90)
            self.shots_left = 1 + (g.wave >= 4) + (g.wave >= 8)
            self.next_shot = 0.25

    def update(self, g, dt):
        if self.delay > 0:
            self.delay -= dt
            return
        self.flash = max(0.0, self.flash - dt)
        self.prev = V(self.pos)
        if self.state == "form":
            self.pos = g.slot_pos(self)
            self.fire_cd -= dt
            if self.fire_cd <= 0:
                self.fire_cd = random.uniform(2.5, 6.0) / g.diff
                if random.random() < self.fire_rate and g.player.alive and g.can_enemy_fire():
                    self.shoot(g)
        else:
            self.t += dt / self.dur
            k = min(1.0, self.t)
            end = g.slot_pos(self) if self.p3 is None else self.p3
            self.pos = bez(self.p0, self.p1, self.p2, end, k)
            if self.state == "dive" and self.shots_left > 0 and self.t >= self.next_shot and g.player.alive:
                self.shots_left -= 1
                self.next_shot += 0.22
                d = safe_norm(g.player.pos - self.pos)
                g.ebullets.append(EBullet(self.pos, d * (240 * g.diff ** 0.5), 6, ORANGE))
            if k >= 1:
                if self.state == "dive":
                    if self.temp:
                        self.dead = True
                        return
                    sp = g.slot_pos(self)
                    self.state, self.t, self.dur = "return", 0.0, 1.3
                    self.p0, self.p1, self.p2, self.p3 = V(sp.x, -50), V(sp.x, 0), V(sp.x, sp.y - 40), None
                    self.pos = V(self.p0)
                else:
                    self.state = "form"
        vel = self.pos - self.prev
        target = 0.0
        if self.state != "form" and vel.length_squared() > 0.5:
            target = math.degrees(math.atan2(vel.x, vel.y))
        diff = (target - self.angle + 180) % 360 - 180
        self.angle += diff * min(1.0, dt * 8)

    def shoot(self, g):
        p = g.player.pos
        g.sfx.play("eshoot")
        spd = 230 * g.diff ** 0.5
        if self.kind == "gunner":
            g.ebullets.append(EBullet(self.pos, safe_norm(p - self.pos) * spd * 1.15, 6, CYAN))
        elif self.kind == "tank":
            base = math.atan2(p.y - self.pos.y, p.x - self.pos.x)
            for o in (-0.22, 0, 0.22):
                g.ebullets.append(EBullet(self.pos, V(math.cos(base + o), math.sin(base + o)) * spd, 8, PURPLE))
        else:
            g.ebullets.append(EBullet(self.pos, V(0, spd), 6, GOLD if self.kind == "shield" else PINK))

    def draw(self, surf, sprites):
        if not self.active:
            return
        img, white = sprites.enemy[self.kind]
        s = white if self.flash > 0 else img
        if abs(self.angle) > 2:
            s = pygame.transform.rotate(s, self.angle)
        if self.state == "dive":
            glow(surf, RED if self.kind == "kamikaze" else ORANGE, self.pos, self.r * 2, 0.35)
        surf.blit(s, s.get_rect(center=(int(self.pos.x), int(self.pos.y))))
        if self.max_hp > 1 and self.hp < self.max_hp:
            w = self.r * 2
            pygame.draw.rect(surf, (50, 0, 10), (self.pos.x - w / 2, self.pos.y - self.r - 10, w, 4))
            pygame.draw.rect(surf, GREEN, (self.pos.x - w / 2, self.pos.y - self.r - 10, w * self.hp / self.max_hp, 4))


class Ufo:
    def __init__(self):
        self.dir = random.choice((-1, 1))
        self.pos = V(-50 if self.dir > 0 else WIDTH + 50, 60)
        self.hp, self.t, self.flash, self.dead, self.r = 3, 0.0, 0.0, False, 26

    def update(self, dt):
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.pos.x += self.dir * 190 * dt
        self.pos.y = 60 + math.sin(self.t * 4) * 8
        if self.pos.x < -80 or self.pos.x > WIDTH + 80:
            self.dead = True

    def draw(self, surf, sprites):
        glow(surf, (120, 255, 200), self.pos, 50, 0.4)
        s = sprites.ufo_white if self.flash > 0 else sprites.ufo
        surf.blit(s, s.get_rect(center=(int(self.pos.x), int(self.pos.y))))


class Boss:
    PATTERN_TIME = {"fan": 2.0, "spiral": 3.2, "rain": 2.6, "laser": 2.4, "minions": 1.0}

    def __init__(self, number):
        self.number = number
        self.max_hp = self.hp = 260 + 170 * (number - 1)
        self.pos = V(WIDTH / 2, -160)
        self.ty = 150
        self.r = 72
        self.state = "enter"
        self.t = self.pt = self.sub = self.angle = 0.0
        self.cool = 1.0
        self.pattern = None
        self.last = None
        self.count = 0
        self.flash = 0.0
        self.phase = 1
        self.dead = False

    def update(self, g, dt):
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        if self.state == "enter":
            self.pos.y += (self.ty - self.pos.y) * min(1.0, dt * 1.5)
            if abs(self.pos.y - self.ty) < 4:
                self.state = "fight"
            return
        if self.state != "fight":
            return
        tx = WIDTH / 2 + math.sin(self.t * 0.45) * (WIDTH / 2 - 170)
        self.pos.x += (tx - self.pos.x) * min(1.0, dt * (0.6 if self.pattern == "laser" else 2.0))
        self.pos.y = self.ty + math.sin(self.t * 1.3) * 12

        phase = 1 if self.hp > self.max_hp * 0.66 else 2 if self.hp > self.max_hp * 0.33 else 3
        if phase != self.phase:
            self.phase = phase
            g.boss_phase_change(phase)

        if self.pattern is None:
            self.cool -= dt
            if self.cool <= 0:
                options = ["fan", "spiral", "rain", "laser"] + (["minions"] if self.phase >= 2 else [])
                if self.last in options and len(options) > 1:
                    options.remove(self.last)
                self.pattern = self.last = random.choice(options)
                self.pt = self.sub = 0.0
                self.count = 0
            return

        self.pt += dt
        self.sub -= dt
        ph = self.phase
        p = g.player.pos
        if self.pattern == "fan":
            if self.sub <= 0:
                self.sub = 0.55
                n = 7 + 2 * ph
                aim = math.atan2(p.y - self.pos.y, p.x - self.pos.x)
                spread = math.radians(64)
                for i in range(n):
                    a = aim - spread / 2 + spread * i / (n - 1)
                    g.ebullets.append(EBullet(self.pos + V(0, 40), V(math.cos(a), math.sin(a)) * (230 + 30 * ph), 7, MAGENTA))
                g.sfx.play("eshoot")
        elif self.pattern == "spiral":
            if self.sub <= 0:
                self.sub = 0.09
                self.angle += 0.23
                arms = 3 + ph
                for i in range(arms):
                    a = self.angle + i * math.tau / arms
                    g.ebullets.append(EBullet(self.pos, V(math.cos(a), math.sin(a)) * 200, 6, PINK))
        elif self.pattern == "rain":
            if self.sub <= 0:
                self.sub = 0.07 - 0.012 * ph
                a = math.radians(90 + random.uniform(-65, 65))
                g.ebullets.append(EBullet(self.pos + V(random.uniform(-60, 60), 30),
                                          V(math.cos(a), math.sin(a)) * random.uniform(180, 330), 5, ORANGE))
        elif self.pattern == "laser":
            if self.count == 0:
                self.count = 1
                xs = [p.x]
                if ph >= 2:
                    xs += [p.x - 190, p.x + 190]
                if ph >= 3:
                    xs += [p.x - 380, p.x + 380]
                for x in xs:
                    if 20 < x < WIDTH - 20:
                        g.lasers.append(Laser(x))
                g.sfx.play("warn")
        elif self.pattern == "minions":
            if self.count == 0:
                self.count = 1
                for i in range(2 + ph):
                    m = Enemy("kamikaze", -1, -1, i * 0.18, g.wave, temp=True)
                    m.pos = V(self.pos)
                    m.start_dive(g)
                    m.p0 = V(self.pos)
                    m.p1 = self.pos + V(random.uniform(-260, 260), 120)
                    m.dur = 1.8
                    g.enemies.append(m)
                g.rings.append(Ring(self.pos, 160, MAGENTA, 0.5, 6))
        if self.pt >= self.PATTERN_TIME[self.pattern]:
            self.pattern = None
            self.cool = 1.3 - 0.25 * ph

    def draw(self, surf, sprites, t):
        if self.state == "dying" and int(t * 20) % 2:
            return
        glow(surf, MAGENTA if self.phase < 3 else RED, self.pos, 150, 0.35)
        img, white = sprites.boss
        s = white if self.flash > 0 else img
        surf.blit(s, s.get_rect(center=(int(self.pos.x), int(self.pos.y))))


# ================================================================ player & pickups
class Player:
    def __init__(self):
        self.pos = V(WIDTH / 2, HEIGHT - 90)
        self.vel = V()
        self.lives = 3
        self.bombs = 2
        self.weapon = 1
        self.fire_cd = self.missile_cd = 0.0
        self.invuln = 2.0
        self.shield = 0.0
        self.rapid = 0.0
        self.alive = True
        self.respawn_t = 0.0
        self.focus = False
        self.hit_r = 5


WEAPONS = {   # (x offset, angle in degrees) for each barrel
    1: [(0, 0)],
    2: [(-9, 0), (9, 0)],
    3: [(0, 0), (-10, -7), (10, 7)],
    4: [(-6, 0), (6, 0), (-14, -9), (14, 9)],
    5: [(0, 0), (-9, -5), (9, 5), (-17, -13), (17, 13)],
}

PICKUPS = {
    "P": (ORANGE, "POWER UP"),
    "S": (CYAN, "SHIELD"),
    "B": (RED, "BOMB +1"),
    "R": (YELLOW, "RAPID FIRE"),
    "1UP": (GREEN, "EXTRA LIFE!"),
}
PICKUP_WEIGHTS = [("P", 5), ("S", 2), ("B", 2), ("R", 3), ("1UP", 0.5)]


class Pickup:
    def __init__(self, kind, pos):
        self.kind, self.pos = kind, V(pos)
        self.vel = V(random.uniform(-60, 60), -160)
        self.t = random.uniform(0, 6)
        self.dead = False

    def update(self, g, dt):
        self.t += dt
        self.vel.y = min(130.0, self.vel.y + 320 * dt)
        self.vel.x *= 0.97 ** (dt * 60)
        p = g.player
        if p.alive and self.pos.distance_to(p.pos) < 110:
            self.vel += safe_norm(p.pos - self.pos) * 1500 * dt
        self.pos += self.vel * dt
        self.pos.x = clamp(self.pos.x, 15, WIDTH - 15)
        if self.pos.y > HEIGHT + 30:
            self.dead = True
        elif p.alive and self.pos.distance_to(p.pos) < 30:
            self.dead = True
            g.collect(self.kind)

    def draw(self, surf):
        col, _ = PICKUPS[self.kind]
        x, y = self.pos.x + math.sin(self.t * 5) * 3, self.pos.y
        glow(surf, col, (x, y), 34, 0.55)
        r = pygame.Rect(0, 0, 40 if self.kind == "1UP" else 30, 24)
        r.center = (int(x), int(y))
        pygame.draw.rect(surf, (15, 15, 30), r, border_radius=10)
        pygame.draw.rect(surf, col, r, 3, border_radius=10)
        blit_text(surf, self.kind, F_TINY, col, r.center, "center", shadow=False)


# ================================================================ game
class Game:
    def __init__(self):
        self.sprites = Sprites()
        self.sfx = Sfx()
        self.stars = Starfield()
        self.best = self.load()
        self.state = "menu"
        self.menu_sel = 0
        self.mode = "endless"
        self.t = 0.0
        self.over_t = 0.0
        self.bg_y = 0.0
        self.skin = False
        self.cheats = False
        self.god = False
        self.admin_return_state = "menu"
        self.admin_sel = 0
        self.owner_open = False
        self.owner_overdrive = False
        self.secret_code = [
            pygame.K_UP, pygame.K_UP, pygame.K_DOWN, pygame.K_DOWN,
            pygame.K_LEFT, pygame.K_RIGHT, pygame.K_LEFT, pygame.K_RIGHT,
            pygame.K_b, pygame.K_a,
        ]
        self.secret_progress = 0
        self.dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.dim.fill((4, 4, 14, 175))
        self.white = pygame.Surface((WIDTH, HEIGHT))
        self.white.fill(WHITE)
        self.reset("endless")

    # -- save ----------------------------------------------------------------
    def load(self):
        try:
            with open(SAVE_PATH) as f:
                d = json.load(f)
            return {"endless": int(d.get("endless", 0)), "time": int(d.get("time", 0))}
        except (OSError, ValueError, AttributeError, TypeError):
            return {"endless": 0, "time": 0}

    def save(self):
        try:
            with open(SAVE_PATH, "w") as f:
                json.dump(self.best, f)
        except OSError:
            pass

    # -- setup -----------------------------------------------------------------
    def reset(self, mode):
        self.mode = mode
        self.god = False
        self.owner_overdrive = False
        self.player = Player()
        self.enemies, self.shots, self.ebullets = [], [], []
        self.particles, self.texts, self.rings = [], [], []
        self.pickups, self.lasers = [], []
        self.ufo = None
        self.boss = None
        self.boss_die_t = 0.0
        self.wave = 0
        self.intermission = 2.2
        self.wave_hit = False
        self.score = 0
        self.chain = 0
        self.chain_t = 0.0
        self.max_chain = 0
        self.grazes = 0
        self.kills = 0
        self.time = 0.0
        self.time_left = 120.0
        self.dive_t = 3.0
        self.ufo_t = random.uniform(12, 20)
        self.shake = 0.0
        self.offset = V()
        self.flash = 0.0
        self.hitstop = self.slowmo = self.dying_t = 0.0
        self.warp = 1.0
        self.new_best = False
        self.banner_text, self.banner_col, self.banner_t, self.banner_max = "", WHITE, 0.0, 1.0
        self.show_banner("GET READY", CYAN, 2.0)

    @property
    def diff(self):
        return 1 + (self.wave - 1) * 0.12

    @property
    def mult(self):
        return min(8, 1 + self.chain // 5)

    def show_banner(self, text, color, dur):
        self.banner_text, self.banner_col, self.banner_t, self.banner_max = text, color, dur, dur

    def add_shake(self, a):
        self.shake = min(26.0, self.shake + a)

    def burst(self, pos, color, n, speed=300, size=5, life=0.6, drag=0.92):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(speed * 0.25, speed)
            self.particles.append(Particle(pos, V(math.cos(a), math.sin(a)) * s,
                                           random.uniform(life * 0.5, life), color,
                                           random.uniform(size * 0.5, size), drag))

    def explosion(self, pos, color, big=False):
        self.burst(pos, color, 45 if big else 18, 480 if big else 300, 8 if big else 6, 0.9 if big else 0.6)
        self.burst(pos, WHITE, 14 if big else 6, 300, 4, 0.4)
        self.burst(pos, (255, 160, 60), 20 if big else 8, 200, 7, 0.7, 0.88)
        self.rings.append(Ring(pos, 140 if big else 55, color, 0.5 if big else 0.3, 7 if big else 4))
        self.add_shake(14 if big else 3)
        self.sfx.play("big" if big else "explode")

    def nearest_target(self, pos):
        best, bd = None, 1e18
        for e in self.enemies:
            if e.active and not e.dead and e.pos.y > 0:
                d = (e.pos - pos).length_squared()
                if d < bd:
                    best, bd = e, d
        if self.boss and self.boss.state == "fight":
            d = (self.boss.pos - pos).length_squared()
            if d < bd:
                best = self.boss
        return best

    def can_enemy_fire(self):
        return len(self.ebullets) < 40 + self.wave * 8

    # -- waves -------------------------------------------------------------------
    def slot_pos(self, e):
        cols, rows = self.cols, self.rows
        breath = 1 + 0.06 * math.sin(self.time * 1.1)
        sway = math.sin(self.time * 0.7) * max(20.0, (WIDTH - cols * 64) / 2 - 50)
        x = WIDTH / 2 + (e.col - (cols - 1) / 2) * 64 * breath + sway
        y = 110 + e.row * 54 + math.sin(self.time * 1.3 + e.col * 0.4) * 6
        return V(x, y)

    def start_wave(self):
        self.wave += 1
        self.wave_hit = False
        w = self.wave
        if w % 5 == 0:
            self.boss = Boss(w // 5)
            self.show_banner("!! WARNING: BOSS APPROACHING !!", RED, 2.6)
            self.sfx.play("boss")
            self.add_shake(10)
            return
        self.rows = min(5, 2 + (w + 1) // 2)
        self.cols = min(10, 6 + w // 2)
        sides = ["left", "right", "top"]
        for row in range(self.rows):
            side = sides[(row + w) % 3]
            for col in range(self.cols):
                if row == 0:
                    kind = "tank" if w >= 4 else "shield" if w >= 2 else "gunner"
                elif row == 1:
                    kind = "shield" if w >= 3 else "gunner"
                else:
                    r = random.random()
                    kind = "kamikaze" if w >= 2 and r < 0.25 else "gunner" if w >= 3 and r < 0.45 else "drone"
                e = Enemy(kind, col, row, row * 0.9 + col * 0.09, w)
                if side == "left":
                    e.p0, e.p1, e.p2 = V(-60, 90 + row * 40), V(WIDTH * 0.65, HEIGHT * 0.6), V(WIDTH * 0.2, HEIGHT * 0.35)
                elif side == "right":
                    e.p0, e.p1, e.p2 = V(WIDTH + 60, 90 + row * 40), V(WIDTH * 0.35, HEIGHT * 0.6), V(WIDTH * 0.8, HEIGHT * 0.35)
                else:
                    off = (col - self.cols / 2) * 30
                    e.p0 = V(WIDTH / 2 + off, -60)
                    e.p1 = V(WIDTH / 2 + random.choice((-1, 1)) * 320, HEIGHT * 0.55)
                    e.p2 = V(WIDTH / 2 + off, HEIGHT * 0.3)
                e.pos = V(e.p0)
                self.enemies.append(e)
        self.dive_t = 3.5
        self.show_banner(f"WAVE {w}", CYAN, 1.8)
        self.sfx.play("wave")

    def update_waves(self, dt):
        if self.intermission > 0:
            self.intermission -= dt
            self.warp += (6.0 - self.warp) * min(1.0, dt * 2)
            if self.intermission <= 0:
                self.start_wave()
            return
        self.warp += (1.0 - self.warp) * min(1.0, dt * 2)

        if self.boss is None:
            self.dive_t -= dt
            if self.dive_t <= 0:
                self.dive_t = max(0.6, 3.2 - self.wave * 0.18)
                ready = [e for e in self.enemies if e.state == "form" and not e.temp]
                for _ in range(1 + (self.wave >= 6) + (self.wave >= 12)):
                    if not ready:
                        break
                    kam = [e for e in ready if e.kind == "kamikaze"]
                    e = random.choice(kam) if kam and random.random() < 0.6 else random.choice(ready)
                    ready.remove(e)
                    e.start_dive(self)
            self.ufo_t -= dt
            if self.ufo_t <= 0 and self.ufo is None:
                self.ufo = Ufo()
                self.ufo_t = random.uniform(15, 25)
                self.sfx.play("ufo")

        if not self.enemies and self.boss is None and self.boss_die_t <= 0:
            bonus = 0 if self.wave_hit else 1000 * self.wave
            self.score += bonus
            if self.mode == "time":
                self.time_left += 10
            if bonus:
                self.show_banner(f"PERFECT WAVE!  +{bonus:,}", GOLD, 2.4)
            else:
                self.show_banner(f"WAVE {self.wave} CLEAR", GOLD, 2.0)
            self.intermission = 2.6

    def boss_phase_change(self, phase):
        self.show_banner(f"PHASE {phase}", RED, 1.4)
        self.rings.append(Ring(self.boss.pos, 400, RED, 0.6, 10))
        self.add_shake(16)
        self.convert_bullets()
        self.sfx.play("boss")

    def convert_bullets(self):
        """Turn every enemy bullet into score sparkles."""
        for b in self.ebullets:
            self.particles.append(Particle(b.pos, V(0, -60), 0.5, GOLD, 4))
            self.score += 10
        self.ebullets.clear()

    # -- player actions --------------------------------------------------------------
    def fire(self):
        p = self.player
        if self.owner_overdrive and len(self.shots) >= 120:
            return
        if self.owner_overdrive:
            p.fire_cd = 0.055
        else:
            p.fire_cd = 0.085 if p.rapid > 0 else 0.15
        for dx, ang in WEAPONS[p.weapon]:
            a = math.radians(ang)
            self.shots.append(Shot(p.pos + V(dx, -22), V(math.sin(a), -math.cos(a)) * 900))
        if p.weapon >= 5 and p.missile_cd <= 0:
            p.missile_cd = 0.18 if self.owner_overdrive else 0.55
            for side in (-1, 1):
                self.shots.append(Shot(p.pos + V(side * 20, -5), V(side * 260, -200), 2, True))
        self.particles.append(Particle(p.pos + V(0, -30), V(0, -40), 0.07, WHITE, 9))
        self.sfx.play("shoot")

    def bomb(self):
        p = self.player
        if self.state != "playing" or not p.alive or p.bombs <= 0:
            return
        p.bombs -= 1
        p.invuln = max(p.invuln, 1.5)
        self.convert_bullets()
        self.lasers.clear()
        for e in list(self.enemies):
            if e.active and not e.dead:
                self.damage_enemy(e, 6)
        if self.ufo:
            self.damage_ufo(5)
        if self.boss and self.boss.state == "fight":
            self.damage_boss(25)
        self.rings.append(Ring(p.pos, 900, WHITE, 0.7, 18))
        self.rings.append(Ring(p.pos, 600, CYAN, 0.55, 12))
        self.flash = 230
        self.add_shake(24)
        self.hitstop = 0.08
        self.sfx.play("bomb")

    # -- damage ------------------------------------------------------------------------
    def add_chain(self):
        self.chain += 1
        self.chain_t = 1.6
        self.max_chain = max(self.max_chain, self.chain)

    def damage_enemy(self, e, dmg):
        e.hp -= dmg
        e.flash = 0.07
        self.sfx.play("hit")
        if e.hp > 0:
            self.burst(e.pos, WHITE, 3, 160, 3, 0.25)
            return
        e.dead = True
        if e.temp:
            self.explosion(e.pos, RED)
            return
        self.kills += 1
        self.add_chain()
        diving = e.state == "dive"
        pts = e.score * self.mult * (2 if diving else 1)
        self.score += pts
        self.texts.append(FloatText(e.pos, f"{pts}" + (" DIVE!" if diving else ""), GOLD if diving else WHITE))
        col = ETYPES[e.kind]["color"] or ORANGE
        self.explosion(e.pos, col, e.kind == "tank")
        chance = 0.25 if e.kind == "tank" else 0.06
        if random.random() < chance:
            self.drop_pickup(e.pos)

    def damage_ufo(self, dmg):
        u = self.ufo
        u.hp -= dmg
        u.flash = 0.08
        if u.hp <= 0:
            u.dead = True
            pts = random.choice((300, 500, 800, 1000, 1500)) * self.mult
            self.score += pts
            self.texts.append(FloatText(u.pos, f"UFO {pts:,}!", GREEN, F_MED, 1.4))
            self.explosion(u.pos, GREEN, True)
            self.drop_pickup(u.pos)

    def damage_boss(self, dmg):
        b = self.boss
        if b.state != "fight":
            return
        b.hp -= dmg
        b.flash = 0.05
        self.score += 5 * dmg
        if b.hp <= 0:
            b.state = "dying"
            self.boss_die_t = 2.0
            self.slowmo = 2.0
            self.lasers.clear()
            self.convert_bullets()
            for e in self.enemies:
                if e.temp:
                    e.dead = True

    def update_boss_death(self, dt):
        b = self.boss
        self.boss_die_t -= dt
        if random.random() < 0.5:
            pos = b.pos + V(random.uniform(-90, 90), random.uniform(-70, 70))
            self.explosion(pos, random.choice((MAGENTA, ORANGE, WHITE)))
        if self.boss_die_t <= 0:
            pts = 5000 * b.number * self.mult
            self.score += pts
            self.texts.append(FloatText(b.pos, f"+{pts:,}", GOLD, F_BIG, 2.0))
            for _ in range(3):
                self.explosion(b.pos + V(random.uniform(-40, 40), random.uniform(-40, 40)), MAGENTA, True)
            self.rings.append(Ring(b.pos, 700, MAGENTA, 1.0, 16))
            self.flash = 255
            self.add_shake(26)
            for k in ("P", "B", "1UP" if b.number % 2 == 0 else "S"):
                self.pickups.append(Pickup(k, b.pos))
            self.show_banner("BOSS DESTROYED!", GOLD, 2.6)
            self.boss = None

    def drop_pickup(self, pos):
        kinds, weights = zip(*PICKUP_WEIGHTS)
        self.pickups.append(Pickup(random.choices(kinds, weights)[0], pos))

    def collect(self, kind):
        p = self.player
        col, label = PICKUPS[kind]
        if kind == "P":
            if p.weapon < 5:
                p.weapon += 1
                label = f"WEAPON LV {p.weapon}" + ("  +MISSILES" if p.weapon == 5 else "")
            else:
                self.score += 1000
                label = "MAX POWER +1,000"
        elif kind == "S":
            p.shield = max(p.shield, 12.0)
        elif kind == "B":
            p.bombs = max(p.bombs, min(5, p.bombs + 1))
        elif kind == "R":
            p.rapid = max(p.rapid, 8.0)
        elif kind == "1UP":
            p.lives = max(p.lives, min(9, p.lives + 1))
            self.sfx.play("oneup")
        self.texts.append(FloatText(p.pos + V(0, -40), label, col, F_MED, 1.2))
        self.rings.append(Ring(p.pos, 70, col, 0.35, 4))
        self.sfx.play("power")

    def hurt_player(self):
        p = self.player
        if not p.alive or p.invuln > 0 or self.god:
            return
        if p.shield > 0:
            p.shield = 0.0
            p.invuln = 1.0
            self.rings.append(Ring(p.pos, 130, CYAN, 0.4, 6))
            self.ebullets = [b for b in self.ebullets if b.pos.distance_to(p.pos) > 130]
            self.sfx.play("shield")
            return
        p.alive = False
        p.lives -= 1
        p.weapon = max(1, p.weapon - 1)
        p.rapid = 0.0
        self.wave_hit = True
        self.chain = 0
        self.explosion(p.pos, CYAN, True)
        self.burst(p.pos, WHITE, 40, 600, 6, 1.0)
        self.flash = 160
        self.hitstop = 0.1
        self.sfx.play("die")
        self.ebullets = [b for b in self.ebullets if b.pos.distance_to(p.pos) > 200]
        if p.lives <= 0:
            self.end_game()
        else:
            p.respawn_t = 1.3

    def end_game(self):
        self.player.alive = False
        self.state = "dying"
        self.dying_t = 2.2
        self.slowmo = 1.6
        if self.score > self.best[self.mode]:
            self.best[self.mode] = self.score
            self.new_best = True
        self.save()

    # -- input ----------------------------------------------------------------------------
    def handle_event(self, ev):
        if ev.type == pygame.KEYDOWN:
            k = ev.key
            mods = getattr(ev, "mod", 0) | pygame.key.get_mods()
            owner_shortcut = (
                k == pygame.K_o
                and mods & pygame.KMOD_CTRL
                and mods & pygame.KMOD_SHIFT
            )
            admin_shortcut = (
                k == pygame.K_a
                and mods & pygame.KMOD_CTRL
                and mods & pygame.KMOD_SHIFT
            )
            if self.owner_open:
                if owner_shortcut or admin_shortcut or k == pygame.K_ESCAPE:
                    self.owner_open = False
                elif pygame.K_1 <= k <= pygame.K_8:
                    self.run_owner_action(k - pygame.K_1)
                return None
            if admin_shortcut:
                if self.state == "admin":
                    self.close_admin()
                else:
                    self.open_admin()
                return None
            if self.state == "admin" and owner_shortcut:
                self.owner_open = True
                return None
            if k == pygame.K_F10:
                self.open_admin()
            elif k == self.secret_code[self.secret_progress]:
                self.secret_progress += 1
                if self.secret_progress == len(self.secret_code):
                    self.secret_progress = 0
                    self.open_admin()
            else:
                self.secret_progress = 1 if k == self.secret_code[0] else 0
            if k == pygame.K_m:
                self.sfx.enabled = not self.sfx.enabled
            elif k == pygame.K_e:
                self.skin = not self.skin and self.sprites.bullet is not None
            elif k == pygame.K_F1:
                self.cheats = not self.cheats
                if not self.cheats:
                    self.god = False
            if self.state == "admin":
                if k in (pygame.K_ESCAPE, pygame.K_q):
                    self.close_admin()
                elif k in (pygame.K_UP, pygame.K_w):
                    self.admin_sel = (self.admin_sel - 1) % len(self.admin_options())
                elif k in (pygame.K_DOWN, pygame.K_s):
                    self.admin_sel = (self.admin_sel + 1) % len(self.admin_options())
                elif k in (pygame.K_RETURN, pygame.K_SPACE):
                    self.run_admin_action(self.admin_sel)
            elif self.state == "menu":
                if k in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN, pygame.K_a, pygame.K_d):
                    self.menu_sel = 1 - self.menu_sel
                elif k == pygame.K_1:
                    self.start("endless")
                elif k == pygame.K_2:
                    self.start("time")
                elif k in (pygame.K_RETURN, pygame.K_SPACE):
                    self.start(("endless", "time")[self.menu_sel])
                elif k == pygame.K_ESCAPE:
                    return "quit"
            elif self.state == "playing":
                if k in (pygame.K_ESCAPE, pygame.K_p):
                    self.state = "paused"
                elif k in (pygame.K_b, pygame.K_x):
                    self.bomb()
                elif self.cheats and k == pygame.K_F2:
                    self.player.weapon = min(5, self.player.weapon + 1)
                elif self.cheats and k == pygame.K_F3:
                    self.time_left += 10
                elif self.cheats and k == pygame.K_F4:
                    self.god = not self.god
            elif self.state == "paused":
                if k in (pygame.K_ESCAPE, pygame.K_p):
                    self.state = "playing"
                elif k == pygame.K_r:
                    self.start(self.mode)
                elif k == pygame.K_q:
                    self.state = "menu"
            elif self.state == "gameover" and self.over_t > 1.0:
                if k in (pygame.K_r, pygame.K_RETURN, pygame.K_SPACE):
                    self.start(self.mode)
                elif k == pygame.K_ESCAPE:
                    self.state = "menu"
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            if self.owner_open:
                for i, r in enumerate(self.owner_rects()):
                    if r.collidepoint(ev.pos):
                        self.run_owner_action(i)
                        break
            elif self.state == "admin":
                for i, r in enumerate(self.admin_rects()):
                    if r.collidepoint(ev.pos):
                        self.run_admin_action(i)
            elif self.state == "menu":
                for i, r in enumerate(self.menu_rects()):
                    if r.collidepoint(ev.pos):
                        self.start(("endless", "time")[i])
        elif ev.type == getattr(pygame, "WINDOWFOCUSLOST", -1) and self.state == "playing":
            self.state = "paused"
        return None

    def start(self, mode):
        self.reset(mode)
        self.state = "playing"

    def open_admin(self):
        if self.state != "admin":
            self.admin_return_state = self.state
            self.state = "admin"

    def close_admin(self):
        if self.state == "admin":
            self.state = self.admin_return_state

    def admin_options(self):
        return (
            ("God mode", "Toggle invulnerability"),
            ("Max weapon", "Set weapon level to 5"),
            ("Add life", "Restore one player life"),
            ("Add bomb", "Add one screen-clearing bomb"),
            ("Add time", "+30 seconds in Time Attack"),
            ("Clear threats", "Remove bullets and boss beams"),
            ("Eliminate enemies", "Destroy all enemies and the boss"),
            ("Spawn boss", "Replace the current wave with a boss"),
            ("Close panel", "Return to the game"),
        )

    def run_admin_action(self, index):
        options = self.admin_options()
        if index < 0 or index >= len(options):
            return
        name = options[index][0]
        p = self.player
        if name == "God mode":
            self.god = not self.god
        elif name == "Max weapon":
            p.weapon = 5
        elif name == "Add life":
            p.lives = min(99, p.lives + 1)
            p.alive = True
        elif name == "Add bomb":
            p.bombs = min(99, p.bombs + 1)
        elif name == "Add time":
            self.time_left = min(9999, self.time_left + 30)
        elif name == "Clear threats":
            self.ebullets = []
            self.lasers = []
        elif name == "Eliminate enemies":
            for enemy in self.enemies:
                enemy.dead = True
            if self.boss is not None:
                self.damage_boss(self.boss.hp)
        elif name == "Spawn boss":
            self.enemies = []
            self.ebullets = []
            self.lasers = []
            self.ufo = None
            self.intermission = 0.0
            self.boss = Boss(max(1, (self.wave // 5) + 1))
            self.show_banner("ADMIN BOSS SPAWN", MAGENTA, 2.0)
        elif name == "Close panel":
            self.close_admin()

    def owner_options(self):
        return (
            ("OVERDRIVE", "Toggle rapid fire and missile spam"),
            ("OVERLORD BUILD", "God mode, max weapon, lives and bombs"),
            ("ARENA WIPE", "Erase all enemies, boss and hostile fire"),
            ("MILLIONAIRE", "Add 1,000,000 score"),
            ("BOSS RUSH", "Jump straight to the next boss wave"),
            ("TIME VAULT", "Add 120 seconds to the clock"),
            ("MAX COMBO", "Set chain to 99 and max multiplier"),
            ("GOD MODE", "Toggle invulnerability"),
        )

    def run_owner_action(self, index):
        options = self.owner_options()
        if not 0 <= index < len(options):
            return
        p = self.player
        name = options[index][0]
        if name == "OVERDRIVE":
            self.owner_overdrive = not self.owner_overdrive
            if self.owner_overdrive:
                p.weapon = 5
        elif name == "OVERLORD BUILD":
            self.god = True
            self.owner_overdrive = True
            p.weapon = 5
            p.lives = 99
            p.bombs = 99
            p.alive = True
            p.rapid = 9999
            p.shield = 9999
        elif name == "ARENA WIPE":
            self.enemies.clear()
            self.ebullets.clear()
            self.lasers.clear()
            self.ufo = None
            self.boss = None
            self.boss_die_t = 0.0
            self.show_banner("OWNER WIPE", GOLD, 2.0)
        elif name == "MILLIONAIRE":
            self.score += 1_000_000
            self.best[self.mode] = max(self.best[self.mode], self.score)
        elif name == "BOSS RUSH":
            self.enemies.clear()
            self.ebullets.clear()
            self.lasers.clear()
            self.ufo = None
            self.boss = None
            self.boss_die_t = 0.0
            self.wave = max(4, ((self.wave // 5) + 1) * 5 - 1)
            self.intermission = 0.0
            self.start_wave()
        elif name == "TIME VAULT":
            self.time_left = min(9999, self.time_left + 120)
        elif name == "MAX COMBO":
            self.chain = 99
            self.chain_t = 9999.0
            self.max_chain = max(self.max_chain, self.chain)
        elif name == "GOD MODE":
            self.god = not self.god
        self.show_banner(f"OWNER: {name}", GOLD, 2.0)

    # -- update -------------------------------------------------------------------------------
    def update(self, dt, move, firing, focus):
        self.t += dt
        self.bg_y = (self.bg_y + 18 * self.warp * dt) % (HEIGHT * 2)
        self.stars.update(dt, self.warp if self.state in ("playing", "dying") else 1.6)
        self.flash = max(0.0, self.flash - 600 * dt)
        if self.state == "gameover":
            self.over_t += dt
        if self.state not in ("playing", "dying"):
            return
        real = dt
        self.shake *= 0.86 ** (real * 60)
        if self.shake < 0.3:
            self.shake = 0.0
        self.offset = V(random.uniform(-1, 1), random.uniform(-1, 1)) * self.shake
        self.banner_t = max(0.0, self.banner_t - real)
        if self.hitstop > 0:
            self.hitstop -= real
            return
        if self.slowmo > 0:
            self.slowmo -= real
            dt *= 0.3
        self.time += dt
        p = self.player

        if self.state == "dying":
            self.dying_t -= real
            if self.dying_t <= 0:
                self.state = "gameover"
                self.over_t = 0.0
        else:
            if self.mode == "time":
                self.time_left -= dt
                if self.time_left <= 0:
                    self.time_left = 0
                    self.show_banner("TIME UP!", RED, 2.0)
                    self.end_game()
            self.update_player(dt, move, firing, focus)
            self.update_waves(dt)

        if self.chain_t > 0:
            self.chain_t -= dt
            if self.chain_t <= 0:
                self.chain = 0

        # enemies
        for e in self.enemies:
            e.update(self, dt)
            if p.alive and e.active and not e.dead:
                rr = e.r + 14
                if (e.pos - p.pos).length_squared() < rr * rr:
                    if p.invuln <= 0 and not self.god:
                        self.damage_enemy(e, 99)
                    self.hurt_player()
        if self.ufo:
            self.ufo.update(dt)
            if self.ufo.dead:
                self.ufo = None
        if self.boss:
            self.boss.update(self, dt)
            if self.boss.state == "dying":
                self.update_boss_death(dt)
            elif p.alive and self.boss.state == "fight" and self.boss.pos.distance_to(p.pos) < 70:
                self.hurt_player()

        # player shots
        for s in self.shots:
            s.update(self, dt)
            if s.dead:
                continue
            for e in self.enemies:
                if e.dead or not e.active:
                    continue
                if (e.pos - s.pos).length_squared() < (e.r + 6) ** 2:
                    s.dead = True
                    self.damage_enemy(e, s.dmg)
                    break
            if s.dead:
                continue
            if self.ufo and not self.ufo.dead and self.ufo.pos.distance_to(s.pos) < self.ufo.r:
                s.dead = True
                self.damage_ufo(s.dmg)
            elif self.boss and self.boss.state == "fight" and self.boss.pos.distance_to(s.pos) < self.boss.r:
                s.dead = True
                self.damage_boss(s.dmg)
                self.burst(s.pos, WHITE, 2, 150, 3, 0.2)
        self.shots = [s for s in self.shots if not s.dead]
        self.enemies = [e for e in self.enemies if not e.dead]

        # enemy bullets + grazing
        for b in self.ebullets:
            b.update(dt)
            if b.dead or not p.alive:
                continue
            d2 = (b.pos - p.pos).length_squared()
            if d2 < (b.r + p.hit_r) ** 2:
                b.dead = True
                self.hurt_player()
            elif not b.grazed and d2 < (b.r + 26) ** 2:
                b.grazed = True
                self.grazes += 1
                self.score += 20 * self.mult
                self.burst(b.pos, WHITE, 3, 120, 3, 0.2)
                self.sfx.play("graze")
        self.ebullets = [b for b in self.ebullets if not b.dead]

        for l in self.lasers:
            l.update(self, dt)
        self.lasers = [l for l in self.lasers if not l.dead]
        for pk in self.pickups:
            pk.update(self, dt)
        self.pickups = [pk for pk in self.pickups if not pk.dead]
        for group in (self.particles, self.texts, self.rings):
            for o in group:
                o.update(dt)
        self.particles = [o for o in self.particles if o.life > 0][-1500:]
        self.texts = [o for o in self.texts if o.life > 0][-60:]
        self.rings = [o for o in self.rings if o.life > 0]

    def update_player(self, dt, move, firing, focus):
        p = self.player
        if not p.alive:
            p.respawn_t -= dt
            if p.respawn_t <= 0 and p.lives > 0:
                p.alive = True
                p.pos = V(WIDTH / 2, HEIGHT - 90)
                p.vel = V()
                p.invuln = 2.5
            return
        p.focus = focus
        if move.length_squared() > 0:
            move = move.normalize()
        speed = 210 if focus else 430
        p.vel += (move * speed - p.vel) * min(1.0, dt * 16)
        p.pos += p.vel * dt
        p.pos.x = clamp(p.pos.x, 30, WIDTH - 30)
        p.pos.y = clamp(p.pos.y, HEIGHT * 0.42, HEIGHT - 36)
        p.invuln -= dt
        p.shield = max(0.0, p.shield - dt)
        p.rapid = max(0.0, p.rapid - dt)
        p.fire_cd -= dt
        p.missile_cd -= dt
        if firing and p.fire_cd <= 0:
            self.fire()
        for _ in range(2):
            self.particles.append(Particle(p.pos + V(random.uniform(-6, 6), 26),
                                           V(random.uniform(-30, 30), random.uniform(200, 340)),
                                           0.22, random.choice((ORANGE, YELLOW, (255, 90, 40))), 6, 0.95))

    # -- drawing ----------------------------------------------------------------------------------
    def draw_background(self, warp):
        if self.sprites.background:
            y = int(self.bg_y)
            screen.blit(self.sprites.background, (0, y))
            screen.blit(self.sprites.background, (0, y - HEIGHT * 2))
        else:
            screen.fill((6, 6, 22))
        self.stars.draw(screen, warp)

    def draw(self):
        if self.state == "menu" or (self.state == "admin" and self.admin_return_state == "menu"):
            self.draw_background(1.6)
            self.draw_menu()
            if self.state == "admin":
                self.draw_admin()
                if self.owner_open:
                    self.draw_owner()
            return
        # draw the world onto a canvas so screen shake moves everything at once
        canvas = self.canvas if hasattr(self, "canvas") else None
        if canvas is None:
            canvas = self.canvas = pygame.Surface((WIDTH, HEIGHT))
        global screen
        real_screen, screen = screen, canvas
        try:
            self.draw_background(self.warp)
            self.draw_world()
        finally:
            screen = real_screen
        screen.fill(BLACK)
        screen.blit(canvas, (int(self.offset.x), int(self.offset.y)))
        if self.flash > 0:
            self.white.set_alpha(int(self.flash))
            screen.blit(self.white, (0, 0))
        if self.state != "gameover":
            self.draw_hud()
        if self.state == "paused":
            self.draw_pause()
        elif self.state == "gameover":
            self.draw_gameover()
        if self.state == "admin":
            self.draw_admin()
            if self.owner_open:
                self.draw_owner()

    def draw_world(self):
        t = self.time
        top = self.boss.pos.y + 60 if self.boss else 0
        for l in self.lasers:
            l.draw(screen, top, t)
        for pk in self.pickups:
            pk.draw(screen)
        for e in self.enemies:
            e.draw(screen, self.sprites)
        if self.ufo:
            self.ufo.draw(screen, self.sprites)
        if self.boss:
            self.boss.draw(screen, self.sprites, t)
        skin = self.sprites.bullet if self.skin else None
        for s in self.shots:
            s.draw(screen, skin)
        self.draw_player()
        for b in self.ebullets:
            b.draw(screen)
        for r in self.rings:
            r.draw(screen)
        for pa in self.particles:
            pa.draw(screen)
        for tx in self.texts:
            tx.draw(screen)
        if self.banner_t > 0:
            k = self.banner_t / self.banner_max
            alpha = int(255 * clamp(k * 3, 0, 1))
            y = HEIGHT * 0.42 - 30 * (1 - min(1.0, (1 - k) * 6))
            col = self.banner_col
            if self.banner_text.startswith("!!") and int(self.t * 8) % 2:
                col = WHITE
            blit_text(screen, self.banner_text, F_BIG, col, (WIDTH / 2, y), "center", alpha=alpha)

    def draw_player(self):
        p = self.player
        if not p.alive:
            return
        if p.invuln > 0 and int(self.time * 20) % 2 == 0:
            return
        tilt = int(round(clamp(-p.vel.x / 430 * 14, -14, 14) / 2)) * 2
        img = self.sprites.player_tilt[tilt]
        glow(screen, (80, 160, 255), p.pos, 46, 0.35)
        screen.blit(img, img.get_rect(center=(int(p.pos.x), int(p.pos.y))))
        if p.shield > 0:
            r = 38 + int(2 * math.sin(self.time * 10))
            glow(screen, CYAN, p.pos, 56, 0.3)
            col = CYAN if p.shield > 2 or int(self.time * 10) % 2 else WHITE
            pygame.draw.circle(screen, col, (int(p.pos.x), int(p.pos.y)), r, 3)
        if p.focus:
            pygame.draw.circle(screen, WHITE, (int(p.pos.x), int(p.pos.y)), p.hit_r + 2)
            pygame.draw.circle(screen, RED, (int(p.pos.x), int(p.pos.y)), p.hit_r)
            pygame.draw.circle(screen, (255, 255, 255), (int(p.pos.x), int(p.pos.y)), 26, 1)

    def draw_hud(self):
        p = self.player
        blit_text(screen, f"{self.score:,}", F_BIG, WHITE, (18, 8))
        if self.mult > 1 or self.chain >= 3:
            col = GOLD if self.mult >= 4 else ORANGE
            blit_text(screen, f"x{self.mult}  CHAIN {self.chain}", F_SMALL, col, (20, 60))
            pygame.draw.rect(screen, col, (20, 84, 140 * clamp(self.chain_t / 1.6, 0, 1), 4))

        best = max(self.best[self.mode], self.score)
        blit_text(screen, f"HI {best:,}", F_SMALL, GREY, (WIDTH / 2, 10), "midtop")
        if self.mode == "time":
            col = RED if self.time_left < 20 and int(self.t * 4) % 2 else WHITE
            blit_text(screen, f"{int(self.time_left // 60)}:{int(self.time_left % 60):02d}", F_BIG, col, (WIDTH / 2, 30), "midtop")

        x = WIDTH - 20
        for i in range(min(p.lives, 9)):
            screen.blit(self.sprites.player_icon, (x - 26 * (i + 1), 12))
        for i in range(min(p.bombs, 9)):
            cx = x - 14 - 26 * i
            pygame.draw.circle(screen, (40, 10, 20), (cx, 54), 10)
            pygame.draw.circle(screen, RED, (cx, 54), 10, 2)
            blit_text(screen, "B", F_TINY, RED, (cx, 54), "center", shadow=False)

        # bottom-left: weapon power and buffs
        y = HEIGHT - 34
        blit_text(screen, "POWER", F_TINY, ORANGE, (18, y + 2))
        for i in range(5):
            r = pygame.Rect(76 + i * 22, y + 2, 18, 14)
            pygame.draw.rect(screen, ORANGE if i < p.weapon else (60, 40, 20), r, border_radius=3)
        bx = 200
        for label, tleft, col in (("RAPID", p.rapid, YELLOW), ("SHIELD", p.shield, CYAN)):
            if tleft > 0:
                blit_text(screen, f"{label} {tleft:.0f}", F_TINY, col, (bx, y + 2))
                bx += 90
        if self.god:
            blit_text(screen, "GOD MODE", F_TINY, RED, (bx, y + 2))
        blit_text(screen, f"WAVE {max(1, self.wave)}   GRAZE {self.grazes}", F_SMALL, CYAN, (WIDTH - 18, HEIGHT - 32), "topright")
        if self.cheats:
            blit_text(screen, "CHEATS ON (F2 power, F3 +10s, F4 god)", F_TINY, RED, (WIDTH / 2, HEIGHT - 22), "center")

        if self.boss and self.boss.state != "enter":
            b = self.boss
            w, bx2, by = 440, WIDTH / 2 - 220, 104 if self.mode == "time" else 58
            blit_text(screen, f"DREADNOUGHT MK-{b.number}   PHASE {b.phase}", F_TINY, MAGENTA, (WIDTH / 2, by - 2), "midbottom")
            pygame.draw.rect(screen, (40, 0, 25), (bx2, by, w, 12), border_radius=4)
            pygame.draw.rect(screen, MAGENTA, (bx2, by, w * max(0.0, b.hp / b.max_hp), 12), border_radius=4)
            pygame.draw.rect(screen, WHITE, (bx2, by, w, 12), 1, border_radius=4)

    def draw_title(self, y):
        for off, col in ((-4, MAGENTA), (4, CYAN)):
            img = F_HUGE.render("STARFALL", True, col)
            img.set_alpha(150)
            screen.blit(img, img.get_rect(center=(WIDTH / 2 + off, y)))
        img = F_HUGE.render("STARFALL", True, WHITE)
        screen.blit(img, img.get_rect(center=(WIDTH / 2, y)))
        blit_text(screen, "D  E  F  E  N  D  E  R", F_MED, CYAN, (WIDTH / 2, y + 58), "center")

    def menu_rects(self):
        w, h, gap = 280, 120, 40
        x0 = WIDTH / 2 - w - gap / 2
        return [pygame.Rect(x0 + i * (w + gap), 270, w, h) for i in range(2)]

    def admin_rects(self):
        w, h, gap_x, gap_y = 278, 108, 14, 12
        x0, y0 = (WIDTH - (w * 3 + gap_x * 2)) // 2, 166
        return [
            pygame.Rect(x0 + (i % 3) * (w + gap_x),
                        y0 + (i // 3) * (h + gap_y), w, h)
            for i in range(len(self.admin_options()))
        ]

    def owner_rects(self):
        x0, y0, w, h, gap_x, gap_y = 48, 150, 416, 96, 16, 16
        return [
            pygame.Rect(x0 + (i % 2) * (w + gap_x),
                        y0 + (i // 2) * (h + gap_y), w, h)
            for i in range(len(self.owner_options()))
        ]

    def draw_admin(self):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((2, 4, 14, 224))
        screen.blit(overlay, (0, 0))
        panel = pygame.Rect(26, 28, WIDTH - 52, HEIGHT - 56)
        pygame.draw.rect(screen, (8, 12, 30), panel, border_radius=22)
        pygame.draw.rect(screen, (38, 58, 91), panel, 1, border_radius=22)
        pygame.draw.line(screen, CYAN, (panel.x + 26, panel.y + 5),
                         (panel.right - 26, panel.y + 5), 3)

        blit_text(screen, "COMMAND DECK", F_BIG, WHITE, (WIDTH / 2, 48), "midtop")
        blit_text(screen, "STARFALL  /  ADMINISTRATION", F_TINY, CYAN,
                  (WIDTH / 2, 101), "midtop")
        blit_text(screen, "CTRL + SHIFT + A  close",
                  F_TINY, GREY, (panel.right - 24, panel.y + 20), "topright")

        mouse = pygame.mouse.get_pos()
        accents = (RED, CYAN, GREEN, ORANGE, GOLD, (90, 150, 255), PURPLE, MAGENTA, GREY)
        for i, (r, (title, desc), accent) in enumerate(
                zip(self.admin_rects(), self.admin_options(), accents)):
            if r.collidepoint(mouse):
                self.admin_sel = i
            selected = i == self.admin_sel
            fill = (19, 28, 51) if selected else (13, 20, 39)
            pygame.draw.rect(screen, fill, r, border_radius=13)
            pygame.draw.rect(screen, accent if selected else (38, 52, 78), r,
                             2 if selected else 1, border_radius=13)
            pygame.draw.rect(screen, accent, (r.x + 1, r.y + 14, 3, r.h - 28),
                             border_radius=2)
            pygame.draw.circle(screen, (30, 40, 65), (r.x + 31, r.centery), 16)
            pygame.draw.circle(screen, accent if selected else (80, 97, 126),
                               (r.x + 31, r.centery), 16, 1)
            blit_text(screen, f"{i + 1:02d}", F_TINY,
                      accent if selected else GREY, (r.x + 31, r.centery), "center")
            label = "GOD MODE: ON" if title == "God mode" and self.god else title
            blit_text(screen, label, F_SMALL, WHITE if selected else (205, 215, 232),
                      (r.x + 58, r.y + 25), shadow=False)
            blit_text(screen, desc, F_TINY, GREY, (r.x + 58, r.y + 57), shadow=False)

        status_rect = pygame.Rect(panel.x + 24, 540, panel.w - 48, 54)
        pygame.draw.rect(screen, (12, 19, 36), status_rect, border_radius=11)
        pygame.draw.rect(screen, (38, 58, 91), status_rect, 1, border_radius=11)
        status = (
            ("GOD", "ACTIVE" if self.god else "OFF", RED if self.god else GREY),
            ("WEAPON", f"{self.player.weapon} / 5", ORANGE),
            ("LIVES", str(self.player.lives), GREEN),
            ("BOMBS", str(self.player.bombs), CYAN),
        )
        slot_w = status_rect.w // len(status)
        for i, (label, value, color) in enumerate(status):
            cx = status_rect.x + slot_w * i + slot_w // 2
            blit_text(screen, label, F_TINY, GREY, (cx, status_rect.y + 8), "midtop")
            blit_text(screen, value, F_SMALL, color, (cx, status_rect.y + 27), "midtop")

        blit_text(screen, "W / S  select     ENTER  activate     CLICK  choose     ESC  close",
                  F_TINY, (155, 174, 205), (WIDTH / 2, 624), "center")

    def draw_owner(self):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((3, 2, 12, 225))
        screen.blit(overlay, (0, 0))
        panel = pygame.Rect(30, 40, 900, 640)
        pygame.draw.rect(screen, (24, 10, 38), panel, border_radius=20)
        pygame.draw.rect(screen, GOLD, panel, 4, border_radius=20)
        blit_text(screen, "SECRET OWNER PANEL", F_BIG, GOLD, (WIDTH / 2, 68), "midtop")
        blit_text(screen, "CTRL + SHIFT + O or ESC: back to Admin  |  Press 1-8 or click",
                  F_TINY, WHITE, (WIDTH / 2, 124), "center")

        mouse = pygame.mouse.get_pos()
        colors = (CYAN, MAGENTA, RED, GOLD, PURPLE, ORANGE, YELLOW, GREEN)
        for i, (rect, (title, desc), color) in enumerate(
                zip(self.owner_rects(), self.owner_options(), colors)):
            hover = rect.collidepoint(mouse)
            card = rect.move(0, -3) if hover else rect
            pygame.draw.rect(screen, (35, 22, 52), card, border_radius=12)
            pygame.draw.rect(screen, color, card, 3 if hover else 2, border_radius=12)
            blit_text(screen, f"{i + 1}. {title}", F_SMALL, color,
                      (card.x + 14, card.y + 13))
            blit_text(screen, desc, F_TINY, WHITE, (card.x + 14, card.y + 52))

        status = (f"OVERDRIVE {'ON' if self.owner_overdrive else 'OFF'}   "
                  f"GOD MODE {'ON' if self.god else 'OFF'}   "
                  f"SCORE {self.score:,}   WAVE {self.wave}")
        blit_text(screen, status, F_SMALL, GOLD, (WIDTH / 2, 620), "center")

    def draw_menu(self):
        t = self.t
        screen.blit(self.dim, (0, 0))
        self.draw_title(130 + math.sin(t * 2) * 6)
        img = self.sprites.player
        screen.blit(img, img.get_rect(center=(WIDTH / 2, 225 + math.sin(t * 3) * 5)))
        modes = (("1  ENDLESS", "3 lives. How far can you go?", "endless"),
                 ("2  TIME ATTACK", "2:00 on the clock, +10s per wave", "time"))
        mouse = pygame.mouse.get_pos()
        for i, (r, (title, desc, key)) in enumerate(zip(self.menu_rects(), modes)):
            if r.collidepoint(mouse):
                self.menu_sel = i
            sel = i == self.menu_sel
            col = CYAN if i == 0 else GOLD
            if sel:
                glow(screen, col, r.center, 170, 0.25)
            pygame.draw.rect(screen, (14, 16, 40), r, border_radius=14)
            pygame.draw.rect(screen, col, r, 4 if sel else 2, border_radius=14)
            blit_text(screen, title, F_MED, col, (r.centerx, r.y + 30), "center")
            blit_text(screen, desc, F_TINY, WHITE, (r.centerx, r.y + 62), "center")
            blit_text(screen, f"BEST {self.best[key]:,}", F_SMALL, GREY, (r.centerx, r.y + 92), "center")
        lines = [
            ("Arrows / WASD", "Move (you can fly up too)"),
            ("Space / Z  (hold)", "Fire"),
            ("Shift  (hold)", "Focus: slow + shows your tiny hitbox"),
            ("B / X", "Bomb: wipes all enemy bullets"),
            ("Graze bullets", "Fly close without getting hit for bonus points"),
            ("E  /  M  /  Esc", "Bullet skin  /  Mute  /  Pause"),
        ]
        y = 430
        for key, desc in lines:
            blit_text(screen, key, F_SMALL, YELLOW, (WIDTH / 2 - 20, y), "topright")
            blit_text(screen, desc, F_SMALL, WHITE, (WIDTH / 2 + 10, y))
            y += 28
        if int(t * 2) % 2 == 0:
            blit_text(screen, "ENTER / click a mode to launch", F_MED, CYAN, (WIDTH / 2, HEIGHT - 50), "center")

    def draw_pause(self):
        screen.blit(self.dim, (0, 0))
        blit_text(screen, "PAUSED", F_HUGE, WHITE, (WIDTH / 2, HEIGHT / 2 - 50), "center")
        blit_text(screen, "Esc / P resume      R restart      Q quit to menu", F_SMALL, CYAN,
                  (WIDTH / 2, HEIGHT / 2 + 30), "center")

    def draw_gameover(self):
        screen.blit(self.dim, (0, 0))
        k = min(1.0, self.over_t * 2)
        title = "TIME UP" if self.mode == "time" and self.time_left <= 0 else "GAME OVER"
        blit_text(screen, title, F_HUGE, RED, (WIDTH / 2, 140 - 40 * (1 - k)), "center", alpha=int(255 * k))
        rows = [("SCORE", f"{self.score:,}"), ("WAVE", str(self.wave)), ("KILLS", str(self.kills)),
                ("BEST CHAIN", str(self.max_chain)), ("GRAZES", str(self.grazes)),
                ("TIME", f"{int(self.time // 60)}:{int(self.time % 60):02d}")]
        y = 240
        for label, val in rows:
            blit_text(screen, label, F_MED, GREY, (WIDTH / 2 - 20, y), "topright")
            blit_text(screen, val, F_MED, WHITE, (WIDTH / 2 + 20, y))
            y += 38
        if self.new_best:
            if int(self.t * 3) % 2 == 0:
                blit_text(screen, "NEW HIGH SCORE!", F_BIG, GOLD, (WIDTH / 2, y + 30), "center")
        else:
            blit_text(screen, f"High score: {self.best[self.mode]:,}", F_SMALL, GOLD, (WIDTH / 2, y + 30), "center")
        if self.over_t > 1.0:
            blit_text(screen, "R / ENTER to play again      ESC for menu", F_SMALL, CYAN,
                      (WIDTH / 2, HEIGHT - 60), "center")


# ================================================================ main loop
def main():
    game = Game()
    running = True
    while running:
        dt = min(clock.tick(FPS) / 1000.0, 1 / 30)
        for event in pygame.event.get():
            if event.type == pygame.QUIT or game.handle_event(event) == "quit":
                running = False
        keys = pygame.key.get_pressed()
        move = V((keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a]),
                 (keys[pygame.K_DOWN] or keys[pygame.K_s]) - (keys[pygame.K_UP] or keys[pygame.K_w]))
        firing = keys[pygame.K_SPACE] or keys[pygame.K_z] or keys[pygame.K_j]
        focus = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
        game.update(dt, move, firing, focus)
        game.draw()
        pygame.display.flip()
    game.save()
    pygame.quit()


if __name__ == "__main__":
    main()
