#!/usr/bin/env python3
"""
NEON BRAWL ARENA
================
A heavily upgraded top-down arena shooter built with pygame.

Controls
  WASD / Arrows ........ move
  Mouse ................ aim
  Left click (hold) .... shoot  (ammo bar auto-reloads)
  Right click / Space .. SUPER  (charge it by dealing damage)
  Shift ................ dash   (you're invincible mid-dash; dodge through bullets!)
  1 / 2 / 3 / click .... pick an upgrade on level-up
  P / Esc .............. pause          M ..... mute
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

WIDTH, HEIGHT = 1100, 700
WORLD_W, WORLD_H = 2600, 1800
FPS = 60

screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Neon Brawl Arena")
clock = pygame.time.Clock()


def make_font(size, bold=True):
    return pygame.font.SysFont("arial,helvetica,dejavusans", size, bold=bold)


F_TINY, F_SMALL, F_MED, F_BIG, F_HUGE = (make_font(s) for s in (14, 18, 26, 48, 86))

SAVE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "neon_brawl_save.json")

# ---------------------------------------------------------------- colours
WHITE = (255, 255, 255)
BLACK = (8, 8, 16)
CYAN = (0, 230, 255)
YELLOW = (255, 220, 40)
RED = (255, 60, 80)
ORANGE = (255, 150, 40)
PURPLE = (170, 90, 255)
PINK = (255, 80, 200)
LIME = (140, 255, 80)
GREEN = (60, 230, 110)
BLUE = (60, 140, 255)
MAGENTA = (255, 40, 160)
GOLD = (255, 200, 60)
GREY = (120, 130, 160)


# ---------------------------------------------------------------- helpers
def clamp(x, a, b):
    return a if x < a else b if x > b else x


def lighten(c, amt=60):
    return tuple(min(255, v + amt) for v in c)


def darken(c, amt=60):
    return tuple(max(0, v - amt) for v in c)


def safe_norm(v):
    length = v.length()
    return v / length if length > 1e-6 else V(1, 0)


def polygon_points(center, radius, sides, rot):
    return [(center[0] + math.cos(rot + i * math.tau / sides) * radius,
             center[1] + math.sin(rot + i * math.tau / sides) * radius) for i in range(sides)]


def star_points(center, r_out, r_in, points, rot):
    pts = []
    for i in range(points * 2):
        r = r_out if i % 2 == 0 else r_in
        a = rot + i * math.pi / points
        pts.append((center[0] + math.cos(a) * r, center[1] + math.sin(a) * r))
    return pts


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


def wrap_text(s, font, width):
    words, lines, cur = s.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if font.size(test)[0] <= width:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


_GLOW = {}


def glow(surf, color, pos, radius, strength=0.55):
    """Additive radial glow (cached per colour/size)."""
    radius = max(2, int(radius))
    key = (color, radius, strength)
    g = _GLOW.get(key)
    if g is None:
        g = pygame.Surface((radius * 2, radius * 2))
        g.fill((0, 0, 0))
        for i in range(radius, 0, -1):
            k = (1 - i / radius) ** 1.8 * strength
            pygame.draw.circle(g, (int(color[0] * k), int(color[1] * k), int(color[2] * k)),
                               (radius, radius), i)
        _GLOW[key] = g
    surf.blit(g, (pos[0] - radius, pos[1] - radius), special_flags=pygame.BLEND_RGB_ADD)


_SHADOW = {}


def draw_shadow(surf, pos, r):
    r = max(2, int(r))
    s = _SHADOW.get(r)
    if s is None:
        s = pygame.Surface((r * 2, r), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (0, 0, 0, 90), s.get_rect())
        _SHADOW[r] = s
    surf.blit(s, (pos[0] - r, pos[1] + r * 0.55))


# ---------------------------------------------------------------- sound (synthesised, no files needed)
class Sfx:
    def __init__(self):
        self.sounds = {}
        self.enabled = True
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
            "shoot": t(900, 0.07, "square", -500, 0.07),
            "hit": t(2500, 0.05, "noise", 0, 0.10),
            "crit": t(1400, 0.09, "square", -800, 0.10),
            "explode": t(900, 0.35, "noise", -700, 0.30),
            "hurt": t(220, 0.25, "saw", -150, 0.22),
            "dash": t(400, 0.15, "sine", 600, 0.20),
            "super": t(80, 0.6, "saw", 600, 0.25),
            "pickup": t(1200, 0.05, "sine", 600, 0.10),
            "power": t(500, 0.3, "square", 900, 0.13),
            "level": t(600, 0.45, "square", 1200, 0.14),
            "wave": t(300, 0.5, "sine", 500, 0.22),
            "eshoot": t(500, 0.08, "saw", -200, 0.06),
            "boss": t(60, 1.0, "saw", 40, 0.30),
            "empty": t(200, 0.04, "square", 0, 0.05),
            "shield": t(1500, 0.15, "sine", -900, 0.15),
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
            v = int(clamp(s * env * vol, -1.0, 1.0) * 32767)
            buf.extend([v] * self.channels)
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def play(self, name):
        if self.enabled and name in self.sounds:
            self.sounds[name].play()

    def toggle(self):
        self.enabled = not self.enabled
        if not self.enabled:
            pygame.mixer.stop()


# ---------------------------------------------------------------- small effect objects
class Particle:
    __slots__ = ("pos", "vel", "life", "max_life", "color", "size", "drag")

    def __init__(self, pos, vel, life, color, size, drag=0.9):
        self.pos, self.vel = V(pos), V(vel)
        self.life = self.max_life = life
        self.color, self.size, self.drag = color, size, drag

    def update(self, dt):
        self.pos += self.vel * dt
        self.vel *= self.drag ** (dt * 60)
        self.life -= dt

    def draw(self, surf, view):
        r = self.size * self.life / self.max_life
        if r >= 0.5:
            pygame.draw.circle(surf, self.color, (int(self.pos.x - view.x), int(self.pos.y - view.y)),
                               max(1, int(r)))


class FloatText:
    def __init__(self, pos, s, color, font=None, life=0.8):
        self.pos = V(pos)
        self.vel = V(random.uniform(-40, 40), -110)
        self.life = self.max_life = life
        font = font or F_SMALL
        self.img = font.render(s, True, color)
        self.shadow = font.render(s, True, (0, 0, 0))

    def update(self, dt):
        self.pos += self.vel * dt
        self.vel.y += 160 * dt
        self.life -= dt

    def draw(self, surf, view):
        a = int(255 * clamp(self.life / self.max_life * 2, 0, 1))
        self.img.set_alpha(a)
        self.shadow.set_alpha(a)
        r = self.img.get_rect(center=(int(self.pos.x - view.x), int(self.pos.y - view.y)))
        surf.blit(self.shadow, r.move(2, 2))
        surf.blit(self.img, r)


class Ring:
    def __init__(self, pos, max_r, color, life=0.4, width=5):
        self.pos, self.max_r, self.color = V(pos), max_r, color
        self.life = self.max_life = life
        self.width = width

    def update(self, dt):
        self.life -= dt

    def draw(self, surf, view):
        k = 1 - max(0.0, self.life) / self.max_life
        r = int(self.max_r * (1 - (1 - k) ** 3))
        w = max(1, int(self.width * (1 - k) + 1))
        if r > w:
            pygame.draw.circle(surf, self.color, (int(self.pos.x - view.x), int(self.pos.y - view.y)), r, w)


class Bullet:
    __slots__ = ("pos", "vel", "dmg", "r", "color", "pierce", "life", "crit", "hit", "dead")

    def __init__(self, pos, vel, dmg, r, color, pierce=0, life=1.0, crit=False):
        self.pos, self.vel = V(pos), V(vel)
        self.dmg, self.r, self.color = dmg, int(r), color
        self.pierce, self.life, self.crit = pierce, life, crit
        self.hit = set()
        self.dead = False

    def update(self, dt):
        self.pos += self.vel * dt
        self.life -= dt
        if self.life <= 0:
            self.dead = True

    def draw(self, surf, view):
        x, y = self.pos.x - view.x, self.pos.y - view.y
        if not (-40 < x < WIDTH + 40 and -40 < y < HEIGHT + 40):
            return
        tail = (x - self.vel.x * 0.035, y - self.vel.y * 0.035)
        pygame.draw.line(surf, darken(self.color, 80), tail, (x, y), max(2, self.r))
        glow(surf, self.color, (x, y), self.r * 3, 0.5)
        pygame.draw.circle(surf, self.color, (int(x), int(y)), self.r)
        pygame.draw.circle(surf, WHITE, (int(x), int(y)), max(2, self.r // 2))


POWER_INFO = {
    "heal": (GREEN, "+", "HEAL"),
    "rapid": (YELLOW, "R", "RAPID FIRE"),
    "shield": (CYAN, "S", "SHIELD"),
    "speed": (LIME, ">", "SPEED"),
    "bomb": (RED, "B", "BOMB"),
}
POWER_WEIGHTS = [("heal", 4), ("rapid", 3), ("shield", 2), ("speed", 3), ("bomb", 1)]


class Pickup:
    def __init__(self, kind, pos, value=1):
        self.kind, self.pos, self.value = kind, V(pos), value
        a = random.uniform(0, math.tau)
        self.vel = V(math.cos(a), math.sin(a)) * random.uniform(60, 240)
        self.life = 9999.0 if kind == "xp" else 14.0
        self.dead = False
        self.seed = random.uniform(0, 6)

    def update(self, g, dt):
        p = g.player
        self.vel *= 0.9 ** (dt * 60)
        to = p.pos - self.pos
        d = to.length()
        magnet = 70
        if self.kind == "xp":
            magnet = 99999 if g.intermission > 0 else p.magnet
        if p.alive and 0 < d < magnet:
            self.vel += to / d * 2600 * dt
            if self.vel.length() > 950:
                self.vel.scale_to_length(950)
        self.pos += self.vel * dt
        self.life -= dt
        if self.life <= 0:
            self.dead = True
        elif p.alive and d < p.r + 12:
            self.dead = True
            g.collect(self)

    def draw(self, surf, view, t):
        x, y = self.pos.x - view.x, self.pos.y - view.y
        if not (-30 < x < WIDTH + 30 and -30 < y < HEIGHT + 30):
            return
        if self.kind == "xp":
            s = 5 + min(4, self.value)
            glow(surf, CYAN, (x, y), 14, 0.4)
            pts = [(x, y - s), (x + s * 0.7, y), (x, y + s), (x - s * 0.7, y)]
            pygame.draw.polygon(surf, (120, 240, 255), pts)
            pygame.draw.polygon(surf, WHITE, pts, 1)
            return
        if self.life < 3 and int(t * 10) % 2:
            return
        col, ch, _ = POWER_INFO[self.kind]
        y += math.sin(t * 4 + self.seed) * 4
        glow(surf, col, (x, y), 32, 0.55)
        pygame.draw.circle(surf, (20, 20, 35), (int(x), int(y)), 15)
        pygame.draw.circle(surf, col, (int(x), int(y)), 15, 3)
        blit_text(surf, ch, F_SMALL, col, (x, y), "center", shadow=False)


# ---------------------------------------------------------------- enemies
KINDS = {
    #             hp    speed  r   colour    score xp dmg  sides (0=circle, -1=star)
    "grunt":    dict(hp=28, speed=135, r=16, color=RED, score=10, xp=1, dmg=12, sides=0),
    "mini":     dict(hp=10, speed=195, r=10, color=LIME, score=5, xp=1, dmg=8, sides=0),
    "shooter":  dict(hp=24, speed=110, r=16, color=ORANGE, score=15, xp=2, dmg=10, sides=3),
    "dasher":   dict(hp=34, speed=115, r=15, color=PINK, score=20, xp=2, dmg=18, sides=4),
    "splitter": dict(hp=60, speed=85, r=23, color=LIME, score=25, xp=3, dmg=14, sides=6),
    "tank":     dict(hp=150, speed=60, r=30, color=PURPLE, score=45, xp=6, dmg=26, sides=8),
    "boss":     dict(hp=900, speed=75, r=62, color=MAGENTA, score=600, xp=40, dmg=30, sides=-1),
}


class Marker:
    """Telegraphs a spawn so enemies never pop in on top of you unannounced."""

    def __init__(self, kind, pos):
        self.kind, self.pos = kind, V(pos)
        self.t = self.max_t = 1.8 if kind == "boss" else 0.9

    def draw(self, surf, view, time):
        d = KINDS[self.kind]
        c, r = d["color"], d["r"]
        x, y = int(self.pos.x - view.x), int(self.pos.y - view.y)
        k = self.t / self.max_t
        pygame.draw.circle(surf, c, (x, y), int(r + 50 * k), 2)
        s = r * 0.7
        pygame.draw.line(surf, c, (x - s, y - s), (x + s, y + s), 3)
        pygame.draw.line(surf, c, (x - s, y + s), (x + s, y - s), 3)
        if int(time * 14) % 2:
            glow(surf, c, (x, y), r * 2, 0.4)


class Enemy:
    def __init__(self, kind, pos, wave):
        d = KINDS[kind]
        scale = 1 + 0.6 * (max(1, wave // 5) - 1) if kind == "boss" else 1 + 0.12 * (wave - 1)
        self.kind = kind
        self.pos = V(pos)
        self.max_hp = self.hp = d["hp"] * scale
        self.speed = d["speed"] * (1 + 0.015 * (wave - 1))
        self.r, self.color, self.sides = d["r"], d["color"], d["sides"]
        self.score, self.xp = d["score"], d["xp"]
        self.dmg = d["dmg"] * (1 + 0.04 * (wave - 1))
        self.flash = 0.0
        self.timer = random.uniform(0.8, 1.8)
        self.state, self.state_t, self.sub, self.angle = "move", 0.0, 0.0, 0.0
        self.rot = random.uniform(0, math.tau)
        self.knock = V()
        self.dash_dir = V(1, 0)
        self.face = V(1, 0)
        self.strafe = random.choice((-1, 1))
        self.dead = False
        self.spawn_k = 0.0

    # -- behaviour -----------------------------------------------------
    def update(self, g, dt):
        p = g.player
        to_p = p.pos - self.pos
        dist = to_p.length()
        dirp = to_p / dist if dist > 1e-6 else V(1, 0)
        self.face = dirp
        self.flash = max(0.0, self.flash - dt)
        self.spawn_k = min(1.0, self.spawn_k + dt * 4)
        self.rot += dt * (0.6 if self.kind == "tank" else 2.0)
        hidden = (p.in_bush and dist > 230) or not p.alive
        k = self.kind

        if not p.alive:
            move = V(math.cos(self.rot), math.sin(self.rot)) * self.speed * 0.3
        elif k in ("grunt", "mini", "splitter", "tank"):
            move = dirp * self.speed
        elif k == "shooter":
            move = V()
            if dist > 340:
                move = dirp * self.speed
            elif dist < 240:
                move = -dirp * self.speed
            move += V(-dirp.y, dirp.x) * self.strafe * self.speed * 0.6
            self.timer -= dt
            if self.timer <= 0 and not hidden and dist < 650:
                self.timer = random.uniform(1.3, 2.0)
                lead = p.pos + p.vel * (dist / 420) * 0.6          # leads its shots!
                d = safe_norm(lead - self.pos)
                g.enemy_shoot(self.pos + d * self.r, d * 420, self.dmg * 0.8, 7, ORANGE)
                g.sfx.play("eshoot")
        elif k == "dasher":
            move = V()
            if self.state == "move":
                move = dirp * self.speed
                self.timer -= dt
                if dist < 330 and self.timer <= 0 and not hidden:
                    self.state, self.state_t = "windup", 0.55
            elif self.state == "windup":
                self.state_t -= dt
                self.dash_dir = dirp
                if self.state_t <= 0:
                    self.state, self.state_t = "dash", 0.35
                    g.sfx.play("dash")
            elif self.state == "dash":
                move = self.dash_dir * self.speed * 6
                self.state_t -= dt
                g.particles.append(Particle(self.pos, V(), 0.3, PINK, self.r * 0.8))
                if self.state_t <= 0:
                    self.state, self.timer = "move", random.uniform(1.2, 2.2)
        else:  # boss
            move = self.boss_ai(g, dt, dirp)

        # soft separation so crowds spread out instead of stacking
        sep_x = sep_y = 0.0
        for o in g.enemies:
            if o is self:
                continue
            dx, dy = self.pos.x - o.pos.x, self.pos.y - o.pos.y
            rr = self.r + o.r
            d2 = dx * dx + dy * dy
            if 1e-6 < d2 < rr * rr:
                d = math.sqrt(d2)
                push = (rr - d) / rr
                sep_x += dx / d * push
                sep_y += dy / d * push
        move += V(sep_x, sep_y) * 220

        self.pos += (move + self.knock) * dt
        self.knock *= max(0.0, 1 - 9 * dt)
        if g.collide_walls(self.pos, self.r):
            if self.state == "dash":
                self.state, self.timer = "move", 1.0
                g.add_shake(4)
                g.burst(self.pos, PINK, 10, 250, 4)
            elif self.kind == "boss" and self.state == "charge" and self.state_t < 1.0:
                self.state_t = 0.0
                g.add_shake(14)
                g.burst(self.pos, MAGENTA, 30, 400, 7)

    def boss_ai(self, g, dt, dirp):
        enraged = self.hp < self.max_hp * 0.5
        move = dirp * self.speed * (1.35 if enraged else 1.0)
        if self.state == "move":
            self.timer -= dt
            if self.timer <= 0:
                self.state = random.choice(("ring", "spiral", "summon", "charge"))
                self.state_t = {"ring": 1.3, "spiral": 2.6, "summon": 1.0, "charge": 1.7}[self.state]
                self.sub = 0.0
                self.angle = random.uniform(0, math.tau)
            return move

        self.state_t -= dt
        s = self.state
        if s == "ring":
            move *= 0.2
            self.sub -= dt
            if self.sub <= 0:
                self.sub = 0.42
                n = 26 if enraged else 18
                off = random.uniform(0, math.tau)
                for i in range(n):
                    a = off + i * math.tau / n
                    d = V(math.cos(a), math.sin(a))
                    g.enemy_shoot(self.pos + d * self.r, d * 250, self.dmg * 0.45, 9, MAGENTA)
                g.sfx.play("eshoot")
        elif s == "spiral":
            move = V()
            self.sub -= dt
            if self.sub <= 0:
                self.sub = 0.07
                self.angle += 0.33
                arms = 4 if enraged else 3
                for i in range(arms):
                    a = self.angle + i * math.tau / arms
                    d = V(math.cos(a), math.sin(a))
                    g.enemy_shoot(self.pos + d * self.r, d * 290, self.dmg * 0.4, 8, PINK)
        elif s == "summon":
            move *= 0.3
            if self.sub == 0:
                self.sub = 1
                for _ in range(4 if enraged else 3):
                    g.spawn_marker(random.choice(("grunt", "mini", "mini")),
                                   self.pos + V(random.uniform(-170, 170), random.uniform(-170, 170)))
                g.rings.append(Ring(self.pos, 220, MAGENTA, 0.5, 6))
        elif s == "charge":
            if self.state_t > 1.0:
                move = V()
                self.dash_dir = dirp
            else:
                move = self.dash_dir * self.speed * 6.5
                g.particles.append(Particle(self.pos, V(), 0.35, MAGENTA, self.r * 0.6))
        if self.state_t <= 0:
            self.state = "move"
            self.timer = 1.1 if enraged else 1.9
        return move

    # -- drawing -------------------------------------------------------
    def draw(self, surf, view, t):
        x, y = self.pos.x - view.x, self.pos.y - view.y
        if x < -130 or x > WIDTH + 130 or y < -130 or y > HEIGHT + 130:
            return
        r = self.r * (0.4 + 0.6 * self.spawn_k)
        col = self.color
        if self.kind == "boss" and self.hp < self.max_hp * 0.5:
            col = (255, 50, 70)
        windup = (self.kind == "dasher" and self.state == "windup") or \
                 (self.kind == "boss" and self.state == "charge" and self.state_t > 1.0)
        body = WHITE if self.flash > 0 or (windup and int(t * 24) % 2 == 0) else col

        draw_shadow(surf, (x, y), r)
        glow(surf, col, (x, y), self.r * 2, 0.35)
        if self.sides == 0:
            pygame.draw.circle(surf, darken(body, 90), (int(x), int(y)), int(r) + 3)
            pygame.draw.circle(surf, body, (int(x), int(y)), int(r))
        elif self.sides == -1:
            pygame.draw.polygon(surf, darken(body, 90), star_points((x, y), r * 1.25 + 6, r * 0.8 + 6, 10, self.rot))
            pygame.draw.polygon(surf, body, star_points((x, y), r * 1.25, r * 0.8, 10, self.rot))
            pygame.draw.circle(surf, darken(col, 50), (int(x), int(y)), int(r * 0.7))
        else:
            if self.kind == "shooter":
                rot = math.atan2(self.face.y, self.face.x)
            elif self.kind == "dasher":
                rot = math.atan2(self.dash_dir.y, self.dash_dir.x) if self.state != "move" else self.rot
            else:
                rot = self.rot
            pygame.draw.polygon(surf, darken(body, 90), polygon_points((x, y), r * 1.2 + 4, self.sides, rot))
            pygame.draw.polygon(surf, body, polygon_points((x, y), r * 1.2, self.sides, rot))

        # angry eyes that track you
        f = self.face
        side = V(-f.y, f.x)
        es = max(2, int(r * 0.22))
        for s in (-1, 1):
            ex = x + f.x * r * 0.35 + side.x * r * 0.38 * s
            ey = y + f.y * r * 0.35 + side.y * r * 0.38 * s
            pygame.draw.circle(surf, WHITE, (int(ex), int(ey)), es)
            pygame.draw.circle(surf, BLACK, (int(ex + f.x * es * 0.45), int(ey + f.y * es * 0.45)), max(1, es // 2))

        if self.kind != "boss" and self.hp < self.max_hp:
            w = self.r * 2
            k = max(0.0, self.hp / self.max_hp)
            pygame.draw.rect(surf, (40, 0, 10), (x - w / 2, y - self.r - 14, w, 5))
            pygame.draw.rect(surf, col, (x - w / 2, y - self.r - 14, w * k, 5))


# ---------------------------------------------------------------- player
class Player:
    def __init__(self):
        self.pos = V(WORLD_W / 2, WORLD_H / 2)
        self.vel = V()
        self.r = 20
        self.alive = True
        self.max_hp = 100.0
        self.hp = self.hp_ghost = 100.0
        self.speed = 270.0
        self.damage = 12.0
        self.shots = 3
        self.spread = 0.14
        self.pierce = 0
        self.bullet_speed = 820.0
        self.bullet_life = 0.6
        self.max_ammo = 3
        self.ammo = 3.0
        self.reload_time = 0.75
        self.fire_rate = 0.2
        self.fire_cd = 0.0
        self.crit = 0.05
        self.regen = 0.0
        self.magnet = 130.0
        self.lifesteal = 0.0
        self.super_charge = 0.0
        self.super_gain = 1.0
        self.dash_cd = 0.0
        self.dash_cool = 1.1
        self.dash_t = 0.0
        self.dash_dir = V(1, 0)
        self.invuln = 0.0
        self.hurt_flash = 0.0
        self.since_hit = 99.0
        self.buffs = {"rapid": 0.0, "shield": 0.0, "speed": 0.0}
        self.level = 1
        self.xp = 0
        self.xp_next = 5
        self.in_bush = False
        self.aim = V(1, 0)


# ---------------------------------------------------------------- level-up upgrades
def up_damage(p): p.damage *= 1.25
def up_barrel(p): p.shots += 1; p.spread = max(0.08, p.spread * 0.92)
def up_firerate(p): p.fire_rate *= 0.85; p.reload_time *= 0.85
def up_ammo(p): p.max_ammo += 1; p.ammo += 1
def up_vital(p): p.max_hp += 25; p.hp = min(p.max_hp, p.hp + 50)
def up_speed(p): p.speed *= 1.1
def up_pierce(p): p.pierce += 1
def up_velocity(p): p.bullet_speed *= 1.18; p.bullet_life *= 1.12
def up_crit(p): p.crit = min(0.75, p.crit + 0.08)
def up_regen(p): p.regen += 1.5
def up_vamp(p): p.lifesteal += 1.5
def up_magnet(p): p.magnet += 70
def up_super(p): p.super_gain *= 1.35
def up_dash(p): p.dash_cool *= 0.75


UPGRADES = [
    ("Heavy Rounds", "+25% bullet damage", RED, up_damage, None),
    ("Extra Barrel", "+1 projectile per shot", YELLOW, up_barrel, lambda p: p.shots < 9),
    ("Trigger Happy", "Fire and reload 15% faster", ORANGE, up_firerate, lambda p: p.fire_rate > 0.06),
    ("Big Mag", "+1 ammo slot", GOLD, up_ammo, lambda p: p.max_ammo < 7),
    ("Vitality", "+25 max HP and heal 50", GREEN, up_vital, None),
    ("Sneakers", "+10% move speed", LIME, up_speed, lambda p: p.speed < 450),
    ("Piercing", "Bullets pass through +1 enemy", CYAN, up_pierce, lambda p: p.pierce < 5),
    ("Railgun", "+18% bullet speed and range", BLUE, up_velocity, lambda p: p.bullet_speed < 1800),
    ("Lucky Shot", "+8% crit chance (crits deal 2x)", WHITE, up_crit, lambda p: p.crit < 0.75),
    ("Regeneration", "+1.5 HP/s after 3s without getting hit", GREEN, up_regen, None),
    ("Vampire", "Heal 1.5 HP on every kill", RED, up_vamp, None),
    ("Magnet", "+70 XP pickup radius", PURPLE, up_magnet, None),
    ("Supercharger", "Super charges 35% faster", CYAN, up_super, None),
    ("Blink Boots", "Dash cooldown -25%", PINK, up_dash, lambda p: p.dash_cool > 0.35),
]

ADMIN_POWERS = [
    ("God Mode", "Toggle damage immunity", MAGENTA),
    ("Full Refill", "Restore HP and ammo to full", GREEN),
    ("Super Ready", "Fully charge your super", CYAN),
    ("Rapid Fire", "Fire rapidly for 30 seconds", ORANGE),
    ("Shield", "Block hits for 30 seconds", BLUE),
    ("Speed Boost", "Move faster for 30 seconds", LIME),
    ("Double Damage", "Permanently double bullet damage", RED),
    ("Triple Barrel", "Add 3 shots per burst (max 12)", YELLOW),
]

OWNER_POWERS = [
    ("Infinite Ammo", "Never run out of ammo", CYAN),
    ("Overlord Build", "Max out your combat stats", MAGENTA),
    ("Arena Wipe", "Clear every enemy and hostile shot", RED),
    ("Millionaire", "Add 1,000,000 to your score", GOLD),
    ("Ten Upgrade Picks", "Get 10 level-up choices", GREEN),
    ("Boss Rush", "Jump straight to the next boss wave", PURPLE),
    ("All Buffs", "Rapid fire, shield, and speed for 2 minutes", ORANGE),
    ("Max Combo", "Set your combo to 99", YELLOW),
]


# ---------------------------------------------------------------- the game
class Game:
    def __init__(self):
        self.sfx = Sfx()
        self.best, self.best_wave = self.load()
        self.state = "menu"
        self.t = 0.0
        self.over_t = 0.0
        self.dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.dim.fill((5, 5, 18, 175))
        self.hurt_overlay = self.make_vignette((255, 0, 40))
        self.hud_panel = pygame.Surface((330, 104), pygame.SRCALPHA)
        pygame.draw.rect(self.hud_panel, (10, 12, 26, 190), self.hud_panel.get_rect(), border_radius=12)
        self.reset()

    # -- persistence -----------------------------------------------------
    def load(self):
        try:
            with open(SAVE_PATH) as f:
                d = json.load(f)
            return int(d.get("best", 0)), int(d.get("best_wave", 0))
        except (OSError, ValueError, AttributeError, TypeError):
            return 0, 0

    def save(self):
        try:
            with open(SAVE_PATH, "w") as f:
                json.dump({"best": self.best, "best_wave": self.best_wave}, f)
        except OSError:
            pass

    # -- setup -----------------------------------------------------------
    def make_vignette(self, color):
        v = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        depth = 140
        for i in range(0, depth, 4):
            a = int(200 * (1 - i / depth) ** 2)
            pygame.draw.rect(v, (*color, a), (i, i, WIDTH - 2 * i, HEIGHT - 2 * i), 4)
        return v

    def reset(self):
        self.player = Player()
        self.enemies, self.bullets, self.ebullets = [], [], []
        self.particles, self.texts, self.rings = [], [], []
        self.pickups, self.markers = [], []
        self.build_arena()
        self.cam = self.player.pos - V(WIDTH / 2, HEIGHT / 2)
        self.view = V(self.cam)
        self.shake = 0.0
        self.wave = 0
        self.to_spawn = []
        self.spawn_t = 0.0
        self.intermission = 2.0
        self.score = self.kills = self.combo = self.best_combo = 0
        self.combo_t = 0.0
        self.time = 0.0
        self.hitstop = self.slowmo = self.dying_t = 0.0
        self.cards = []
        self.pending_levels = 0
        self.boss = None
        self.new_best = False
        self.bush_idx = -1
        self.mouse_world = V()
        self.banner_text, self.banner_col, self.banner_t, self.banner_max = "", WHITE, 0.0, 1.0
        self.show_banner("GET READY", CYAN, 2.0)
        self.admin_open = False
        self.admin_godmode = False
        self.admin_notice = ""
        self.admin_notice_t = 0.0
        self.owner_open = False
        self.owner_infinite_ammo = False

    def build_arena(self):
        self.walls, self.bushes = [], []
        safe = pygame.Rect(0, 0, 520, 420)
        safe.center = (WORLD_W // 2, WORLD_H // 2)
        tries = 0
        while len(self.walls) < 24 and tries < 800:
            tries += 1
            shape = random.random()
            if shape < 0.4:
                w, h = random.randint(60, 90), random.randint(160, 320)
            elif shape < 0.8:
                w, h = random.randint(160, 320), random.randint(60, 90)
            else:
                w = h = random.randint(90, 140)
            r = pygame.Rect(random.randint(120, WORLD_W - 120 - w), random.randint(120, WORLD_H - 120 - h), w, h)
            if r.colliderect(safe) or any(r.inflate(150, 150).colliderect(o) for o in self.walls):
                continue
            self.walls.append(r)
        tries = 0
        while len(self.bushes) < 16 and tries < 800:
            tries += 1
            r = pygame.Rect(0, 0, random.randint(120, 230), random.randint(100, 180))
            r.topleft = (random.randint(80, WORLD_W - 80 - r.w), random.randint(80, WORLD_H - 80 - r.h))
            if r.colliderect(safe) or any(r.inflate(40, 40).colliderect(o) for o in self.walls + self.bushes):
                continue
            self.bushes.append(r)
        self.bush_surfs = [self.make_bush(b) for b in self.bushes]

        # pre-render the floor (with walls baked in) once
        f = pygame.Surface((WORLD_W, WORLD_H))
        f.fill((20, 24, 42))
        tile = 80
        for tx in range(0, WORLD_W, tile):
            for ty in range(0, WORLD_H, tile):
                if (tx // tile + ty // tile) % 2:
                    pygame.draw.rect(f, (25, 30, 52), (tx, ty, tile, tile))
        for tx in range(0, WORLD_W, tile):
            pygame.draw.line(f, (32, 38, 66), (tx, 0), (tx, WORLD_H))
        for ty in range(0, WORLD_H, tile):
            pygame.draw.line(f, (32, 38, 66), (0, ty), (WORLD_W, ty))
        for _ in range(260):
            c = random.choice([(35, 42, 72), (30, 36, 62), (45, 50, 90)])
            pygame.draw.circle(f, c, (random.randint(0, WORLD_W), random.randint(0, WORLD_H)), random.randint(2, 5))
        pygame.draw.circle(f, (40, 60, 110), safe.center, 120, 3)
        pygame.draw.circle(f, (40, 60, 110), safe.center, 60, 2)
        for w in self.walls:
            pygame.draw.rect(f, (8, 10, 20), w.move(10, 12), border_radius=6)
            pygame.draw.rect(f, (52, 58, 100), w, border_radius=6)
            pygame.draw.rect(f, (66, 74, 128), w.inflate(-16, -16), border_radius=4)
            pygame.draw.rect(f, (120, 140, 255), w, 2, border_radius=6)
        pygame.draw.rect(f, CYAN, f.get_rect(), 6)
        self.floor = f

        # minimap background
        mw = 200
        mh = int(mw * WORLD_H / WORLD_W)
        mm = pygame.Surface((mw, mh), pygame.SRCALPHA)
        mm.fill((10, 12, 26, 200))
        s = mw / WORLD_W
        for w in self.walls:
            pygame.draw.rect(mm, (90, 100, 170), (w.x * s, w.y * s, max(2, w.w * s), max(2, w.h * s)))
        for b in self.bushes:
            pygame.draw.rect(mm, (30, 110, 60), (b.x * s, b.y * s, b.w * s, b.h * s))
        pygame.draw.rect(mm, CYAN, mm.get_rect(), 1)
        self.minimap_bg = mm

    def make_bush(self, r):
        s = pygame.Surface(r.size, pygame.SRCALPHA)
        for _ in range(max(6, r.w * r.h // 450)):
            rad = random.randint(14, 26)
            x = random.randint(rad // 2, max(rad // 2, r.w - rad // 2))
            y = random.randint(rad // 2, max(rad // 2, r.h - rad // 2))
            col = random.choice([(30, 140, 70), (40, 170, 85), (25, 120, 60), (50, 190, 95)])
            pygame.draw.circle(s, col, (x, y), rad)
        for _ in range(max(3, r.w * r.h // 1400)):
            pygame.draw.circle(s, (110, 240, 140), (random.randint(5, r.w - 5), random.randint(5, r.h - 5)), 3)
        return s

    # -- world helpers --------------------------------------------------
    def collide_walls(self, pos, r):
        hit = False
        for w in self.walls:
            if pos.x + r <= w.left or pos.x - r >= w.right or pos.y + r <= w.top or pos.y - r >= w.bottom:
                continue
            cx, cy = clamp(pos.x, w.left, w.right), clamp(pos.y, w.top, w.bottom)
            dx, dy = pos.x - cx, pos.y - cy
            d2 = dx * dx + dy * dy
            if d2 >= r * r:
                continue
            hit = True
            if d2 > 1e-9:
                d = math.sqrt(d2)
                pos.x += dx / d * (r - d)
                pos.y += dy / d * (r - d)
            else:  # centre ended up inside the wall: push out the short way
                gaps = {"l": pos.x - w.left, "r": w.right - pos.x, "t": pos.y - w.top, "b": w.bottom - pos.y}
                side = min(gaps, key=gaps.get)
                if side == "l":
                    pos.x = w.left - r
                elif side == "r":
                    pos.x = w.right + r
                elif side == "t":
                    pos.y = w.top - r
                else:
                    pos.y = w.bottom + r
        nx, ny = clamp(pos.x, r, WORLD_W - r), clamp(pos.y, r, WORLD_H - r)
        if nx != pos.x or ny != pos.y:
            pos.x, pos.y = nx, ny
            hit = True
        return hit

    def hits_wall(self, pos):
        if not (0 <= pos.x <= WORLD_W and 0 <= pos.y <= WORLD_H):
            return True
        return any(w.collidepoint(pos.x, pos.y) for w in self.walls)

    def blocked(self, pos, r):
        return any(w.inflate(2 * r + 20, 2 * r + 20).collidepoint(pos.x, pos.y) for w in self.walls)

    def find_spawn(self, r):
        p = self.player.pos
        for _ in range(80):
            a = random.uniform(0, math.tau)
            pos = p + V(math.cos(a), math.sin(a)) * random.uniform(380, 850)
            if r + 20 < pos.x < WORLD_W - r - 20 and r + 20 < pos.y < WORLD_H - r - 20 and not self.blocked(pos, r):
                return pos
        for _ in range(300):
            pos = V(random.uniform(r + 20, WORLD_W - r - 20), random.uniform(r + 20, WORLD_H - r - 20))
            if not self.blocked(pos, r) and pos.distance_to(p) > 250:
                return pos
        return V(WORLD_W / 2, r + 40)

    def spawn_marker(self, kind, pos=None):
        r = KINDS[kind]["r"]
        if pos is not None:
            pos = V(clamp(pos.x, r + 20, WORLD_W - r - 20), clamp(pos.y, r + 20, WORLD_H - r - 20))
        if pos is None or self.blocked(pos, r):
            pos = self.find_spawn(r)
        self.markers.append(Marker(kind, pos))

    def enemy_shoot(self, pos, vel, dmg, r, color):
        self.ebullets.append(Bullet(pos, vel, dmg, r, color, 0, 3.0))

    def add_shake(self, amount):
        self.shake = min(30.0, self.shake + amount)

    def burst(self, pos, color, n, speed=300, size=5, life=0.6, drag=0.9):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(speed * 0.3, speed)
            self.particles.append(Particle(pos, V(math.cos(a), math.sin(a)) * s,
                                           random.uniform(life * 0.5, life), color,
                                           random.uniform(size * 0.5, size), drag))

    def show_banner(self, text, color, dur):
        self.banner_text, self.banner_col, self.banner_t, self.banner_max = text, color, dur, dur

    # -- state changes ---------------------------------------------------
    def start(self):
        self.reset()
        self.state = "playing"

    def to_menu(self):
        self.state = "menu"

    def mute_button_rect(self):
        return pygame.Rect(348, HEIGHT - 52, 130, 38)

    def toggle_mute(self):
        self.sfx.toggle()

    def draw_mute_button(self, mouse):
        rect = self.mute_button_rect()
        hover = rect.collidepoint(mouse)
        muted = not self.sfx.enabled
        base = (55, 35, 48) if muted else (20, 42, 58)
        border = RED if muted else CYAN
        if hover:
            base = lighten(base, 18)
        pygame.draw.rect(screen, base, rect, border_radius=9)
        pygame.draw.rect(screen, border, rect, 2 if not hover else 3, border_radius=9)
        label = "UNMUTE" if muted else "MUTE"
        blit_text(screen, label, F_SMALL, border, rect.center, "center")

    # -- input -------------------------------------------------------------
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
                if owner_shortcut or k == pygame.K_ESCAPE:
                    self.owner_open = False
                elif pygame.K_1 <= k <= pygame.K_8:
                    self.apply_owner_powerup(k - pygame.K_1)
                return None
            if admin_shortcut and self.state in ("playing", "paused", "levelup"):
                self.admin_open = not self.admin_open
                return None
            if self.admin_open:
                if owner_shortcut:
                    self.owner_open = True
                elif k == pygame.K_ESCAPE:
                    self.admin_open = False
                elif pygame.K_1 <= k <= pygame.K_8:
                    self.apply_admin_powerup(k - pygame.K_1)
                return None
            if k == pygame.K_m:
                self.toggle_mute()
            if self.state == "menu":
                if k in (pygame.K_RETURN, pygame.K_SPACE):
                    self.start()
                elif k == pygame.K_ESCAPE:
                    return "quit"
            elif self.state == "playing":
                if k in (pygame.K_ESCAPE, pygame.K_p):
                    self.state = "paused"
                elif k == pygame.K_SPACE:
                    self.player_super()
                elif k in (pygame.K_LSHIFT, pygame.K_RSHIFT):
                    self.player_dash()
            elif self.state == "paused":
                if k in (pygame.K_ESCAPE, pygame.K_p):
                    self.state = "playing"
                elif k == pygame.K_r:
                    self.start()
                elif k == pygame.K_q:
                    self.to_menu()
            elif self.state == "levelup":
                if k in (pygame.K_1, pygame.K_2, pygame.K_3):
                    self.choose(k - pygame.K_1)
            elif self.state == "gameover" and self.over_t > 0.8:
                if k in (pygame.K_r, pygame.K_RETURN, pygame.K_SPACE):
                    self.start()
                elif k == pygame.K_ESCAPE:
                    self.to_menu()
        elif ev.type == pygame.MOUSEBUTTONDOWN:
            if ev.button == 1 and self.mute_button_rect().collidepoint(ev.pos):
                self.toggle_mute()
                return None
            if self.owner_open:
                if ev.button == 1:
                    for i, rect in enumerate(self.owner_button_rects()):
                        if rect.collidepoint(ev.pos):
                            self.apply_owner_powerup(i)
                            break
                return None
            if self.admin_open:
                if ev.button == 1:
                    for i, rect in enumerate(self.admin_button_rects()):
                        if rect.collidepoint(ev.pos):
                            self.apply_admin_powerup(i)
                            break
                return None
            if self.state == "menu" and ev.button == 1:
                self.start()
            elif self.state == "playing" and ev.button == 3:
                self.player_super()
            elif self.state == "levelup" and ev.button == 1:
                for i, r in enumerate(self.card_rects()):
                    if r.collidepoint(ev.pos):
                        self.choose(i)
                        break
            elif self.state == "gameover" and ev.button == 1 and self.over_t > 0.8:
                self.start()
        elif ev.type == getattr(pygame, "WINDOWFOCUSLOST", -1) and self.state == "playing":
            self.state = "paused"
        return None

    # -- player actions ----------------------------------------------------
    def player_fire(self, rapid):
        p = self.player
        p.fire_cd = p.fire_rate * (0.45 if rapid else 1.0)
        if not rapid and not self.owner_infinite_ammo:
            p.ammo -= 1
        base = math.atan2(p.aim.y, p.aim.x)
        n = p.shots
        for i in range(n):
            a = base + (i - (n - 1) / 2) * p.spread + random.uniform(-0.03, 0.03)
            d = V(math.cos(a), math.sin(a))
            crit = random.random() < p.crit
            self.bullets.append(Bullet(p.pos + d * (p.r + 6), d * p.bullet_speed,
                                       p.damage * (2 if crit else 1), 9 if crit else 6,
                                       WHITE if crit else YELLOW, p.pierce, p.bullet_life, crit))
        muzzle = p.pos + p.aim * (p.r + 18)
        for _ in range(6):
            v = p.aim.rotate(random.uniform(-35, 35)) * random.uniform(150, 420)
            self.particles.append(Particle(muzzle, v, 0.15, random.choice((YELLOW, ORANGE, WHITE)), 5))
        p.vel -= p.aim * 50
        self.add_shake(1.5)
        self.sfx.play("shoot")

    def player_super(self):
        p = self.player
        if self.state != "playing" or not p.alive or p.super_charge < 100:
            return
        p.super_charge = 0
        n = 36
        for i in range(n):
            a = i * math.tau / n
            d = V(math.cos(a), math.sin(a))
            self.bullets.append(Bullet(p.pos + d * p.r, d * 650, p.damage * 1.5, 8, CYAN, 2, 0.9))
        for e in list(self.enemies):
            d = e.pos - p.pos
            if d.length() < 270 and not e.dead:
                self.damage_enemy(e, p.damage * 3, False, safe_norm(d) * 700)
        self.ebullets = [b for b in self.ebullets if b.pos.distance_to(p.pos) > 320]
        self.rings.append(Ring(p.pos, 280, CYAN, 0.45, 10))
        self.rings.append(Ring(p.pos, 180, WHITE, 0.3, 6))
        self.burst(p.pos, CYAN, 60, 700, 7, 0.8)
        self.add_shake(20)
        self.hitstop = 0.06
        self.sfx.play("super")

    def player_dash(self):
        p = self.player
        if not p.alive or p.dash_cd > 0:
            return
        p.dash_dir = safe_norm(p.vel) if p.vel.length() > 40 else V(p.aim)
        p.dash_t = 0.16
        p.dash_cd = p.dash_cool
        p.invuln = max(p.invuln, 0.24)
        self.rings.append(Ring(p.pos, 60, BLUE, 0.25, 4))
        self.sfx.play("dash")

    # -- damage ------------------------------------------------------------
    def damage_enemy(self, e, dmg, crit=False, knock=None):
        if e.dead:
            return
        e.hp -= dmg
        e.flash = 0.08
        p = self.player
        p.super_charge = min(100.0, p.super_charge + dmg * 0.4 * p.super_gain)
        if knock is not None and e.kind != "boss":
            e.knock += knock * (0.4 if e.kind == "tank" else 1.0)
        self.texts.append(FloatText(e.pos + V(random.uniform(-10, 10), -e.r),
                                    str(int(dmg)) + ("!" if crit else ""),
                                    YELLOW if crit else WHITE, F_MED if crit else F_SMALL))
        self.burst(e.pos, e.color, 4, 220, 4, 0.35)
        self.sfx.play("crit" if crit else "hit")
        if e.hp <= 0:
            self.kill_enemy(e)

    def kill_enemy(self, e):
        e.dead = True
        p = self.player
        self.kills += 1
        self.combo += 1
        self.combo_t = 2.2
        self.best_combo = max(self.best_combo, self.combo)
        mult = 1 + min(self.combo, 40) * 0.05
        self.score += int(e.score * mult)
        big = e.kind in ("tank", "boss")
        self.burst(e.pos, e.color, 40 if big else 18, 520 if big else 340, 8 if big else 6, 0.8)
        self.burst(e.pos, WHITE, 8, 260, 4, 0.4)
        self.rings.append(Ring(e.pos, e.r * 3, e.color, 0.35, 5))
        self.add_shake(12 if big else 4)
        self.sfx.play("explode")
        if p.lifesteal and p.alive:
            p.hp = min(p.max_hp, p.hp + p.lifesteal)

        if e.kind == "boss":
            for _ in range(14):
                self.pickups.append(Pickup("xp", e.pos, 4))
            self.pickups.append(Pickup("heal", e.pos))
            self.pickups.append(Pickup(random.choice(("rapid", "shield", "speed")), e.pos))
            self.slowmo = 1.4
            self.hitstop = 0.12
            self.add_shake(30)
            self.rings.append(Ring(e.pos, 500, MAGENTA, 0.9, 12))
            self.show_banner("BOSS DESTROYED!", GOLD, 2.5)
            self.boss = None
        else:
            for _ in range(e.xp):
                self.pickups.append(Pickup("xp", e.pos, 1))
            if random.random() < 0.07:
                kinds, weights = zip(*POWER_WEIGHTS)
                self.pickups.append(Pickup(random.choices(kinds, weights)[0], e.pos))
        if e.kind == "splitter":
            for _ in range(3):
                m = Enemy("mini", e.pos + V(random.uniform(-12, 12), random.uniform(-12, 12)), max(1, self.wave))
                m.spawn_k = 1.0
                m.knock = V(random.uniform(-1, 1), random.uniform(-1, 1)) * 350
                self.enemies.append(m)

    def hurt_player(self, dmg, src):
        p = self.player
        if self.admin_godmode or not p.alive or p.invuln > 0 or p.dash_t > 0:
            return
        if p.buffs["shield"] > 0:
            p.invuln = 0.3
            self.rings.append(Ring(p.pos, 45, CYAN, 0.25, 4))
            self.sfx.play("shield")
            return
        p.hp -= dmg
        p.invuln = 0.6
        p.hurt_flash = 0.25
        p.since_hit = 0.0
        p.vel += safe_norm(p.pos - src) * 380
        self.combo = 0
        self.add_shake(10)
        self.burst(p.pos, RED, 14, 300, 5)
        self.texts.append(FloatText(p.pos + V(0, -30), "-" + str(int(dmg)), RED, F_MED))
        self.sfx.play("hurt")
        if p.hp <= 0:
            self.player_die()

    def player_die(self):
        p = self.player
        p.hp = 0
        p.alive = False
        self.state = "dying"
        self.dying_t = 2.0
        self.slowmo = 2.0
        self.burst(p.pos, BLUE, 80, 700, 9, 1.2)
        self.burst(p.pos, WHITE, 30, 400, 6, 0.8)
        self.rings.append(Ring(p.pos, 400, BLUE, 0.9, 12))
        self.add_shake(30)
        self.sfx.play("explode")
        if self.score > self.best:
            self.best = self.score
            self.new_best = True
        self.best_wave = max(self.best_wave, self.wave)
        self.save()

    def collect(self, pk):
        p = self.player
        if pk.kind == "xp":
            p.xp += pk.value
            self.score += pk.value
            self.sfx.play("pickup")
            while p.xp >= p.xp_next:
                p.xp -= p.xp_next
                p.level += 1
                p.xp_next = int(p.xp_next * 1.22 + 2)
                self.pending_levels += 1
            return
        col, _, name = POWER_INFO[pk.kind]
        if pk.kind == "heal":
            p.hp = min(p.max_hp, p.hp + 35)
        elif pk.kind == "bomb":
            for e in list(self.enemies):
                if not e.dead and e.pos.distance_to(p.pos) < 750:
                    self.damage_enemy(e, 60 + self.wave * 8, False, safe_norm(e.pos - p.pos) * 500)
            self.ebullets.clear()
            self.rings.append(Ring(p.pos, 750, RED, 0.7, 14))
            self.add_shake(25)
            self.hitstop = 0.08
        else:
            p.buffs[pk.kind] = 6.0 if pk.kind == "shield" else 8.0
        self.texts.append(FloatText(p.pos + V(0, -40), name + "!", col, F_MED, 1.1))
        self.rings.append(Ring(p.pos, 70, col, 0.35, 4))
        self.sfx.play("power")

    # -- level up -------------------------------------------------------------
    def open_levelup(self):
        p = self.player
        pool = [u for u in UPGRADES if u[4] is None or u[4](p)]
        self.cards = random.sample(pool, min(3, len(pool)))
        self.state = "levelup"
        self.sfx.play("level")

    def choose(self, i):
        if i >= len(self.cards):
            return
        name, _, col, fn, _ = self.cards[i]
        fn(self.player)
        self.pending_levels -= 1
        self.texts.append(FloatText(self.player.pos + V(0, -45), name, col, F_MED, 1.2))
        self.burst(self.player.pos, col, 30, 400, 6)
        if self.pending_levels > 0:
            self.open_levelup()
        else:
            self.state = "playing"

    def card_rects(self):
        w, h, gap = 270, 320, 34
        n = len(self.cards)
        x0 = (WIDTH - (n * w + (n - 1) * gap)) // 2
        y = (HEIGHT - h) // 2 + 30
        return [pygame.Rect(x0 + i * (w + gap), y, w, h) for i in range(n)]

    # -- waves --------------------------------------------------------------------
    def start_wave(self):
        self.wave += 1
        w = self.wave
        pool = [("grunt", 10)]
        if w >= 2:
            pool.append(("shooter", 5))
        if w >= 3:
            pool.append(("dasher", 4))
        if w >= 4:
            pool.append(("splitter", 3))
        if w >= 6:
            pool.append(("tank", 2))
        kinds, weights = zip(*pool)
        n = 6 + int(w * 2.6)
        boss = w % 5 == 0
        if boss:
            n //= 2
        self.to_spawn = random.choices(kinds, weights, k=n)
        if boss:
            self.to_spawn.append("boss")   # popped first
        self.spawn_t = 0.3
        self.show_banner(f"BOSS WAVE {w}" if boss else f"WAVE {w}", MAGENTA if boss else CYAN, 2.0)
        self.sfx.play("wave")

    def update_waves(self, dt):
        if self.intermission > 0:
            self.intermission -= dt
            if self.intermission <= 0:
                self.start_wave()
            return
        if self.to_spawn:
            self.spawn_t -= dt
            if self.spawn_t <= 0:
                self.spawn_t = max(0.22, 1.0 - self.wave * 0.05)
                self.spawn_marker(self.to_spawn.pop())
        elif not self.enemies and not self.markers:
            bonus = 100 * self.wave
            self.score += bonus
            p = self.player
            p.hp = min(p.max_hp, p.hp + p.max_hp * 0.2)
            self.show_banner(f"WAVE {self.wave} CLEAR   +{bonus}", GOLD, 2.4)
            self.intermission = 3.5
            self.sfx.play("wave")

    # -- main update -----------------------------------------------------------
    def update(self, dt, move, mouse_screen, firing):
        if self.admin_open:
            self.admin_notice_t = max(0.0, self.admin_notice_t - dt)
            return
        self.t += dt
        if self.state == "gameover":
            self.over_t += dt
        if self.state not in ("playing", "dying"):
            return
        real = dt
        self.update_camera(real, mouse_screen)
        if self.hitstop > 0:
            self.hitstop -= real
            return
        if self.slowmo > 0:
            self.slowmo -= real
            dt *= 0.3
        self.time += dt
        self.banner_t = max(0.0, self.banner_t - real)
        self.mouse_world = mouse_screen + self.view
        p = self.player

        if p.alive:
            self.update_player(dt, move, firing)
            self.update_waves(dt)
        else:
            self.dying_t -= real
            if self.dying_t <= 0:
                self.state = "gameover"
                self.over_t = 0.0

        for m in self.markers:
            m.t -= dt
            if m.t <= 0:
                e = Enemy(m.kind, m.pos, max(1, self.wave))
                self.enemies.append(e)
                self.burst(m.pos, e.color, 14, 260, 5)
                if m.kind == "boss":
                    self.boss = e
                    self.sfx.play("boss")
                    self.add_shake(22)
                    self.rings.append(Ring(m.pos, 300, MAGENTA, 0.7, 10))
        self.markers = [m for m in self.markers if m.t > 0]

        for e in self.enemies:
            e.update(self, dt)
            if p.alive and not e.dead:
                rr = e.r + p.r
                if (e.pos - p.pos).length_squared() < rr * rr:
                    self.hurt_player(e.dmg, e.pos)

        for b in self.bullets:
            b.update(dt)
            if b.dead:
                continue
            if self.hits_wall(b.pos):
                b.dead = True
                self.burst(b.pos, b.color, 4, 180, 3, 0.25)
                continue
            for e in self.enemies:
                if e.dead or e in b.hit:
                    continue
                rr = e.r + b.r
                if (e.pos - b.pos).length_squared() < rr * rr:
                    b.hit.add(e)
                    self.damage_enemy(e, b.dmg, b.crit, safe_norm(b.vel) * 170)
                    if b.pierce > 0:
                        b.pierce -= 1
                    else:
                        b.dead = True
                        break
        self.bullets = [b for b in self.bullets if not b.dead]
        self.enemies = [e for e in self.enemies if not e.dead]

        for b in self.ebullets:
            b.update(dt)
            if b.dead:
                continue
            if self.hits_wall(b.pos):
                b.dead = True
                self.burst(b.pos, b.color, 3, 150, 3, 0.2)
                continue
            if p.alive and p.dash_t <= 0:
                rr = b.r + p.r * 0.75
                if (b.pos - p.pos).length_squared() < rr * rr:
                    b.dead = True
                    self.hurt_player(b.dmg, b.pos)
        self.ebullets = [b for b in self.ebullets if not b.dead]

        for pk in self.pickups:
            pk.update(self, dt)
        self.pickups = [pk for pk in self.pickups if not pk.dead]

        for group in (self.particles, self.texts, self.rings):
            for o in group:
                o.update(dt)
        self.particles = [o for o in self.particles if o.life > 0][-1400:]
        self.texts = [o for o in self.texts if o.life > 0][-80:]
        self.rings = [o for o in self.rings if o.life > 0]

        if self.combo_t > 0:
            self.combo_t -= dt
            if self.combo_t <= 0:
                self.combo = 0

        if self.pending_levels > 0 and self.state == "playing" and p.alive:
            self.open_levelup()

    def update_player(self, dt, move, firing):
        p = self.player
        for k in p.buffs:
            p.buffs[k] = max(0.0, p.buffs[k] - dt)
        if move.length_squared() > 0:
            move = move.normalize()
        spd = p.speed * (1.45 if p.buffs["speed"] > 0 else 1.0)
        if p.dash_t > 0:
            p.dash_t -= dt
            p.vel = p.dash_dir * spd * 3.6
            self.particles.append(Particle(p.pos, V(), 0.25, (90, 150, 255), p.r * 0.9, 1.0))
        else:
            p.vel += (move * spd - p.vel) * min(1.0, dt * 14)
        p.pos += p.vel * dt
        self.collide_walls(p.pos, p.r)
        p.aim = safe_norm(self.mouse_world - p.pos)

        if self.owner_infinite_ammo:
            p.ammo = float(p.max_ammo)
        elif p.ammo < p.max_ammo:
            p.ammo = min(float(p.max_ammo), p.ammo + dt / p.reload_time)
        p.fire_cd -= dt
        p.dash_cd -= dt
        p.invuln -= dt
        p.hurt_flash -= dt
        p.since_hit += dt
        if p.regen and p.since_hit > 3:
            p.hp = min(p.max_hp, p.hp + p.regen * dt)
        if p.hp_ghost > p.hp:
            p.hp_ghost = max(p.hp, p.hp_ghost - max(25 * dt, (p.hp_ghost - p.hp) * 3 * dt))
        else:
            p.hp_ghost = p.hp

        rapid = p.buffs["rapid"] > 0
        if firing and p.fire_cd <= 0:
            if rapid or self.owner_infinite_ammo or p.ammo >= 1:
                self.player_fire(rapid)
            else:
                p.fire_cd = 0.25
                self.sfx.play("empty")

        self.bush_idx = -1
        for i, b in enumerate(self.bushes):
            if b.collidepoint(p.pos.x, p.pos.y):
                self.bush_idx = i
                break
        p.in_bush = self.bush_idx >= 0

    def update_camera(self, dt, mouse_screen):
        p = self.player
        look = (mouse_screen - V(WIDTH / 2, HEIGHT / 2)) * 0.18
        target = p.pos - V(WIDTH / 2, HEIGHT / 2) + look
        self.cam += (target - self.cam) * min(1.0, dt * 8)
        self.cam.x = clamp(self.cam.x, 0, WORLD_W - WIDTH)
        self.cam.y = clamp(self.cam.y, 0, WORLD_H - HEIGHT)
        self.shake *= 0.86 ** (dt * 60)
        if self.shake < 0.3:
            self.shake = 0.0
        self.view = self.cam + V(random.uniform(-1, 1), random.uniform(-1, 1)) * self.shake

    # -- drawing -----------------------------------------------------------------
    def draw(self, mouse_screen):
        if self.state == "menu":
            self.draw_menu()
        else:
            self.draw_world()
            if self.state != "gameover":
                self.draw_hud()
            if self.state == "paused":
                self.draw_pause()
            elif self.state == "levelup":
                self.draw_levelup(mouse_screen)
            elif self.state == "gameover":
                self.draw_gameover()
        if self.admin_open:
            self.draw_admin_panel(mouse_screen)
            if self.owner_open:
                self.draw_owner_panel(mouse_screen)
        self.draw_mute_button(mouse_screen)
        self.draw_cursor(mouse_screen)

    def draw_world(self):
        v = self.view
        screen.fill(BLACK)
        screen.blit(self.floor, (-round(v.x), -round(v.y)))
        t = self.time
        for m in self.markers:
            m.draw(screen, v, t)
        for pk in self.pickups:
            pk.draw(screen, v, t)
        for b in self.ebullets:
            b.draw(screen, v)
        for b in self.bullets:
            b.draw(screen, v)
        for e in self.enemies:
            e.draw(screen, v, t)
        if self.player.alive:
            self.draw_player()
        for r in self.rings:
            r.draw(screen, v)
        for pa in self.particles:
            pa.draw(screen, v)
        for i, (b, s) in enumerate(zip(self.bushes, self.bush_surfs)):
            if b.right - v.x < 0 or b.left - v.x > WIDTH or b.bottom - v.y < 0 or b.top - v.y > HEIGHT:
                continue
            s.set_alpha(110 if i == self.bush_idx else 240)
            screen.blit(s, (b.x - v.x, b.y - v.y))
        for tx in self.texts:
            tx.draw(screen, v)

        p = self.player
        if p.alive and (p.hurt_flash > 0 or p.hp < p.max_hp * 0.3):
            pulse = 0.5 + 0.5 * math.sin(self.time * 8)
            a = 255 if p.hurt_flash > 0 else int(90 + 110 * pulse)
            self.hurt_overlay.set_alpha(a)
            screen.blit(self.hurt_overlay, (0, 0))

        if self.banner_t > 0:
            k = self.banner_t / self.banner_max
            appear = 1 - k
            alpha = int(255 * clamp(k * 3, 0, 1))
            y = HEIGHT * 0.3 - 30 * (1 - min(1.0, appear * 6))
            blit_text(screen, self.banner_text, F_BIG, self.banner_col, (WIDTH / 2, y), "center", alpha=alpha)

    def draw_player(self):
        p, v = self.player, self.view
        pos = p.pos - v
        for i in range(1, 6):
            pygame.draw.circle(screen, (90, 110, 170), p.pos + p.aim * (p.r + 22 + i * 22) - v, 2)
        draw_shadow(screen, pos, p.r)
        glow(screen, BLUE, pos, 52, 0.45)
        if p.invuln > 0 and p.dash_t <= 0 and p.buffs["shield"] <= 0 and int(self.time * 30) % 2 == 0:
            return
        tip = p.pos + p.aim * (p.r + 18) - v
        pygame.draw.line(screen, (30, 40, 70), pos, tip, 12)
        pygame.draw.line(screen, (190, 210, 255), pos, tip, 7)
        body = WHITE if p.hurt_flash > 0 else BLUE
        pygame.draw.circle(screen, darken(body, 100), pos, p.r + 3)
        pygame.draw.circle(screen, body, pos, p.r)
        pygame.draw.circle(screen, lighten(BLUE, 110), pos, p.r, 3)
        side = V(-p.aim.y, p.aim.x)
        for s in (-1, 1):
            e = p.pos + p.aim * 7 + side * 7 * s - v
            pygame.draw.circle(screen, WHITE, e, 5)
            pygame.draw.circle(screen, BLACK, e + p.aim * 2, 3)
        if p.buffs["shield"] > 0:
            rr = p.r + 11 + int(2 * math.sin(self.time * 10))
            glow(screen, CYAN, pos, 44, 0.3)
            pygame.draw.circle(screen, CYAN, pos, rr, 3)
        if p.buffs["speed"] > 0 and p.vel.length() > 60:
            self.particles.append(Particle(p.pos - p.vel * 0.03, V(), 0.3, LIME, 5))

    def draw_hud(self):
        p = self.player
        screen.blit(self.hud_panel, (8, 8))
        x, y, W = 20, 16, 300

        # health (with a "ghost" bar that drains after you take a hit)
        pygame.draw.rect(screen, (60, 15, 25), (x, y, W, 22), border_radius=6)
        gw = int(W * clamp(p.hp_ghost / p.max_hp, 0, 1))
        if gw > 0:
            pygame.draw.rect(screen, (255, 230, 200), (x, y, gw, 22), border_radius=6)
        ratio = clamp(p.hp / p.max_hp, 0, 1)
        hw = int(W * ratio)
        if hw > 0:
            col = GREEN if ratio > 0.5 else YELLOW if ratio > 0.25 else RED
            pygame.draw.rect(screen, col, (x, y, hw, 22), border_radius=6)
        pygame.draw.rect(screen, WHITE, (x, y, W, 22), 2, border_radius=6)
        blit_text(screen, f"{math.ceil(max(0, p.hp))} / {int(p.max_hp)}", F_TINY, WHITE, (x + W / 2, y + 11), "center")

        # ammo
        y += 30
        rapid = p.buffs["rapid"] > 0
        n, gap = p.max_ammo, 4
        sw = (W - gap * (n - 1)) / n
        for i in range(n):
            rx = x + i * (sw + gap)
            pygame.draw.rect(screen, (50, 40, 20), (rx, y, sw, 12), border_radius=3)
            fill = 1.0 if rapid else clamp(p.ammo - i, 0, 1)
            if fill > 0:
                pygame.draw.rect(screen, YELLOW if fill >= 1 else (190, 130, 40), (rx, y, sw * fill, 12), border_radius=3)

        # super
        y += 20
        k = p.super_charge / 100
        pygame.draw.rect(screen, (15, 40, 55), (x, y, W, 14), border_radius=4)
        if k > 0:
            col = CYAN
            if k >= 1:
                pulse = 0.5 + 0.5 * math.sin(self.t * 10)
                col = (int(255 * pulse), 230, 255)
            pygame.draw.rect(screen, col, (x, y, W * k, 14), border_radius=4)
        blit_text(screen, "SUPER READY!  [SPACE / RMB]" if k >= 1 else "SUPER", F_TINY,
                  BLACK if k >= 1 else WHITE, (x + W / 2, y + 7), "center", shadow=k < 1)

        # dash + active buffs
        y += 22
        dk = 1 - clamp(p.dash_cd / p.dash_cool, 0, 1)
        pygame.draw.rect(screen, (25, 30, 60), (x, y, 120, 10), border_radius=3)
        pygame.draw.rect(screen, BLUE if dk < 1 else lighten(BLUE, 80), (x, y, 120 * dk, 10), border_radius=3)
        blit_text(screen, "DASH", F_TINY, WHITE, (x + 128, y - 3))
        bx = x + 180
        for name, tleft in p.buffs.items():
            if tleft > 0:
                col, ch, _ = POWER_INFO[name]
                pygame.draw.circle(screen, col, (bx, y + 5), 11, 2)
                blit_text(screen, ch, F_TINY, col, (bx, y + 5), "center", shadow=False)
                blit_text(screen, f"{tleft:.0f}", F_TINY, WHITE, (bx + 14, y - 3))
                bx += 42

        # score panel (top right)
        blit_text(screen, f"{self.score:,}", F_BIG, WHITE, (WIDTH - 20, 8), "topright")
        blit_text(screen, f"BEST {max(self.best, self.score):,}", F_TINY, GREY, (WIDTH - 20, 62), "topright")
        blit_text(screen, f"WAVE {max(1, self.wave)}   KILLS {self.kills}   {int(self.time // 60)}:{int(self.time % 60):02d}",
                  F_SMALL, CYAN, (WIDTH - 20, 82), "topright")
        if self.combo >= 3:
            size_font = F_BIG if self.combo >= 15 else F_MED
            mult = 1 + min(self.combo, 40) * 0.05
            col = GOLD if self.combo >= 15 else ORANGE
            blit_text(screen, f"{self.combo}x COMBO", size_font, col, (WIDTH - 20, 110), "topright")
            blit_text(screen, f"score x{mult:.2f}", F_TINY, col, (WIDTH - 20, 110 + size_font.get_height()), "topright")
            bw = 120 * clamp(self.combo_t / 2.2, 0, 1)
            pygame.draw.rect(screen, col, (WIDTH - 20 - bw, 130 + size_font.get_height(), bw, 4))

        # boss bar
        if self.boss and not self.boss.dead:
            b = self.boss
            bw, bx, by = 400, WIDTH / 2 - 200, 20
            blit_text(screen, "THE OVERLORD" + ("  [ENRAGED]" if b.hp < b.max_hp * 0.5 else ""),
                      F_SMALL, MAGENTA, (WIDTH / 2, by), "midtop")
            pygame.draw.rect(screen, (40, 0, 25), (bx, by + 26, bw, 16), border_radius=5)
            pygame.draw.rect(screen, MAGENTA, (bx, by + 26, bw * max(0.0, b.hp / b.max_hp), 16), border_radius=5)
            pygame.draw.rect(screen, WHITE, (bx, by + 26, bw, 16), 2, border_radius=5)

        # xp bar
        xk = clamp(p.xp / p.xp_next, 0, 1)
        pygame.draw.rect(screen, (20, 25, 45), (0, HEIGHT - 8, WIDTH, 8))
        pygame.draw.rect(screen, (120, 240, 255), (0, HEIGHT - 8, WIDTH * xk, 8))
        blit_text(screen, f"LV {p.level}", F_SMALL, (120, 240, 255), (14, HEIGHT - 32))

        # minimap
        mm = self.minimap_bg
        mx, my = WIDTH - mm.get_width() - 14, HEIGHT - mm.get_height() - 18
        screen.blit(mm, (mx, my))
        s = mm.get_width() / WORLD_W
        for pk in self.pickups:
            if pk.kind != "xp":
                pygame.draw.circle(screen, POWER_INFO[pk.kind][0], (mx + pk.pos.x * s, my + pk.pos.y * s), 3)
        for e in self.enemies:
            pygame.draw.circle(screen, e.color, (mx + e.pos.x * s, my + e.pos.y * s), 5 if e.kind == "boss" else 2)
        pygame.draw.rect(screen, (200, 200, 255), (mx + self.cam.x * s, my + self.cam.y * s, WIDTH * s, HEIGHT * s), 1)
        if p.alive:
            pygame.draw.circle(screen, WHITE, (mx + p.pos.x * s, my + p.pos.y * s), 3)

        if self.intermission > 0 and p.alive and self.wave > 0:
            blit_text(screen, f"Next wave in {self.intermission:.1f}", F_SMALL, WHITE, (WIDTH / 2, HEIGHT - 40), "center")

    def draw_cursor(self, m):
        x, y = int(m.x), int(m.y)
        p = self.player
        empty = self.state == "playing" and p.ammo < 1 and p.buffs["rapid"] <= 0
        col = RED if empty else WHITE
        pygame.draw.circle(screen, col, (x, y), 12, 2)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pygame.draw.line(screen, col, (x + dx * 6, y + dy * 6), (x + dx * 17, y + dy * 17), 2)
        pygame.draw.circle(screen, col, (x, y), 2)

    def draw_title(self, y):
        title = "NEON BRAWL"
        for off, col in ((-4, MAGENTA), (4, CYAN)):
            img = F_HUGE.render(title, True, col)
            img.set_alpha(150)
            screen.blit(img, img.get_rect(center=(WIDTH / 2 + off, y)))
        img = F_HUGE.render(title, True, WHITE)
        screen.blit(img, img.get_rect(center=(WIDTH / 2, y)))
        blit_text(screen, "A R E N A", F_MED, CYAN, (WIDTH / 2, y + 62), "center")

    def draw_menu(self):
        t = self.t
        cam = V(WORLD_W / 2 - WIDTH / 2 + math.cos(t * 0.2) * 500, WORLD_H / 2 - HEIGHT / 2 + math.sin(t * 0.15) * 300)
        screen.fill(BLACK)
        screen.blit(self.floor, (-round(cam.x), -round(cam.y)))
        screen.blit(self.dim, (0, 0))
        self.draw_title(150 + math.sin(t * 2) * 6)

        lines = [
            ("WASD / Arrows", "Move"),
            ("Mouse", "Aim"),
            ("Left click (hold)", "Shoot - watch your ammo bar"),
            ("Right click / Space", "SUPER blast (charge by dealing damage)"),
            ("Shift", "Dash - invincible, dodge through bullets"),
            ("Bushes", "Hide in them - shooters lose track of you"),
            ("P / Esc  -  M", "Pause  -  Mute"),
        ]
        y = 280
        for key, desc in lines:
            blit_text(screen, key, F_SMALL, YELLOW, (WIDTH / 2 - 20, y), "topright")
            blit_text(screen, desc, F_SMALL, WHITE, (WIDTH / 2 + 10, y))
            y += 30
        if self.best:
            blit_text(screen, f"BEST SCORE {self.best:,}   -   BEST WAVE {self.best_wave}", F_SMALL, GOLD,
                      (WIDTH / 2, y + 20), "center")
        if int(t * 2) % 2 == 0:
            blit_text(screen, "CLICK  or  press ENTER  to start", F_MED, CYAN, (WIDTH / 2, HEIGHT - 70), "center")

    def draw_pause(self):
        screen.blit(self.dim, (0, 0))
        blit_text(screen, "PAUSED", F_HUGE, WHITE, (WIDTH / 2, HEIGHT / 2 - 60), "center")
        blit_text(screen, "Esc / P  resume      R  restart      Q  quit to menu", F_SMALL, CYAN,
                  (WIDTH / 2, HEIGHT / 2 + 20), "center")
        p = self.player
        stats = (f"DMG {p.damage:.0f}   SHOTS {p.shots}   PIERCE {p.pierce}   CRIT {p.crit * 100:.0f}%   "
                 f"AMMO {p.max_ammo}   SPEED {p.speed:.0f}   REGEN {p.regen:.1f}/s")
        blit_text(screen, stats, F_TINY, GREY, (WIDTH / 2, HEIGHT / 2 + 60), "center")

    def draw_levelup(self, mouse):
        screen.blit(self.dim, (0, 0))
        blit_text(screen, "LEVEL UP!", F_BIG, (120, 240, 255), (WIDTH / 2, 90), "center")
        blit_text(screen, "Choose an upgrade  (1 / 2 / 3 or click)", F_SMALL, WHITE, (WIDTH / 2, 130), "center")
        for i, (r, card) in enumerate(zip(self.card_rects(), self.cards)):
            name, desc, col, _, _ = card
            hover = r.collidepoint(mouse)
            rr = r.move(0, -10) if hover else r
            if hover:
                glow(screen, col, rr.center, 190, 0.25)
            pygame.draw.rect(screen, (24, 26, 50), rr, border_radius=16)
            pygame.draw.rect(screen, col, rr, 5 if hover else 3, border_radius=16)
            pygame.draw.circle(screen, darken(col, 120), (rr.centerx, rr.y + 80), 46)
            pygame.draw.circle(screen, col, (rr.centerx, rr.y + 80), 46, 4)
            blit_text(screen, str(i + 1), F_BIG, col, (rr.centerx, rr.y + 80), "center")
            blit_text(screen, name, F_MED, WHITE, (rr.centerx, rr.y + 155), "center")
            yy = rr.y + 190
            for line in wrap_text(desc, F_SMALL, rr.w - 36):
                blit_text(screen, line, F_SMALL, (200, 210, 235), (rr.centerx, yy), "midtop")
                yy += 24

    def admin_button_rects(self):
        panel_x = (WIDTH - 800) // 2
        panel_y = (HEIGHT - 600) // 2
        button_w, button_h = 365, 88
        gap_x, gap_y = 18, 12
        start_x, start_y = panel_x + 26, panel_y + 115
        return [
            pygame.Rect(
                start_x + (i % 2) * (button_w + gap_x),
                start_y + (i // 2) * (button_h + gap_y),
                button_w,
                button_h,
            )
            for i in range(len(ADMIN_POWERS))
        ]

    def owner_button_rects(self):
        return self.admin_button_rects()

    def apply_admin_powerup(self, index):
        p = self.player
        if index == 0:
            self.admin_godmode = not self.admin_godmode
            status = "ON" if self.admin_godmode else "OFF"
            self.admin_notice = f"GOD MODE {status}"
        elif index == 1:
            p.hp = p.max_hp
            p.hp_ghost = p.max_hp
            p.ammo = float(p.max_ammo)
            self.admin_notice = "HP AND AMMO RESTORED"
        elif index == 2:
            p.super_charge = 100.0
            self.admin_notice = "SUPER FULLY CHARGED"
        elif index == 3:
            p.buffs["rapid"] = 30.0
            self.admin_notice = "RAPID FIRE: 30 SECONDS"
        elif index == 4:
            p.buffs["shield"] = 30.0
            self.admin_notice = "SHIELD: 30 SECONDS"
        elif index == 5:
            p.buffs["speed"] = 30.0
            self.admin_notice = "SPEED BOOST: 30 SECONDS"
        elif index == 6:
            p.damage *= 2
            self.admin_notice = "BULLET DAMAGE DOUBLED"
        elif index == 7:
            p.shots = min(12, p.shots + 3)
            p.spread = max(0.06, p.spread * 0.9)
            self.admin_notice = "TRIPLE BARREL ADDED"
        else:
            return
        self.admin_notice_t = 2.5

    def apply_owner_powerup(self, index):
        if not 0 <= index < len(OWNER_POWERS):
            return
        p = self.player
        if index == 0:
            self.owner_infinite_ammo = not self.owner_infinite_ammo
            status = "ON" if self.owner_infinite_ammo else "OFF"
            self.admin_notice = f"INFINITE AMMO {status}"
        elif index == 1:
            p.max_hp = max(p.max_hp, 1000)
            p.hp = p.hp_ghost = p.max_hp
            p.speed = max(p.speed, 600)
            p.damage = max(p.damage, 500)
            p.shots = 12
            p.spread = 0.06
            p.pierce = max(p.pierce, 12)
            p.bullet_speed = max(p.bullet_speed, 1800)
            p.bullet_life = max(p.bullet_life, 2.0)
            p.max_ammo = max(p.max_ammo, 99)
            p.ammo = float(p.max_ammo)
            p.reload_time = min(p.reload_time, 0.05)
            p.fire_rate = min(p.fire_rate, 0.04)
            p.crit = 1.0
            p.regen = max(p.regen, 100)
            p.lifesteal = max(p.lifesteal, 100)
            p.super_gain = max(p.super_gain, 10)
            p.dash_cool = min(p.dash_cool, 0.1)
            p.super_charge = 100.0
            self.admin_notice = "OVERLORD BUILD ACTIVATED"
        elif index == 2:
            for enemy in list(self.enemies):
                if not enemy.dead:
                    self.damage_enemy(enemy, enemy.hp)
            self.enemies.clear()
            self.markers.clear()
            self.to_spawn.clear()
            self.ebullets.clear()
            self.boss = None
            self.admin_notice = "ARENA WIPED"
        elif index == 3:
            self.score += 1_000_000
            self.admin_notice = "+1,000,000 SCORE"
        elif index == 4:
            p.level += 10
            self.pending_levels += 10
            if self.state == "playing" and p.alive:
                self.open_levelup()
            self.admin_notice = "10 UPGRADE PICKS ADDED"
        elif index == 5:
            self.to_spawn.clear()
            self.markers.clear()
            self.enemies.clear()
            self.ebullets.clear()
            self.boss = None
            self.intermission = 0.0
            self.wave = (self.wave // 5 + 1) * 5 - 1
            self.start_wave()
            self.admin_notice = f"BOSS WAVE {self.wave} INCOMING"
        elif index == 6:
            for buff in p.buffs:
                p.buffs[buff] = 120.0
            p.super_charge = 100.0
            p.ammo = float(p.max_ammo)
            self.admin_notice = "ALL BUFFS ACTIVE FOR 2 MINUTES"
        else:
            self.combo = 99
            self.best_combo = max(self.best_combo, self.combo)
            self.combo_t = 10.0
            self.admin_notice = "MAX COMBO ACTIVATED"
        self.admin_notice_t = 3.0

    def draw_admin_panel(self, mouse):
        screen.blit(self.dim, (0, 0))
        panel = pygame.Rect((WIDTH - 800) // 2, (HEIGHT - 600) // 2, 800, 600)
        pygame.draw.rect(screen, (12, 16, 36), panel, border_radius=18)
        pygame.draw.rect(screen, CYAN, panel, 3, border_radius=18)
        blit_text(screen, "ADMIN PANEL", F_BIG, CYAN, (WIDTH / 2, panel.y + 38), "center")
        blit_text(screen, "CTRL + SHIFT + A or ESC to close  |  Press 1-8 or click a powerup",
                  F_TINY, WHITE, (WIDTH / 2, panel.y + 82), "center")

        for i, (rect, power) in enumerate(zip(self.admin_button_rects(), ADMIN_POWERS)):
            name, desc, color = power
            hover = rect.collidepoint(mouse)
            card = rect.move(0, -3) if hover else rect
            pygame.draw.rect(screen, (24, 28, 54), card, border_radius=10)
            pygame.draw.rect(screen, color, card, 3 if hover else 2, border_radius=10)
            if i == 0:
                name = f"God Mode: {'ON' if self.admin_godmode else 'OFF'}"
            blit_text(screen, f"{i + 1}. {name}", F_SMALL, color, (card.x + 14, card.y + 12))
            blit_text(screen, desc, F_TINY, WHITE, (card.x + 14, card.y + 48))

        if self.admin_notice_t > 0:
            blit_text(screen, self.admin_notice, F_SMALL, GOLD,
                      (WIDTH / 2, panel.bottom - 34), "center")

    def draw_owner_panel(self, mouse):
        screen.blit(self.dim, (0, 0))
        panel = pygame.Rect((WIDTH - 800) // 2, (HEIGHT - 600) // 2, 800, 600)
        pygame.draw.rect(screen, (20, 12, 38), panel, border_radius=18)
        pygame.draw.rect(screen, GOLD, panel, 3, border_radius=18)
        blit_text(screen, "SECRET OWNER PANEL", F_BIG, GOLD,
                  (WIDTH / 2, panel.y + 38), "center")
        blit_text(
            screen,
            "CTRL + SHIFT + O or ESC to return to Admin Panel  |  Press 1-8 or click",
            F_TINY,
            WHITE,
            (WIDTH / 2, panel.y + 82),
            "center",
        )

        for i, (rect, power) in enumerate(zip(self.owner_button_rects(), OWNER_POWERS)):
            name, desc, color = power
            hover = rect.collidepoint(mouse)
            card = rect.move(0, -3) if hover else rect
            pygame.draw.rect(screen, (32, 24, 54), card, border_radius=10)
            pygame.draw.rect(screen, color, card, 3 if hover else 2, border_radius=10)
            if i == 0:
                name = f"Infinite Ammo: {'ON' if self.owner_infinite_ammo else 'OFF'}"
            blit_text(screen, f"{i + 1}. {name}", F_SMALL, color,
                      (card.x + 14, card.y + 12))
            blit_text(screen, desc, F_TINY, WHITE, (card.x + 14, card.y + 48))

        if self.admin_notice_t > 0:
            blit_text(screen, self.admin_notice, F_SMALL, GOLD,
                      (WIDTH / 2, panel.bottom - 34), "center")

    def draw_gameover(self):
        screen.blit(self.dim, (0, 0))
        k = min(1.0, self.over_t * 2)
        blit_text(screen, "DEFEATED", F_HUGE, RED, (WIDTH / 2, 150 - 40 * (1 - k)), "center", alpha=int(255 * k))
        rows = [
            ("SCORE", f"{self.score:,}"),
            ("WAVE REACHED", str(self.wave)),
            ("LEVEL", str(self.player.level)),
            ("KILLS", str(self.kills)),
            ("BEST COMBO", f"{self.best_combo}x"),
            ("TIME", f"{int(self.time // 60)}:{int(self.time % 60):02d}"),
        ]
        y = 250
        for label, val in rows:
            blit_text(screen, label, F_MED, GREY, (WIDTH / 2 - 20, y), "topright")
            blit_text(screen, val, F_MED, WHITE, (WIDTH / 2 + 20, y))
            y += 38
        if self.new_best and int(self.t * 3) % 2 == 0:
            blit_text(screen, "NEW BEST SCORE!", F_BIG, GOLD, (WIDTH / 2, y + 30), "center")
        elif not self.new_best:
            blit_text(screen, f"Best: {self.best:,}", F_SMALL, GOLD, (WIDTH / 2, y + 30), "center")
        if self.over_t > 0.8:
            blit_text(screen, "CLICK / R to play again      ESC for menu", F_SMALL, CYAN,
                      (WIDTH / 2, HEIGHT - 60), "center")


# ---------------------------------------------------------------- main loop
def main():
    game = Game()
    pygame.mouse.set_visible(False)
    running = True
    while running:
        dt = min(clock.tick(FPS) / 1000.0, 1 / 30)
        for event in pygame.event.get():
            if event.type == pygame.QUIT or game.handle_event(event) == "quit":
                running = False
        keys = pygame.key.get_pressed()
        move = V((keys[pygame.K_d] or keys[pygame.K_RIGHT]) - (keys[pygame.K_a] or keys[pygame.K_LEFT]),
                 (keys[pygame.K_s] or keys[pygame.K_DOWN]) - (keys[pygame.K_w] or keys[pygame.K_UP]))
        mouse = V(pygame.mouse.get_pos())
        game.update(dt, move, mouse, pygame.mouse.get_pressed()[0])
        game.draw(mouse)
        pygame.display.flip()
    game.save()
    pygame.quit()


if __name__ == "__main__":
    main()
