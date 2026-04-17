"""
╔══════════════════════════════════════════════════════╗
║           NEON RUNNER - Endless Runner Game          ║
║        Requires: pygame, pygame-ce or pygame         ║
╚══════════════════════════════════════════════════════╝
"""

import pygame
import sys
import os
import json
import random
import math
import time

# ─── Bootstrap ────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS    = os.path.join(BASE_DIR, "assets")

pygame.init()
pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)

# ─── Constants ────────────────────────────────────────
W, H          = 900, 550
FPS           = 60
GROUND_Y      = H - 100
GRAVITY       = 0.65
JUMP_FORCE    = -15.5
SLIDE_FRAMES  = 45

# Neon palette
C_BG          = (8,   6,  20)
C_GROUND      = (18,  14, 42)
C_GROUND_LINE = (60,  40, 120)
C_CYAN        = (0,  230, 255)
C_MAGENTA     = (255,  0, 180)
C_YELLOW      = (255, 220,  0)
C_WHITE       = (230, 230, 255)
C_DARK        = (30,  20,  60)
C_RED         = (255,  60,  80)
C_GREEN       = (0,  255, 140)
C_ORANGE      = (255, 140,   0)

RANKING_FILE  = os.path.join(BASE_DIR, "ranking.json")

# ─── Utility helpers ──────────────────────────────────
def clamp(v, lo, hi): return max(lo, min(hi, v))

def lerp_color(a, b, t):
    return tuple(int(a[i] + (b[i]-a[i])*t) for i in range(3))

def glow_surface(surf, color, radius=8):
    """Draw a soft glow behind a surface."""
    glow = pygame.Surface((surf.get_width()+radius*2, surf.get_height()+radius*2), pygame.SRCALPHA)
    for r in range(radius, 0, -1):
        alpha = int(80 * (1 - r/radius))
        col = (*color[:3], alpha)
        pygame.draw.rect(glow, col,
                         (radius-r, radius-r,
                          surf.get_width()+r*2, surf.get_height()+r*2),
                         border_radius=6)
    return glow

# ─── Sound synthesis (no external files needed) ───────
def make_jump_sound():
    sr, dur = 44100, 0.18
    n = int(sr * dur)
    buf = bytearray(n * 2)
    for i in range(n):
        t = i / sr
        freq = 320 + 480 * (1 - i/n)
        env  = (1 - i/n) ** 0.4
        val  = int(32767 * env * math.sin(2 * math.pi * freq * t))
        val  = clamp(val, -32767, 32767)
        buf[i*2]   = val & 0xFF
        buf[i*2+1] = (val >> 8) & 0xFF
    snd = pygame.sndarray.make_sound(
        pygame.sndarray.array(
            pygame.mixer.Sound(buffer=bytes(buf))
        )
    )
    return pygame.mixer.Sound(buffer=bytes(buf))

def make_hit_sound():
    sr, dur = 44100, 0.30
    n = int(sr * dur)
    buf = bytearray(n * 2)
    for i in range(n):
        t = i / sr
        env = (1 - i/n) ** 0.5
        noise = random.randint(-1, 1)
        freq  = 80 + 40 * math.sin(t * 30)
        val   = int(32767 * env * (0.6*noise + 0.4*math.sin(2*math.pi*freq*t)))
        val   = clamp(val, -32767, 32767)
        buf[i*2]   = val & 0xFF
        buf[i*2+1] = (val >> 8) & 0xFF
    return pygame.mixer.Sound(buffer=bytes(buf))

def make_slide_sound():
    sr, dur = 44100, 0.12
    n = int(sr * dur)
    buf = bytearray(n * 2)
    for i in range(n):
        env  = (1 - i/n) ** 0.6
        freq = 200 - 120*(i/n)
        val  = int(18000 * env * math.sin(2*math.pi*freq*(i/sr)))
        val  = clamp(val, -32767, 32767)
        buf[i*2]   = val & 0xFF
        buf[i*2+1] = (val >> 8) & 0xFF
    return pygame.mixer.Sound(buffer=bytes(buf))

def make_score_sound():
    sr, dur = 44100, 0.10
    n = int(sr * dur)
    buf = bytearray(n * 2)
    for i in range(n):
        env  = (1 - i/n) ** 0.3
        freq = 660 + 220*(i/n)
        val  = int(20000 * env * math.sin(2*math.pi*freq*(i/sr)))
        val  = clamp(val, -32767, 32767)
        buf[i*2]   = val & 0xFF
        buf[i*2+1] = (val >> 8) & 0xFF
    return pygame.mixer.Sound(buffer=bytes(buf))

# ─── Particle System ──────────────────────────────────
class Particle:
    __slots__ = ('x','y','vx','vy','life','max_life','color','size','fade')

    def __init__(self, x, y, color, vx=0, vy=0, life=30, size=3, fade=True):
        self.x, self.y   = float(x), float(y)
        self.vx, self.vy = vx + random.uniform(-0.5, 0.5), vy + random.uniform(-0.5, 0.5)
        self.life = self.max_life = life
        self.color = color
        self.size  = size
        self.fade  = fade

    def update(self):
        self.x  += self.vx
        self.y  += self.vy
        self.vy += 0.12
        self.life -= 1

    def draw(self, surf):
        if self.life <= 0: return
        t = self.life / self.max_life
        alpha = int(255 * t) if self.fade else 255
        s = max(1, int(self.size * t))
        col = (*self.color[:3],)
        tmp = pygame.Surface((s*2, s*2), pygame.SRCALPHA)
        pygame.draw.circle(tmp, (*col, alpha), (s, s), s)
        surf.blit(tmp, (int(self.x)-s, int(self.y)-s))


class ParticleSystem:
    def __init__(self):
        self.particles = []

    def emit_dust(self, x, y, count=4):
        for _ in range(count):
            vx = random.uniform(-1.5, 0.2)
            vy = random.uniform(-2, -0.5)
            self.particles.append(Particle(x, y, C_CYAN, vx, vy, life=25, size=3))

    def emit_sparks(self, x, y, count=12):
        for _ in range(count):
            angle = random.uniform(0, math.pi*2)
            speed = random.uniform(2, 6)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed - 2
            c  = random.choice([C_CYAN, C_MAGENTA, C_YELLOW, C_WHITE])
            self.particles.append(Particle(x, y, c, vx, vy, life=40, size=2))

    def emit_trail(self, x, y):
        c = random.choice([C_CYAN, C_MAGENTA])
        self.particles.append(
            Particle(x, y, c, random.uniform(-0.5, 0.5), random.uniform(-0.5, 0.5),
                     life=15, size=2))

    def emit_slide_sparks(self, x, y):
        for _ in range(3):
            self.particles.append(
                Particle(x, y, C_ORANGE, random.uniform(1,3), random.uniform(-1.5,-0.3),
                         life=20, size=2))

    def update(self):
        self.particles = [p for p in self.particles if p.life > 0]
        for p in self.particles:
            p.update()

    def draw(self, surf):
        for p in self.particles:
            p.draw(surf)


# ─── Player ───────────────────────────────────────────
LANE_X = [200, 450, 700]   # 3 lanes

class Player:
    WIDTH, HEIGHT         = 36, 60
    SLIDE_H               = 28
    MOVE_SPEED            = 12
    LANE_SNAP             = 8   # px tolerance for lane snap

    ANIM_RUN_FRAMES  = 8
    ANIM_JUMP_FRAMES = 4

    def __init__(self, particles: ParticleSystem):
        self.particles = particles
        self.lane      = 1          # 0 left, 1 mid, 2 right
        self.x         = float(LANE_X[self.lane])
        self.y         = float(GROUND_Y - self.HEIGHT)
        self.vy        = 0.0
        self.on_ground = True

        self.sliding      = False
        self.slide_timer  = 0

        self.target_x     = self.x
        self.anim_frame   = 0
        self.anim_timer   = 0
        self.anim_speed   = 4   # frames between animation updates

        self.jump_anim    = 0   # >0 means in jump animation
        self.invincible   = 0   # brief invincibility after hit (unused but handy)

        self.trail_timer  = 0

    # ── Input ─────────────────────────────────────────
    def move_left(self):
        if self.lane > 0:
            self.lane -= 1
            self.target_x = LANE_X[self.lane]

    def move_right(self):
        if self.lane < 2:
            self.lane += 1
            self.target_x = LANE_X[self.lane]

    def jump(self, snd):
        if self.on_ground:
            self.vy = JUMP_FORCE
            self.on_ground = False
            self.jump_anim = 20
            self.particles.emit_dust(self.x, self.y + self.HEIGHT, count=8)
            snd.play()

    def slide(self, snd):
        if self.on_ground and not self.sliding:
            self.sliding     = True
            self.slide_timer = SLIDE_FRAMES
            snd.play()

    # ── Update ────────────────────────────────────────
    def update(self):
        # Lateral movement (smooth lane snapping)
        dx = self.target_x - self.x
        self.x += dx * 0.22

        # Gravity / jump
        if not self.on_ground:
            self.vy += GRAVITY
            self.y  += self.vy
            ground = GROUND_Y - self.current_height
            if self.y >= ground:
                self.y         = float(ground)
                self.vy        = 0.0
                self.on_ground = True
                self.particles.emit_dust(self.x, GROUND_Y, count=6)

        # Slide timer
        if self.sliding:
            self.slide_timer -= 1
            if self.slide_timer <= 0:
                self.sliding = False
            if self.on_ground:
                self.particles.emit_slide_sparks(self.x - self.WIDTH//2, self.y + self.current_height - 2)

        # Animation
        self.anim_timer += 1
        if self.anim_timer >= self.anim_speed:
            self.anim_timer = 0
            if self.on_ground:
                self.anim_frame = (self.anim_frame + 1) % self.ANIM_RUN_FRAMES
        if self.jump_anim > 0:
            self.jump_anim -= 1

        # Trail
        self.trail_timer += 1
        if self.trail_timer >= 3:
            self.trail_timer = 0
            tx = self.x + random.uniform(-8, 8)
            ty = self.y + self.current_height * 0.5
            self.particles.emit_trail(tx, ty)

    @property
    def current_height(self):
        return self.SLIDE_H if self.sliding else self.HEIGHT

    # ── Collision rect ────────────────────────────────
    def get_rect(self):
        h = self.current_height
        return pygame.Rect(
            int(self.x - self.WIDTH//2 + 4),
            int(self.y + 4),
            self.WIDTH - 8,
            h - 8
        )

    # ── Draw ──────────────────────────────────────────
    def draw(self, surf, offset_x=0):
        px = int(self.x) - offset_x
        py = int(self.y)
        h  = self.current_height
        w  = self.WIDTH

        # Shadow
        shadow = pygame.Surface((w+10, 12), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 200, 255, 40), shadow.get_rect())
        surf.blit(shadow, (px - w//2 - 5, GROUND_Y - 6))

        if self.sliding:
            self._draw_sliding(surf, px, py, w, h)
        else:
            self._draw_running(surf, px, py, w, h)

    def _draw_running(self, surf, px, py, w, h):
        t = self.anim_frame / self.ANIM_RUN_FRAMES
        bob = math.sin(t * math.pi * 2) * 3

        # Legs
        leg_offset = math.sin(t * math.pi * 2) * 10
        leg_col    = C_CYAN
        leg_w = 10
        # Left leg
        pygame.draw.rect(surf, leg_col,
                         (px - leg_w + 2, py + h - 24 + int(leg_offset),  leg_w, 20),
                         border_radius=4)
        # Right leg
        pygame.draw.rect(surf, leg_col,
                         (px + 2,           py + h - 24 - int(leg_offset), leg_w, 20),
                         border_radius=4)

        # Body
        body_rect = pygame.Rect(px - w//2, py + int(bob), w, h - 22)
        pygame.draw.rect(surf, C_DARK, body_rect, border_radius=8)
        pygame.draw.rect(surf, C_CYAN, body_rect, 2, border_radius=8)

        # Chest stripe
        stripe = pygame.Rect(px - w//2 + 6, py + 16 + int(bob), w - 12, 5)
        pygame.draw.rect(surf, C_MAGENTA, stripe, border_radius=2)

        # Head
        head = pygame.Rect(px - w//2 + 4, py - 8 + int(bob), w - 8, 20)
        pygame.draw.rect(surf, C_DARK, head, border_radius=6)
        pygame.draw.rect(surf, C_WHITE, head, 2, border_radius=6)

        # Visor
        visor = pygame.Rect(px - w//2 + 8, py - 4 + int(bob), w - 16, 10)
        pygame.draw.rect(surf, C_CYAN, visor, border_radius=3)
        glow_col = (0, 230, 255, 80)
        glow_s = pygame.Surface((visor.width+8, visor.height+8), pygame.SRCALPHA)
        pygame.draw.rect(glow_s, glow_col, glow_s.get_rect(), border_radius=4)
        surf.blit(glow_s, (visor.x-4, visor.y-4))

        # Arms
        arm_swing = math.sin(t * math.pi * 2) * 12
        pygame.draw.line(surf, C_CYAN,
                         (px - w//2 + 2, py + 24 + int(bob)),
                         (px - w//2 - 8, py + 36 + int(bob) + int(arm_swing)), 4)
        pygame.draw.line(surf, C_CYAN,
                         (px + w//2 - 2, py + 24 + int(bob)),
                         (px + w//2 + 8, py + 36 + int(bob) - int(arm_swing)), 4)

    def _draw_sliding(self, surf, px, py, w, h):
        body = pygame.Rect(px - w//2, py, w + 10, h)
        pygame.draw.rect(surf, C_DARK, body, border_radius=10)
        pygame.draw.rect(surf, C_MAGENTA, body, 2, border_radius=10)
        # visor
        visor = pygame.Rect(px + 4, py + 4, w - 4, h - 8)
        pygame.draw.rect(surf, C_CYAN, visor, 2, border_radius=6)
        # speed lines
        for i in range(3):
            lx = px - w//2 - 5 - i*6
            ly = py + 4 + i*8
            pygame.draw.line(surf, (*C_CYAN, 180), (lx, ly), (lx-14, ly), 2)


# ─── Obstacles ────────────────────────────────────────
class Obstacle:
    """Base obstacle – subclassed per type."""

    def __init__(self, lane, speed, kind='tall'):
        self.lane  = lane
        self.speed = speed
        self.x     = float(W + 60)
        self.kind  = kind        # 'tall' | 'low' | 'floating' | 'wide'
        self.alive = True
        self._setup()

    def _setup(self):
        if self.kind == 'tall':
            self.w, self.h = 30, 60
            self.y = GROUND_Y - self.h
            self.color = C_MAGENTA
        elif self.kind == 'low':
            self.w, self.h = 55, 28
            self.y = GROUND_Y - self.h
            self.color = C_ORANGE
        elif self.kind == 'floating':
            self.w, self.h = 28, 28
            self.y = GROUND_Y - 80
            self.color = C_YELLOW
        elif self.kind == 'wide':
            self.w, self.h = 20, 48
            self.y = GROUND_Y - self.h
            self.color = C_RED
        self.x = float(LANE_X[self.lane] - self.w // 2 + W - LANE_X[1])

    def update(self):
        self.x -= self.speed
        if self.x < -100:
            self.alive = False

    def get_rect(self):
        return pygame.Rect(int(self.x), int(self.y), self.w, self.h)

    def draw(self, surf):
        r = self.get_rect()
        # Glow
        glow_s = pygame.Surface((r.w+12, r.h+12), pygame.SRCALPHA)
        pygame.draw.rect(glow_s, (*self.color, 40), glow_s.get_rect(), border_radius=5)
        surf.blit(glow_s, (r.x-6, r.y-6))
        # Body
        pygame.draw.rect(surf, C_DARK, r, border_radius=4)
        pygame.draw.rect(surf, self.color, r, 2, border_radius=4)
        # Inner detail
        inner = r.inflate(-8, -8)
        if inner.width > 0 and inner.height > 0:
            pygame.draw.rect(surf, (*self.color, 60), inner, border_radius=2)

        # Label icon
        font = pygame.font.SysFont('monospace', 12, bold=True)
        icons = {'tall': '⬆', 'low': '━', 'floating': '◆', 'wide': '▌'}
        lbl = font.render(icons.get(self.kind,'?'), True, self.color)
        surf.blit(lbl, (r.centerx - lbl.get_width()//2, r.centery - lbl.get_height()//2))


# ─── Background scrolling layers ──────────────────────
class Background:
    def __init__(self):
        self.scroll      = 0.0
        self.stars       = [(random.randint(0, W), random.randint(0, H-120),
                              random.uniform(0.3, 1.5)) for _ in range(80)]
        self.grid_offset = 0.0
        self.buildings   = self._gen_buildings()

    def _gen_buildings(self):
        blds = []
        for i in range(20):
            bw = random.randint(40, 90)
            bh = random.randint(60, 200)
            bx = i * 120 + random.randint(-20, 20)
            by = H - 100 - bh
            c  = random.choice([C_DARK, (20,15,45), (15,10,35)])
            wc = random.choice([C_CYAN, C_MAGENTA, C_YELLOW])
            blds.append({'x':bx,'y':by,'w':bw,'h':bh,'c':c,'wc':wc})
        return blds

    def update(self, speed):
        self.scroll      += speed * 0.4
        self.grid_offset += speed

    def draw(self, surf, speed):
        surf.fill(C_BG)

        # Stars
        for sx, sy, sz in self.stars:
            nx = (sx - self.scroll * 0.1 * sz) % W
            bright = int(80 + 175 * sz / 1.5)
            c = (bright, bright, min(255, bright+40))
            r = max(1, int(sz))
            pygame.draw.circle(surf, c, (int(nx), sy), r)

        # Buildings (parallax layer)
        for b in self.buildings:
            bx = int((b['x'] - self.scroll * 0.3) % (W + 100)) - 50
            r  = pygame.Rect(bx, b['y'], b['w'], b['h'])
            pygame.draw.rect(surf, b['c'], r)
            # windows
            for wy in range(b['y']+8, b['y']+b['h']-8, 16):
                for wx in range(bx+6, bx+b['w']-6, 14):
                    if random.random() < 0.004:  # flicker
                        pygame.draw.rect(surf, b['wc'], (wx, wy, 8, 8))
                    else:
                        pygame.draw.rect(surf, b['wc'], (wx, wy, 8, 8),
                                         1 if random.random() > 0.4 else 0)

        # Grid floor (perspective)
        self._draw_grid(surf)

        # Ground
        pygame.draw.rect(surf, C_GROUND, (0, GROUND_Y, W, H - GROUND_Y))
        pygame.draw.line(surf, C_CYAN, (0, GROUND_Y), (W, GROUND_Y), 2)

        # Lane markers
        for lx in LANE_X:
            for dot_y in range(GROUND_Y + 8, H, 18):
                dx = int(lx - (self.scroll * 0.5) % 18)
                pygame.draw.circle(surf, C_GROUND_LINE, (dx % W, dot_y), 2)

    def _draw_grid(self, surf):
        off  = self.grid_offset % 60
        col  = (*C_GROUND_LINE, 60)
        # Horizontal lines
        for i in range(5):
            gy = GROUND_Y + 10 + i * 20
            if gy < H:
                pygame.draw.line(surf, C_GROUND_LINE, (0, gy), (W, gy), 1)
        # Vertical lines (perspective converge to centre horizon)
        cx = W // 2
        for i in range(-12, 13):
            base_x  = cx + i * 60 - int(off)
            top_x   = cx + int(i * 60 * 0.2) - int(off * 0.2)
            pygame.draw.line(surf, C_GROUND_LINE,
                             (top_x, GROUND_Y), (base_x, H), 1)


# ─── HUD ──────────────────────────────────────────────
class HUD:
    def __init__(self):
        self.font_big   = pygame.font.SysFont('monospace', 28, bold=True)
        self.font_med   = pygame.font.SysFont('monospace', 18, bold=True)
        self.font_small = pygame.font.SysFont('monospace', 14)
        self.score_anim = 0  # flash on milestone

    def draw(self, surf, score, best, speed_level, lives=None):
        # Score box
        sc_str  = f"{int(score):07d}"
        sc_surf = self.font_big.render(sc_str, True, C_CYAN)
        label   = self.font_small.render("SCORE", True, C_GROUND_LINE)
        box_w   = max(sc_surf.get_width(), label.get_width()) + 24
        box     = pygame.Rect(W//2 - box_w//2, 12, box_w, 52)
        s       = pygame.Surface((box.w, box.h), pygame.SRCALPHA)
        pygame.draw.rect(s, (0, 0, 0, 120), s.get_rect(), border_radius=8)
        pygame.draw.rect(s, (*C_CYAN, 100), s.get_rect(), 1, border_radius=8)
        surf.blit(s, box.topleft)
        surf.blit(label,  (box.centerx - label.get_width()//2,  box.y + 4))
        surf.blit(sc_surf,(box.centerx - sc_surf.get_width()//2, box.y + 18))

        # Best score
        best_str  = self.font_small.render(f"BEST  {int(best):07d}", True, C_YELLOW)
        surf.blit(best_str, (W - best_str.get_width() - 16, 16))

        # Speed level bar
        spd_label = self.font_small.render(f"LV {speed_level:02d}", True, C_MAGENTA)
        surf.blit(spd_label, (16, 16))
        bar_w = 80
        bar_h = 8
        bx, by = 16, 36
        pygame.draw.rect(surf, C_DARK, (bx, by, bar_w, bar_h), border_radius=4)
        fill = int(bar_w * ((speed_level % 10) / 10))
        pygame.draw.rect(surf, C_MAGENTA, (bx, by, fill, bar_h), border_radius=4)
        pygame.draw.rect(surf, C_MAGENTA, (bx, by, bar_w, bar_h), 1, border_radius=4)

        # Controls reminder (small)
        hints = self.font_small.render("← → MOVE  ↑ JUMP  ↓ SLIDE", True, (80,70,120))
        surf.blit(hints, (W//2 - hints.get_width()//2, H - 22))


# ─── Ranking System ───────────────────────────────────
def load_ranking():
    if not os.path.exists(RANKING_FILE):
        return []
    try:
        with open(RANKING_FILE) as f:
            return json.load(f)
    except Exception:
        return []

def save_ranking(entries):
    entries.sort(key=lambda e: e['score'], reverse=True)
    entries = entries[:10]
    with open(RANKING_FILE, 'w') as f:
        json.dump(entries, f, indent=2)
    return entries


# ─── Menu Screen ──────────────────────────────────────
class MenuScreen:
    def __init__(self):
        self.font_title  = pygame.font.SysFont('monospace', 64, bold=True)
        self.font_sub    = pygame.font.SysFont('monospace', 22, bold=True)
        self.font_small  = pygame.font.SysFont('monospace', 15)
        self.tick        = 0
        self.particles   = ParticleSystem()
        self.bg          = Background()

    def update(self):
        self.tick += 1
        self.bg.update(2)
        self.particles.update()
        if self.tick % 4 == 0:
            self.particles.emit_sparks(
                random.randint(80, W-80),
                random.randint(60, H-160), count=2)

    def draw(self, surf, ranking):
        self.bg.draw(surf, 2)
        self.particles.draw(surf)

        # Title
        t   = self.tick / 60
        bob = math.sin(t * 2) * 4
        pulse = 0.5 + 0.5 * math.sin(t * 3)
        title_col = lerp_color(C_CYAN, C_MAGENTA, pulse)

        title = self.font_title.render("NEON", True, title_col)
        sub   = self.font_title.render("RUNNER", True, C_WHITE)
        surf.blit(title, (W//2 - title.get_width()//2, 60 + int(bob)))
        surf.blit(sub,   (W//2 - sub.get_width()//2,   130 + int(bob)))

        # Glow under title
        glow_s = pygame.Surface((400, 20), pygame.SRCALPHA)
        glow_c = (*title_col, int(60 * pulse))
        pygame.draw.ellipse(glow_s, glow_c, glow_s.get_rect())
        surf.blit(glow_s, (W//2 - 200, 195))

        # Buttons
        blink = (self.tick // 30) % 2 == 0
        start_col = C_GREEN if blink else C_CYAN
        start = self.font_sub.render("▶  PRESSIONE ENTER PARA JOGAR", True, start_col)
        quit_ = self.font_small.render("ESC  –  SAIR", True, C_MAGENTA)
        surf.blit(start, (W//2 - start.get_width()//2, 240))
        surf.blit(quit_,  (W//2 - quit_.get_width()//2,  280))

        # Ranking
        if ranking:
            box_h = 20 + len(ranking[:5]) * 22 + 10
            box   = pygame.Rect(W//2 - 160, 315, 320, box_h)
            s     = pygame.Surface((box.w, box.h), pygame.SRCALPHA)
            pygame.draw.rect(s, (0,0,0,140), s.get_rect(), border_radius=8)
            pygame.draw.rect(s, (*C_YELLOW, 80), s.get_rect(), 1, border_radius=8)
            surf.blit(s, box.topleft)
            head = self.font_small.render("── TOP SCORES ──", True, C_YELLOW)
            surf.blit(head, (box.centerx - head.get_width()//2, box.y + 4))
            colors = [C_YELLOW, C_WHITE, C_CYAN, C_MAGENTA, C_ORANGE]
            for i, e in enumerate(ranking[:5]):
                row = self.font_small.render(
                    f"#{i+1:02d}  {e.get('name','???'):8s}  {int(e['score']):08d}",
                    True, colors[i % len(colors)])
                surf.blit(row, (box.x + 16, box.y + 24 + i * 22))

        # Tagline
        tag = self.font_small.render("← → MOVER   ↑ PULAR   ↓ DESLIZAR", True, (80,70,120))
        surf.blit(tag, (W//2 - tag.get_width()//2, H - 30))


# ─── Game Over Screen ─────────────────────────────────
class GameOverScreen:
    def __init__(self):
        self.font_big   = pygame.font.SysFont('monospace', 52, bold=True)
        self.font_med   = pygame.font.SysFont('monospace', 22, bold=True)
        self.font_small = pygame.font.SysFont('monospace', 15)
        self.tick       = 0
        self.particles  = ParticleSystem()
        self.name_input = ""
        self.input_mode = True

    def reset(self, score, best):
        self.tick      = 0
        self.score     = score
        self.best      = best
        self.name_input = ""
        self.input_mode = True
        self.particles = ParticleSystem()

    def update(self):
        self.tick += 1
        self.particles.update()
        if self.tick < 60 and self.tick % 2 == 0:
            self.particles.emit_sparks(W//2, H//2, count=3)

    def draw(self, surf):
        # Dark overlay
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        pygame.draw.rect(ov, (0, 0, 0, 180), ov.get_rect())
        surf.blit(ov, (0, 0))

        self.particles.draw(surf)

        t    = self.tick / 60
        col  = lerp_color(C_RED, C_MAGENTA, 0.5 + 0.5*math.sin(t*3))
        over = self.font_big.render("GAME OVER", True, col)
        surf.blit(over, (W//2 - over.get_width()//2, 80))

        sc = self.font_med.render(f"PONTUAÇÃO:  {int(self.score):08d}", True, C_WHITE)
        surf.blit(sc, (W//2 - sc.get_width()//2, 155))

        best_c = C_YELLOW if self.score >= self.best else C_CYAN
        bs = self.font_med.render(f"RECORDE:    {int(self.best):08d}", True, best_c)
        surf.blit(bs, (W//2 - bs.get_width()//2, 185))

        if self.score >= self.best:
            new_r = self.font_med.render("✦ NOVO RECORDE! ✦", True, C_YELLOW)
            surf.blit(new_r, (W//2 - new_r.get_width()//2, 218))

        # Name input
        if self.input_mode:
            label = self.font_small.render("SEU NOME (ENTER para confirmar):", True, C_CYAN)
            surf.blit(label, (W//2 - label.get_width()//2, 265))
            blink  = (self.tick // 20) % 2
            cursor = "_" if blink else " "
            name_s = self.font_med.render(
                f"> {self.name_input[:8].upper():8s}{cursor} <", True, C_GREEN)
            surf.blit(name_s, (W//2 - name_s.get_width()//2, 290))
        else:
            r_txt = self.font_med.render("ENTER  –  JOGAR NOVAMENTE", True, C_GREEN)
            m_txt = self.font_small.render("ESC  –  MENU PRINCIPAL", True, C_MAGENTA)
            surf.blit(r_txt, (W//2 - r_txt.get_width()//2, 265))
            surf.blit(m_txt, (W//2 - m_txt.get_width()//2, 300))


# ─── Main Game ────────────────────────────────────────
class Game:
    STATE_MENU     = 'menu'
    STATE_PLAYING  = 'playing'
    STATE_GAMEOVER = 'gameover'
    STATE_PAUSED   = 'paused'

    def __init__(self):
        self.screen  = pygame.display.set_mode((W, H))
        pygame.display.set_caption("NEON RUNNER")
        self.clock   = pygame.time.Clock()

        # Sounds
        self.snd_jump  = make_jump_sound()
        self.snd_hit   = make_hit_sound()
        self.snd_slide = make_slide_sound()
        self.snd_score = make_score_sound()
        self.snd_jump.set_volume(0.6)
        self.snd_hit.set_volume(0.8)
        self.snd_slide.set_volume(0.5)
        self.snd_score.set_volume(0.4)

        self.ranking     = load_ranking()
        self.state       = self.STATE_MENU

        self.menu_screen = MenuScreen()
        self.go_screen   = GameOverScreen()
        self.bg          = Background()
        self.hud         = HUD()

        self.font_pause  = pygame.font.SysFont('monospace', 36, bold=True)
        self._init_game()

    # ── Setup a fresh game ────────────────────────────
    def _init_game(self):
        self.particles   = ParticleSystem()
        self.player      = Player(self.particles)
        self.obstacles   = []
        self.score       = 0.0
        self.speed       = 6.0
        self.speed_level = 1
        self.spawn_timer = 0
        self.spawn_delay = 90
        self.distance    = 0.0
        self.milestone   = 500
        self.bg          = Background()

    # ── Best score ────────────────────────────────────
    @property
    def best_score(self):
        return self.ranking[0]['score'] if self.ranking else 0

    # ── Spawn obstacle ────────────────────────────────
    def _spawn_obstacle(self):
        lane  = random.randint(0, 2)
        kinds = ['tall', 'low', 'floating', 'wide']
        # Early on only easy obstacles
        if self.speed_level < 3:
            kinds = ['tall', 'tall', 'low']
        elif self.speed_level < 6:
            kinds = ['tall', 'low', 'floating']
        kind  = random.choice(kinds)
        self.obstacles.append(Obstacle(lane, self.speed, kind))

    # ── Main loop ─────────────────────────────────────
    def run(self):
        while True:
            dt = self.clock.tick(FPS)
            self._handle_events()
            self._update()
            self._draw()

    # ── Events ────────────────────────────────────────
    def _handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self._quit()

            if event.type == pygame.KEYDOWN:
                if self.state == self.STATE_MENU:
                    if event.key == pygame.K_RETURN:
                        self._init_game()
                        self.state = self.STATE_PLAYING
                    elif event.key == pygame.K_ESCAPE:
                        self._quit()

                elif self.state == self.STATE_PLAYING:
                    if event.key in (pygame.K_UP, pygame.K_w, pygame.K_SPACE):
                        self.player.jump(self.snd_jump)
                    elif event.key in (pygame.K_DOWN, pygame.K_s):
                        self.player.slide(self.snd_slide)
                    elif event.key in (pygame.K_LEFT, pygame.K_a):
                        self.player.move_left()
                    elif event.key in (pygame.K_RIGHT, pygame.K_d):
                        self.player.move_right()
                    elif event.key == pygame.K_ESCAPE:
                        self.state = self.STATE_PAUSED

                elif self.state == self.STATE_PAUSED:
                    if event.key == pygame.K_ESCAPE:
                        self.state = self.STATE_PLAYING
                    elif event.key == pygame.K_m:
                        self.state = self.STATE_MENU

                elif self.state == self.STATE_GAMEOVER:
                    if self.go_screen.input_mode:
                        if event.key == pygame.K_RETURN:
                            name = self.go_screen.name_input.strip() or "JOGADOR"
                            entry = {'name': name[:8].upper(),
                                     'score': int(self.score)}
                            self.ranking.append(entry)
                            self.ranking = save_ranking(self.ranking)
                            self.go_screen.input_mode = False
                        elif event.key == pygame.K_BACKSPACE:
                            self.go_screen.name_input = self.go_screen.name_input[:-1]
                        else:
                            if len(self.go_screen.name_input) < 8 and event.unicode.isprintable():
                                self.go_screen.name_input += event.unicode
                    else:
                        if event.key == pygame.K_RETURN:
                            self._init_game()
                            self.state = self.STATE_PLAYING
                        elif event.key == pygame.K_ESCAPE:
                            self.state = self.STATE_MENU

        # Held keys for movement (only while playing)
        if self.state == self.STATE_PLAYING:
            pass  # handled via KEYDOWN for lane changes (discrete)

    # ── Update ────────────────────────────────────────
    def _update(self):
        if self.state == self.STATE_MENU:
            self.menu_screen.update()

        elif self.state == self.STATE_PLAYING:
            # Score & distance
            self.distance += self.speed
            self.score    += self.speed * 0.05

            # Milestone check
            if self.score >= self.milestone:
                self.snd_score.play()
                self.particles.emit_sparks(
                    LANE_X[self.player.lane], self.player.y, count=16)
                self.milestone += 500 + self.speed_level * 100

            # Speed progression
            self.speed_level = 1 + int(self.score / 800)
            self.speed       = 6.0 + self.speed_level * 0.6
            self.player.anim_speed = max(2, 4 - self.speed_level // 3)

            # Spawn delay decreases with difficulty
            self.spawn_delay = max(35, 90 - self.speed_level * 5)

            # Spawn
            self.spawn_timer += 1
            if self.spawn_timer >= self.spawn_delay:
                self.spawn_timer = 0
                self._spawn_obstacle()

            # Update
            self.player.update()
            for ob in self.obstacles:
                ob.speed = self.speed
                ob.update()
            self.obstacles = [ob for ob in self.obstacles if ob.alive]
            self.particles.update()
            self.bg.update(self.speed)

            # Collision
            pr = self.player.get_rect()
            for ob in self.obstacles:
                if ob.lane == self.player.lane and pr.colliderect(ob.get_rect()):
                    self.snd_hit.play()
                    self.particles.emit_sparks(
                        self.player.x, self.player.y + self.player.current_height//2,
                        count=20)
                    self.go_screen.reset(self.score, max(self.score, self.best_score))
                    self.state = self.STATE_GAMEOVER
                    break

        elif self.state == self.STATE_GAMEOVER:
            self.go_screen.update()

    # ── Draw ──────────────────────────────────────────
    def _draw(self):
        if self.state == self.STATE_MENU:
            self.menu_screen.draw(self.screen, self.ranking)

        elif self.state in (self.STATE_PLAYING, self.STATE_PAUSED):
            self.bg.draw(self.screen, self.speed)
            self.particles.draw(self.screen)

            for ob in self.obstacles:
                if ob.lane == self.player.lane:
                    ob.draw(self.screen)

            self.player.draw(self.screen)

            # Draw obstacles on other lanes dimmed
            for ob in self.obstacles:
                if ob.lane != self.player.lane:
                    ob.draw(self.screen)

            self.hud.draw(self.screen, self.score, self.best_score, self.speed_level)

            if self.state == self.STATE_PAUSED:
                ov = pygame.Surface((W, H), pygame.SRCALPHA)
                pygame.draw.rect(ov, (0,0,0,150), ov.get_rect())
                self.screen.blit(ov, (0,0))
                p1 = self.font_pause.render("⏸  PAUSADO", True, C_CYAN)
                p2 = pygame.font.SysFont('monospace', 18).render(
                    "ESC – Continuar     M – Menu", True, C_WHITE)
                self.screen.blit(p1, (W//2 - p1.get_width()//2, H//2 - 40))
                self.screen.blit(p2, (W//2 - p2.get_width()//2, H//2 + 10))

        elif self.state == self.STATE_GAMEOVER:
            # Still show game world behind
            self.bg.draw(self.screen, 0)
            self.particles.draw(self.screen)
            for ob in self.obstacles:
                ob.draw(self.screen)
            self.player.draw(self.screen)
            self.go_screen.draw(self.screen)

        pygame.display.flip()

    def _quit(self):
        pygame.quit()
        sys.exit()


# ─── Entry Point ──────────────────────────────────────
if __name__ == '__main__':
    game = Game()
    game.run()