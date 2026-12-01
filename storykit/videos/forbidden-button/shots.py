"""forbidden-button: "I PRESSED THE FORBIDDEN BUTTON" - a noob presses DON'T PRESS, the server goes into chaos
mode, a final boss spawns, he presses it again and becomes the server owner. Three voices (noob, friend,
system); timings come from audio/lines.json (built by ToonForge), so shots are keyed by line, not word index."""
import json, math, os, random
from shotkit import *
from rbx import story
from rbx.story import *
from mathutils import Vector

V = Video(__file__)
story.bind(V)
_L = json.load(open(os.path.join(V.dir, "audio", "lines.json")))
LINES, V.end = _L["lines"], _L["total"]
FONT = next((p for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/ariblk.ttf",
                         "/System/Library/Fonts/Supplemental/Arial Black.ttf") if os.path.exists(p)), None)

BTN = (0.0, 3.2, 0.0)          # pedestal base
BTN_TOP = (0.0, 3.2, 3.05)
NOOB_P = (-2.4, -0.6, 0.0)
FRIEND_P = (2.6, -1.0, 0.0)


def L(i):
    return LINES[i]["start"], LINES[i]["end"]


def T(i, a, b, desc=""):
    def deco(fn):
        V.shot(i, a, b, desc)(lambda: (random.seed(i), fn(a, b)))
        return fn
    return deco


def say(ch, i, t0, t1, mode="talk"):
    """Lip flaps for line i, clipped to the shot."""
    a, b = L(i)
    a, b = max(a, t0), min(b, t1)
    if b > a:
        story.lips(ch, a, b, mode)


# ------------------------------------------------------------------ cast
def noob(t0, t1, expr="neutral", loc=NOOB_P, rot=None, crown=False):
    n = story._live(chars.Char("Noob", skin="#f5cd30", shirt="#1f6fbf", pants="#8fbf3a", hair="bald", face="kid"),
                    t0, t1, expr)
    n.pose(t0, loc=loc, rot=facing(loc, (0, -12)) if rot is None else rot)
    if crown:
        add_crown(n)
    return n


def friend(t0, t1, expr="neutral", loc=FRIEND_P, rot=None):
    f = story._live(chars.Char("Friend", skin="#d9b48f", shirt="#d9423a", pants="#26262e", hair="spiky",
                               hair_color="#1d1714", face="hero", extras=("collar:#f4f4f4",)), t0, t1, expr)
    f.pose(t0, loc=loc, rot=facing(loc, (0, -12)) if rot is None else rot)
    return f


def boss(t0, t1, loc=(0.0, 12.0, 0.0), scale=3.4):
    b = chars.Char("Boss", skin="#5b3a78", shirt="#18161f", pants="#2a0c12", hair="buzz", hair_color="#120f16",
                   face="villain", sleeves="long", scale=scale, extras=("collar:#c8261e",))
    story._live(b, t0, t1, "angry", 0.4)
    b.pose(t0, loc=loc, rot=facing(loc, (0, -12)))
    for sx in (-1, 1):
        sphere(f"boss_eye{sx}", 0.09, (sx * 0.22, -0.6, 0.12), mat("boss_eye", hexc("#ff2a2a"), 0.2,
               emit=hexc("#ff2a2a"), estr=12.0), parent=b.head, coll=b.coll)
    light("boss_glow", "POINT", (loc[0], loc[1] - 4, 9), 2500, (1.0, 0.2, 0.25), 3.0)
    return b


def add_crown(ch):
    gold = mat("crown_gold", hexc("#ffcc33"), 0.25, metal=0.9, emit=hexc("#ffb000"), estr=0.6)
    base = cyl(ch.name + "_crown", 0.5, 0.26, (0, 0, 0.72), gold, 24, bev=0.03, parent=ch.head, coll=ch.coll)
    for k in range(5):
        a = k / 5 * math.tau
        box(ch.name + f"_spk{k}", (0.16, 0.08, 0.34), (math.cos(a) * 0.44, math.sin(a) * 0.44, 0.95), gold, 0.02,
            rot=(0, 0, math.degrees(a) + 90), parent=ch.head, coll=ch.coll)
    sphere(ch.name + "_gem", 0.09, (0, -0.5, 0.74), mat("gem", hexc("#e0303a"), 0.1, emit=hexc("#ff3040"), estr=3),
           parent=ch.head, coll=ch.coll)
    return base


def duck(name, loc, s=1.0, rot=0):
    y = mat("duck_y", hexc("#ffd21f"), 0.35)
    o = mat("duck_o", hexc("#ff8a1e"), 0.4)
    k = mat("duck_k", hexc("#111111"), 0.3)
    root = empty(name, loc, rot=(0, 0, rot))
    root.scale = (s,) * 3
    sphere(name + "_body", 1.0, (0, 0, 1.0), y, scale=(1.0, 1.25, 0.8), parent=root)
    sphere(name + "_tail", 0.4, (0, 1.15, 1.35), y, parent=root)
    sphere(name + "_head", 0.62, (0, -0.85, 2.0), y, parent=root)
    box(name + "_beak", (0.55, 0.5, 0.18), (0, -1.45, 1.9), o, 0.08, parent=root)
    for sx in (-1, 1):
        sphere(name + f"_eye{sx}", 0.1, (sx * 0.28, -1.33, 2.18), k, parent=root)
    return root


def drop(ob, t0, t1, z0, z1, spin=0.0, bounce=True):
    p = Vector(ob.location)
    ob.location = (p.x, p.y, z0)
    ob.keyframe_insert("location", frame=F(t0))
    ob.location = (p.x, p.y, z1)
    ob.keyframe_insert("location", frame=F(t1))
    set_interp(ob, "location", F(t0), "BEZIER", "EASE_IN")
    if bounce:
        ob.location = (p.x, p.y, z1 + 0.9)
        ob.keyframe_insert("location", frame=F(t1 + 0.14))
        ob.location = (p.x, p.y, z1)
        ob.keyframe_insert("location", frame=F(t1 + 0.28))
    if spin:
        ob.rotation_euler[2] = 0
        ob.keyframe_insert("rotation_euler", index=2, frame=F(t0))
        ob.rotation_euler[2] = spin
        ob.keyframe_insert("rotation_euler", index=2, frame=F(t1))


def freeze_at(obs, t):
    """Hold every animated object at its pose from time t on (the server freeze)."""
    for ob in obs:
        ad = ob.animation_data
        if not ad or not ad.action:
            continue
        for fc in fcurves(ad.action):
            v = fc.evaluate(F(t))
            kps = fc.keyframe_points
            for k in reversed(range(len(kps))):
                if kps[k].co[0] > F(t):
                    kps.remove(kps[k])
            fc.keyframe_points.insert(F(t), v)
            fc.keyframe_points.insert(F(V.end) + 1, v)
            for m in list(fc.modifiers):
                fc.modifiers.remove(m)


# ------------------------------------------------------------------ set: floating obby in the sky
TILES = []


def obby(t0, t1, red_sky=0.0, broken=None, dark=0.0):
    top = mix_c((0.03, 0.14, 0.72), (0.35, 0.02, 0.05), red_sky)
    top = mix_c(top, (0.05, 0.02, 0.1), dark)
    bot = mix_c((0.25, 0.55, 0.98), (0.95, 0.25, 0.15), red_sky)
    bot = mix_c(bot, (0.2, 0.08, 0.3), dark)
    W.sky(1.0, top=top, bottom=bot)
    W.sun(4.0, rot=(50, 0, 30))
    cols = ["#ff5a5a", "#ffd23f", "#3fd36b", "#3fa0ff", "#c06bff", "#ff9a3f"]
    TILES.clear()
    rnd = random.Random(3)
    for ix in range(-4, 5):
        for iy in range(-3, 6):
            m = mat(f"tile{(ix + iy) % 6}", hexc(cols[(ix * 2 + iy) % 6]), 0.35)
            tb = box(f"tile_{ix}_{iy}", (2.0, 2.0, 1.0), (ix * 2.05, iy * 2.05, -0.5), m, 0.08)
            TILES.append(tb)
            if broken is not None:
                gone = rnd.random() < broken[0] and abs(ix) + abs(iy) > 1 and not (abs(ix + 1) <= 1 and abs(iy) <= 1)
                if gone:
                    td = broken[1] + rnd.uniform(0, broken[2])
                    tb.keyframe_insert("location", frame=F(min(td, t0)))
                    tb.keyframe_insert("location", frame=F(td))
                    tb.location[2] -= 60
                    tb.keyframe_insert("location", frame=F(td + 1.6))
                    set_interp(tb, "location", F(td), "BEZIER", "EASE_IN")
    # other obby islands
    for j in range(9):
        a = rnd.uniform(0, math.tau)
        r = rnd.uniform(22, 48)
        box(f"isle{j}", (rnd.uniform(3, 7), rnd.uniform(3, 7), 1.2),
            (math.cos(a) * r, math.sin(a) * r + 20, rnd.uniform(-8, 10)), mat(f"isle{j % 6}", hexc(cols[j % 6]), 0.4), 0.1)
    for j in range(14):
        W.cloud(f"cl{j}", (rnd.uniform(-60, 60), rnd.uniform(-10, 90), rnd.uniform(-25, -8)), rnd.uniform(2, 4), None, j)
    # the button
    cyl("pedestal", 1.25, 2.6, (BTN[0], BTN[1], 1.3), mat("pedestal", hexc("#3a3d46"), 0.4, metal=0.3), 32, bev=0.08)
    cyl("ring", 1.45, 0.18, (BTN[0], BTN[1], 2.62), mat("ring", hexc("#ffd23f"), 0.3, metal=0.6), 32, bev=0.03)
    btn = cyl("button", 1.05, 0.55, (BTN[0], BTN[1], 2.95),
              mat("btn_red", hexc("#e8141e"), 0.2, emit=hexc("#ff1e28"), estr=1.5), 40, bev=0.12)
    # warning sign
    post = box("signpost", (0.25, 0.25, 4.8), (3.4, 4.6, 2.4), mat("post", hexc("#2a2a30"), 0.5), 0.03)
    board = box("signboard", (4.2, 0.2, 1.6), (3.4, 4.45, 5.1), mat("board", hexc("#f6f6f2"), 0.5), 0.05)
    text("sign_text", "DON'T\nPRESS", (3.4, 4.32, 5.1), 0.62, mat("sign_red", hexc("#d01018"), 0.4), extrude=0.03,
         font=FONT)
    return btn


def mix_c(a, b, k):
    return tuple(x + (y - x) * k for x, y in zip(a, b))


def press(btn, t):
    z = btn.location[2]
    btn.keyframe_insert("location", index=2, frame=F(t - 0.05))
    btn.location[2] = z - 0.35
    btn.keyframe_insert("location", index=2, frame=F(t))
    btn.location[2] = z
    btn.keyframe_insert("location", index=2, frame=F(t + 0.35))


def banner(name, body, loc, color, t, size=1.6, pop=0.18):
    m = mat(name + "_m", hexc(color), 0.3, emit=hexc(color), estr=6.0)
    ob = text(name, body, loc, size, m, extrude=0.12, font=FONT)
    ob.scale = (0.01,) * 3
    ob.keyframe_insert("scale", frame=F(t))
    ob.scale = (1.15,) * 3
    ob.keyframe_insert("scale", frame=F(t + pop))
    ob.scale = (1.0,) * 3
    ob.keyframe_insert("scale", frame=F(t + pop + 0.12))
    noise(ob, "rotation_euler", 1, 0.03, 10)
    return ob


def flyers(t0, t1, n=5, seed=1):
    rnd = random.Random(seed)
    ks = []
    for i in range(n):
        k = story.townie(10 + i, t0, t1, "scream")
        p0 = (rnd.uniform(-7, 7), rnd.uniform(1, 9), 0.0)
        p1 = (p0[0] + rnd.uniform(-6, 6), p0[1] + rnd.uniform(-2, 6), rnd.uniform(10, 22))
        k.pose(t0, loc=p0, rot=rnd.uniform(-60, 60))
        k.pose(t1, loc=p1, rot=rnd.uniform(-400, 400))
        k.panic(t0, t1)
        drift(k, 2.0)
        ks.append(k)
    return ks


def duck_rain(t0, t1, n=10, seed=2, area=((-9, 9), (-2, 14)), ground=0.0, s=(1.2, 2.6)):
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        d = duck(f"rduck{seed}_{i}", (rnd.uniform(*area[0]), rnd.uniform(*area[1]), 30), rnd.uniform(*s),
                 rnd.uniform(-180, 180))
        ts = t0 + rnd.uniform(-0.6, (t1 - t0) * 0.8)
        drop(d, ts, ts + rnd.uniform(0.7, 1.1), 34, ground, spin=rnd.uniform(-3, 3))
        out.append(d)
    return out


# ================================================================== SCENE 1 - THE TEMPTATION
@T(1, 0.0, L(1)[0], "HOOK: crash zoom on the giant red DON'T PRESS button, noob leans in")
def s01(t0, t1):
    btn = obby(t0, t1)
    N = noob(t0, t1, "confused", loc=(-2.6, 1.4, 0), rot=-25)
    N.act(t0 + 0.2, "think")
    look_at(N, t0 + 0.1, BTN_TOP)
    say(N, 0, t0, t1)
    cam = Cam()
    cam.push(t0, t1, (-1.3, 2.2, 3.8), 17.0, 8.5, yaw=20, pitch=8, lens=22, yaw1=12, fstop=5.6)
    cam.crash(t0 + 0.05, 18, 30, 0.25)
    cam.handheld(1.2)
    sfx(t0 + 0.05, "heartbeat")
    sfx(t0 + 0.75, "heartbeat")
    sfx(t0 + 1.45, "heartbeat", 0.8)


@T(2, L(1)[0], V.w(8), "Friend: 'Bro. Whatever you do'")
def s02(t0, t1):
    obby(t0, t1)
    Fr = friend(t0, t1, "worried")
    Fr.act(t0 + 0.05, "point_l")
    say(Fr, 1, t0, t1, "shout")
    N = noob(t0, t1, "neutral")
    look_at(N, t0, (FRIEND_P[0], FRIEND_P[1], 4.6))
    cam = Cam()
    cam.push(t0, t1, (FRIEND_P[0], FRIEND_P[1], 4.5), 6.0, 4.6, yaw=-22, pitch=4, lens=30)
    cam.handheld(1.0)


@T(3, V.w(8), L(2)[0], "Two-shot: 'DON'T TOUCH IT' - noob nods way too calmly")
def s03(t0, t1):
    obby(t0, t1)
    Fr = friend(t0, t1, "shout")
    Fr.act(t0, "fists")
    say(Fr, 1, t0, t1, "shout")
    N = noob(t0, t1, "smug")
    N.nod(t0 + 0.2, 2)
    cam = Cam()
    cam.push(t0, t1, (0.0, 0.0, 4.0), 12.0, 10.5, yaw=4, pitch=6, lens=24)
    cam.crash(t0 + 0.05, 24, 28, 0.1)
    cam.handheld(0.8)


@T(4, L(2)[0], L(2)[1] + 0.05, "'Okay.' - close on the noob, wink")
def s04(t0, t1):
    obby(t0, t1)
    N = noob(t0, t1, "wink")
    say(N, 2, t0, t1)
    cam = Cam()
    cam.push(t0, t1, (NOOB_P[0], NOOB_P[1], 4.6), 3.6, 3.0, yaw=8, pitch=2, lens=34)
    cam.handheld(0.6)


@T(5, L(2)[1] + 0.05, L(3)[0], "PRESS: he slams the button immediately. BONK + vine boom + bass drop")
def s05(t0, t1):
    btn = obby(t0, t1)
    N = noob(t0, t1, "grin", loc=(-1.7, 1.6, 0), rot=facing((-1.7, 1.6), BTN))
    tp = t0 + 0.32
    N.act(t0 + 0.02, "reach")
    N.pose(tp, armR=(110, -20), torso=(0, 18, 0))
    N.face(tp, "joy")
    press(btn, tp)
    Fr = friend(t0, t1, "shock", loc=(4.2, 4.6, 0), rot=facing((4.2, 4.6), (-1.7, 1.6)))
    Fr.act(tp + 0.1, "hands_head")
    flash = light("flash", "POINT", (0, 1, 6), 0, (1, 0.1, 0.1), 2.0)
    flash.data.keyframe_insert("energy", frame=F(tp))
    flash.data.energy = 9000
    flash.data.keyframe_insert("energy", frame=F(tp + 0.06))
    flash.data.energy = 600
    flash.data.keyframe_insert("energy", frame=F(t1))
    cam = Cam()
    cam.push(t0, t1, (-1.0, 2.2, 3.6), 9.0, 6.5, yaw=165, pitch=18, lens=22, yaw1=158, fstop=8)
    cam.crash(tp, 22, 34, 0.08)
    cam.handheld(2.5)
    sfx(tp, "bonk")
    sfx(tp + 0.05, "vine_boom")
    sfx(tp + 0.12, "bass_drop", 0.9)


# ================================================================== SCENE 2 - SERVER CHAOS
@T(6, L(3)[0], V.w(16), "SYSTEM: 'WARNING! NOOB HAS ACTIVATED' - giant red warning in the red sky")
def s06(t0, t1):
    obby(t0, t1, red_sky=1.0)
    banner("warn", "WARNING!", (0, 14, 9.5), "#ff2a2a", t0 + 0.05, 2.2)
    N = noob(t0, t1, "gasp")
    look_at(N, t0 + 0.1, (0, 14, 9.5))
    Fr = friend(t0, t1, "terror")
    look_at(Fr, t0 + 0.1, (0, 14, 9.5))
    for k, tt in enumerate((t0 + 0.4, t0 + 1.0, t0 + 1.6, t0 + 2.2)):
        lt = light(f"alarm{k}", "POINT", (0, 6, 8), 0, (1, 0.05, 0.05), 4.0)
        lt.data.keyframe_insert("energy", frame=F(tt))
        lt.data.energy = 6000
        lt.data.keyframe_insert("energy", frame=F(tt + 0.12))
        lt.data.energy = 0
        lt.data.keyframe_insert("energy", frame=F(tt + 0.4))
    cam = Cam()
    cam.push(t0, t1, (0, 4, 5.5), 15.0, 12.0, yaw=0, pitch=-6, lens=20)
    cam.handheld(2.0)
    sfx(t0, "alarm")


@T(7, V.w(16), L(4)[0], "'CHAOS MODE!' - floor tiles drop, players launch into the sky")
def s07(t0, t1):
    obby(t0, t1, red_sky=1.0, broken=(0.45, t0 + 0.15, 1.0))
    banner("chaos", "CHAOS MODE", (0, 14, 9.5), "#ff2a2a", t0, 2.0)
    flyers(t0, t1 + 1.5, 6)
    N = noob(t0, t1, "shock")
    N.act(t0 + 0.1, "shock")
    cam = Cam()
    cam.orbit(t0, t1, (0, 3, 2.5), 17, -30, 10, pitch=24, lens=20, fstop=8)
    cam.handheld(3.0)
    sfx(t0 + 0.1, "boom")
    sfx(t0 + 0.6, "metal_pipe")
    sfx(t0 + 0.3, "crowd", 0.7)


@T(8, L(4)[0], L(4)[1] + 0.1, "Friend: 'WHAT HAVE YOU DONE?!' hands on head, ducks dropping behind")
def s08(t0, t1):
    obby(t0, t1, red_sky=1.0, broken=(0.45, t0 - 1.5, 0.1))
    Fr = friend(t0, t1, "panic")
    Fr.act(t0, "hands_head")
    Fr.shake(t0 + 0.2, 3)
    say(Fr, 4, t0, t1, "shout")
    duck_rain(t0, t1, 4, seed=5, area=((-2, 8), (6, 14)))
    cam = Cam()
    cam.push(t0, t1, (FRIEND_P[0], FRIEND_P[1], 4.6), 4.8, 3.6, yaw=-14, pitch=-4, lens=28)
    cam.crash(t0 + 0.05, 28, 36, 0.1)
    cam.handheld(2.4)


@T(9, L(4)[1] + 0.1, L(5)[0], "CHAOS WIDE: giant ducks rain from the sky, players flying, floor gone")
def s09(t0, t1):
    obby(t0, t1, red_sky=1.0, broken=(0.55, t0 - 2.0, 0.1))
    flyers(t0, t1, 5, seed=4)
    ducks = duck_rain(t0, t1, 12, seed=7)
    N = noob(t0, t1, "terror", loc=(-1.0, -0.4, 0))
    N.panic(t0, t1)
    cam = Cam()
    cam.orbit(t0, t1, (0, 4, 2), 22, 30, -10, pitch=32, lens=18, fstop=11)
    cam.handheld(2.5)
    for k in range(4):
        sfx(t0 + 0.2 + k * 0.38, "duck_quack", 0.7)
    sfx(t0 + 0.9, "boom", 0.8)


@T(10, L(5)[0], L(5)[1] + 0.15, "Noob: 'I THINK IT'S A FEATURE!' shrug + grin, a duck lands next to him")
def s10(t0, t1):
    obby(t0, t1, red_sky=1.0, broken=(0.55, t0 - 2.0, 0.1))
    N = noob(t0, t1, "grin")
    N.act(t0 + 0.05, "shrug")
    say(N, 5, t0, t1)
    d = duck("side_duck", (NOOB_P[0] + 3.0, NOOB_P[1] + 1.5, 0), 1.6, -150)
    drop(d, t0 + 0.4, t0 + 0.75, 30, 0.0)
    cam = Cam()
    cam.push(t0, t1, (NOOB_P[0] + 1.0, NOOB_P[1], 4.2), 6.5, 5.2, yaw=10, pitch=3, lens=26)
    cam.handheld(1.4)
    sfx(t0 + 0.75, "bonk")
    sfx(t0 + 0.8, "duck_quack", 0.8)


@T(11, L(5)[1] + 0.15, L(6)[0], "Whip up: the sky goes dark purple, something huge is coming")
def s11(t0, t1):
    obby(t0, t1, red_sky=0.4, dark=0.8, broken=(0.55, t0 - 2.0, 0.1))
    N = noob(t0, t1, "lookup")
    look_at(N, t0, (0, 12, 14))
    cam = Cam()
    cam.whip(t0, t0 + 0.25, (NOOB_P[0] + 2, -6, 4.0), (NOOB_P[0], 0, 4.4), (0, -6, 2.0), (0, 12, 14), lens=22)
    cam.key(t1, (0, -6.5, 1.8), (0, 12, 15), lens=22)
    cam.handheld(1.0)
    sfx(t0 + 0.2, "rise")


# ================================================================== SCENE 3 - THE FINAL BOSS
@T(12, L(6)[0], L(7)[0], "SYSTEM: 'FINAL BOSS SPAWNED' - low angle, the boss rises behind the noob")
def s12(t0, t1):
    obby(t0, t1, red_sky=0.3, dark=0.85, broken=(0.55, t0 - 2.0, 0.1))
    B = boss(t0, t1, loc=(0, 9, -14))
    B.pose(t0 + 0.15, loc=(0, 9, -14))
    B.pose(t0 + 0.9, loc=(0, 9, 0))
    B.act(t0 + 0.9, "fists")
    W2.poof("bosspoof", (0, 9, 2), t0 + 0.85, 5.0, n=9)
    banner("bosstxt", "FINAL BOSS", (0, 24, 26), "#b04cff", t0 + 0.3, 2.6)
    N = noob(t0, t1, "terror", rot=180)
    N.pose(t0 + 0.6, rot=200)
    look_at(N, t0 + 0.7, (0, 9, 15))
    N.act(t0 + 0.7, "recoil")
    cam = Cam()
    cam.push(t0, t1, (0, 6, 9.0), 14.0, 12.0, yaw=8, pitch=-22, lens=18, yaw1=-4, fstop=8)
    cam.crash(t0 + 0.9, 18, 22, 0.1)
    cam.handheld(1.8)
    sfx(t0, "horror_sting")
    sfx(t0 + 0.9, "stomp")
    sfx(t0 + 0.9, "boom", 0.8)


@T(13, L(7)[0], L(7)[1] + 0.12, "Friend: 'RUN!' screaming close-up, crash zoom")
def s13(t0, t1):
    obby(t0, t1, red_sky=0.3, dark=0.85, broken=(0.55, t0 - 2.0, 0.1))
    Fr = friend(t0, t1, "scream")
    Fr.act(t0, "shock")
    say(Fr, 7, t0, t1, "shout")
    cam = Cam()
    cam.push(t0, t1, (FRIEND_P[0], FRIEND_P[1], 4.7), 3.6, 2.7, yaw=-6, pitch=0, lens=30)
    cam.crash(t0 + 0.02, 26, 40, 0.12)
    cam.handheld(3.0)


@T(14, L(7)[1] + 0.12, L(8)[0], "CHASE: noob runs for his life, the boss stomps after him")
def s14(t0, t1):
    obby(t0, t1, red_sky=0.3, dark=0.85, broken=(0.55, t0 - 4.0, 0.1))
    N = noob(t0, t1, "panic")
    N.run(t0, t1, (6.0, 2.0, 0), (-6.0, -1.0, 0))
    B = boss(t0, t1, loc=(11, 8, 0))
    B.walk(t0, t1, (11, 8, 0), (-1, 7, 0), rate=1.4, swing=26, arm=30, bob=0.4)
    B.face(t0, "furious")
    cam = Cam()
    cam.track(N, t0, t1, offset=(-3.0, -15.0, 3.0), look_up=6.0, lens=20, fstop=11)
    cam.handheld(2.2)
    for k in range(3):
        sfx(t0 + 0.1 + k * 0.42, "stomp", 0.9)
    sfx(t0, "footsteps", 0.6)


@T(15, L(8)[0], L(8)[1] + 0.1, "Noob stops: 'WAIT! I HAVE A PLAN!' - boss looms behind him")
def s15(t0, t1):
    obby(t0, t1, red_sky=0.3, dark=0.85, broken=(0.55, t0 - 4.0, 0.1))
    N = noob(t0, t1, "determined", loc=(-1.6, 0.4, 0))
    N.act(t0 + 0.02, "point")
    N.pose(t0 + 0.02, armR=(165, -10))
    say(N, 8, t0, t1, "shout")
    B = boss(t0, t1, loc=(2.5, 9, 0))
    B.act(t0 + 0.2, "reach")
    cam = Cam()
    cam.push(t0, t1, (-1.6, 0.4, 4.4), 7.0, 5.5, yaw=-20, pitch=-14, lens=22)
    cam.handheld(1.4)


@T(16, L(8)[1] + 0.1, L(9)[0], "He dives and presses it AGAIN... and everything FREEZES")
def s16(t0, t1):
    btn = obby(t0, t1, red_sky=0.3, dark=0.85, broken=(0.55, t0 - 4.0, 0.1))
    N = noob(t0, t1, "determined", loc=(-1.7, 1.6, 0), rot=facing((-1.7, 1.6), BTN))
    tp = t0 + 0.28
    N.act(t0, "reach")
    N.pose(tp, armR=(110, -20), torso=(0, 20, 0))
    press(btn, tp)
    B = boss(t0, t1, loc=(3.0, 8, 0))
    B.act(t0, "reach")
    B.pose(tp + 0.4, loc=(2.4, 6.8, 0))
    ducks = duck_rain(t0 - 0.4, t1, 6, seed=11, area=((-6, 6), (0, 10)))
    tf = tp + 0.42
    obs = [o for o in D.objects if o.animation_data]
    freeze_at(obs, tf)
    cam = Cam()
    cam.key(t0, (6.0, -7.0, 4.6), (-0.6, 2.8, 3.6), lens=20, focus=11.0, fstop=8)
    cam.key(tf, (5.2, -6.0, 4.4), (-0.6, 2.8, 3.6), lens=24, focus=10.0, fstop=8)
    cam.key(t1, (5.1, -5.9, 4.4), (-0.6, 2.8, 3.6), lens=25, focus=10.0, fstop=8)
    sfx(tp, "bonk")
    sfx(tp + 0.04, "vine_boom")
    sfx(tf, "glitch")


# ================================================================== SCENE 4 - THE PLOT TWIST
def frozen_world(t0, t1):
    obby(t0, t1, red_sky=0.0, dark=0.35, broken=(0.55, t0 - 6.0, 0.1))
    B = boss(t0, t1, loc=(2.4, 6.8, 0))
    B.act(t0 - 0.5, "reach")
    B.face(t0, "furious")
    rnd = random.Random(9)
    for i in range(7):
        duck(f"fduck{i}", (rnd.uniform(-8, 8), rnd.uniform(0, 12), rnd.uniform(3, 14)), rnd.uniform(1.2, 2.4),
             rnd.uniform(-180, 180)).rotation_euler[0] = rnd.uniform(-0.6, 0.6)
    for i in range(4):
        k = story.townie(10 + i, t0, t1, "scream")
        k.pose(t0, loc=(rnd.uniform(-8, 8), rnd.uniform(2, 12), rnd.uniform(6, 16)), rot=rnd.uniform(-90, 90),
               armL=(160, 40), armR=(150, 20), legL=(30, 10))
    return B


@T(17, L(9)[0], V.w(37), "SYSTEM: 'CONGRATULATIONS.' - frozen server, ducks hanging mid-air")
def s17(t0, t1):
    frozen_world(t0, t1)
    N = noob(t0, t1, "confused", loc=(-1.7, 1.6, 0), rot=facing((-1.7, 1.6), (0, -12)))
    banner("congrats", "CONGRATULATIONS", (0, 22, 17), "#ffd23f", t0 + 0.1, 2.0)
    cam = Cam()
    cam.orbit(t0, t1, (0, 4, 4), 20, -24, 4, pitch=14, lens=20, fstop=11)
    sfx(t0 + 0.05, "sparkle")


@T(18, V.w(37), L(10)[0], "'YOU ARE NOW THE SERVER OWNER' - a golden crown pops onto his head")
def s18(t0, t1):
    frozen_world(t0, t1)
    N = noob(t0, t1, "gasp", loc=(-1.7, 1.6, 0), rot=facing((-1.7, 1.6), (0, -12)))
    cr = add_crown(N)
    tc = t0 + 0.55
    for ob in [cr] + [o for o in D.objects if o.name.startswith("Noob_spk") or o.name == "Noob_gem"]:
        sets.set_obj_visible(ob, tc - 1 / 30, False)
        sets.set_obj_visible(ob, tc, True)
    W2.poof("crownpoof", (-1.7, 1.6, 5.8), tc, 0.6)
    N.face(tc + 0.1, "joy")
    N.act(tc + 0.1, "cheer")
    banner("owner", "SERVER OWNER", (0, 22, 14), "#ffd23f", t0 + 0.2, 2.2)
    cam = Cam()
    cam.push(t0, t1, (-1.7, 1.6, 4.8), 6.0, 3.8, yaw=-6, pitch=-8, lens=28)
    cam.crash(tc, 28, 34, 0.1)
    cam.handheld(0.6)
    sfx(tc, "rise")
    sfx(tc + 0.05, "sparkle")
    sfx(tc + 0.4, "cheer", 0.5)


@T(19, L(10)[0], L(11)[0], "Friend: 'BRO BECAME ADMIN?!' - record scratch, jaw on the floor")
def s19(t0, t1):
    frozen_world(t0, t1)
    Fr = friend(t0, t1, "shock")
    Fr.act(t0 + 0.05, "recoil")
    say(Fr, 10, t0, t1, "shout")
    cam = Cam()
    cam.push(t0, t1, (FRIEND_P[0], FRIEND_P[1], 4.6), 4.2, 3.2, yaw=-16, pitch=-2, lens=30)
    cam.crash(t0 + 0.05, 30, 38, 0.08)
    cam.handheld(1.4)
    sfx(t0 - 0.05, "record_scratch")


@T(20, L(11)[0], L(12)[0], "Noob, crowned: 'FIRST RULE...' slow dramatic push")
def s20(t0, t1):
    frozen_world(t0, t1)
    N = noob(t0, t1, "smug", loc=(-1.7, 1.6, 0), rot=facing((-1.7, 1.6), (0, -12)), crown=True)
    N.act(t0 + 0.1, "think")
    say(N, 11, t0, t1)
    cam = Cam()
    cam.push(t0, t1, (-1.7, 1.6, 5.0), 6.5, 4.6, yaw=12, pitch=-6, lens=28, yaw1=4)


@T(21, L(12)[0], L(12)[1] + 0.12, "EXTREME CLOSE-UP: 'EVERYONE GETS A FREE DUCK.'")
def s21(t0, t1):
    frozen_world(t0, t1)
    N = noob(t0, t1, "grin", loc=(-1.7, 1.6, 0), rot=facing((-1.7, 1.6), (0, -12)), crown=True)
    say(N, 12, t0, t1)
    hx, hy = -1.7, 1.6
    cam = Cam()
    cam.push(t0, t1, (hx, hy, 4.62), 3.4, 2.7, yaw=-8, pitch=0, lens=36, fstop=4)
    cam.handheld(0.4)


@T(22, L(12)[1] + 0.12, L(12)[1] + 0.95, "QUACK: a gigantic duck drops on the boss")
def s22(t0, t1):
    frozen_world(t0, t1)
    N = noob(t0, t1, "joy", loc=(-1.7, 1.6, 0), rot=facing((-1.7, 1.6), (0, -12)), crown=True)
    N.act(t0, "cheer")
    Fr = friend(t0, t1, "gasp")
    g = duck("mega_duck", (2.4, 8.5, 0), 5.5, -170)
    drop(g, t0, t0 + 0.32, 50, 0.0)
    W2.poof("duckpoof", (2.4, 8.5, 2), t0 + 0.32, 4.0, n=9)
    cam = Cam()
    cam.push(t0, t1, (0, 5, 6), 20.0, 18.0, yaw=-6, pitch=10, lens=18, fstop=11)
    cam.crash(t0 + 0.32, 18, 22, 0.08)
    cam.handheld(3.0)
    sfx(t0 + 0.05, "duck_quack")
    sfx(t0 + 0.32, "thud")


@T(23, L(12)[1] + 0.95, L(12)[1] + 1.75, "MASSIVE EXPLOSION of confetti and smoke")
def s23(t0, t1):
    frozen_world(t0, t1)
    for k in range(5):
        W2.poof(f"boom{k}", (random.uniform(-6, 6), random.uniform(0, 10), random.uniform(1, 6)), t0 + k * 0.06, 6.0,
                n=9, seed=k)
    story.confetti("cf", (0, 4, 8), (10, 8, 4), t0, 1.2, 140, seed=3)
    bl = light("blast", "POINT", (0, 3, 5), 0, (1.0, 0.7, 0.3), 6.0)
    bl.data.keyframe_insert("energy", frame=F(t0))
    bl.data.energy = 30000
    bl.data.keyframe_insert("energy", frame=F(t0 + 0.08))
    bl.data.energy = 2000
    bl.data.keyframe_insert("energy", frame=F(t1))
    cam = Cam()
    cam.push(t0, t1, (0, 4, 4), 22.0, 26.0, yaw=0, pitch=12, lens=18, fstop=11)
    cam.handheld(4.0)
    sfx(t0, "boom")
    sfx(t0 + 0.05, "confetti")


@T(24, L(12)[1] + 1.75, V.end, "CUT TO BLACK: PART 2???")
def s24(t0, t1):
    world((0.0, 0.0, 0.0), 0.0)
    banner("part2", "PART 2???", (0, 10, 4.6), "#ffd23f", t0 + 0.15, 1.5)
    duck("endduck", (0, 10, 0.4), 0.9, -180)
    light("endkey", "AREA", (0, 4, 7), 600, (1, 1, 1), 4.0, rot=(-40, 0, 0))
    cam = Cam()
    cam.push(t0, t1, (0, 10, 3.6), 14.0, 12.5, yaw=0, pitch=2, lens=30, fstop=11)
    sfx(t0 + 0.15, "ding")
