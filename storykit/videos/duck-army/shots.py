"""duck-army (PART 2 of forbidden-button): the free ducks multiply into an army, the boss returns, the friend
steals the crown, the Duck King spawns, two buttons, and every duck turns into a noob. Four voices; timings from
audio/lines.json. Helpers are shared with forbidden-button/shots.py (copied below)."""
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


# ================================================================== PART 2 helpers
def duck(name, loc, s=1.0, rot=0, coll=None, red=False, crown=False):
    y = mat("duck_y", hexc("#ffd21f"), 0.35)
    o = mat("duck_o", hexc("#ff8a1e"), 0.4)
    k = (mat("duck_red", hexc("#ff1a1a"), 0.2, emit=hexc("#ff1a1a"), estr=10.0) if red
         else mat("duck_k", hexc("#111111"), 0.3))
    root = empty(name, loc, coll=coll, rot=(0, 0, rot))
    root.scale = (s,) * 3
    sphere(name + "_body", 1.0, (0, 0, 1.0), y, scale=(1.0, 1.25, 0.8), parent=root, coll=coll)
    sphere(name + "_tail", 0.4, (0, 1.15, 1.35), y, parent=root, coll=coll)
    sphere(name + "_head", 0.62, (0, -0.85, 2.0), y, parent=root, coll=coll)
    box(name + "_beak", (0.55, 0.5, 0.18), (0, -1.45, 1.9), o, 0.08, parent=root, coll=coll)
    for sx in (-1, 1):
        sphere(name + f"_eye{sx}", 0.1 if not red else 0.13, (sx * 0.28, -1.33, 2.18), k, parent=root, coll=coll)
    if crown:
        gold = mat("crown_gold", hexc("#ffcc33"), 0.25, metal=0.9, emit=hexc("#ffb000"), estr=0.8)
        cyl(name + "_crown", 0.45, 0.3, (0, -0.85, 2.7), gold, 24, bev=0.03, parent=root, coll=coll)
        for q in range(5):
            a = q / 5 * math.tau
            box(name + f"_cs{q}", (0.14, 0.07, 0.36), (math.cos(a) * 0.4, -0.85 + math.sin(a) * 0.4, 2.95), gold, 0.02,
                parent=root, coll=coll)
    return root


_SRC = {}


def duck_src(red=False):
    key = "DUCKSRC_RED" if red else "DUCKSRC"
    if D.collections.get(key) is None:
        c = D.collections.new(key)
        duck(key + "_d", (0, 0, 0), 1.0, 0, coll=c, red=red)
    return D.collections[key]


def noob_src(t0, t1):
    if D.collections.get("NOOBSRC") is None:
        c = D.collections.new("NOOBSRC")
        n = chars.Char("ArmyNoob", skin="#f5cd30", shirt="#1f6fbf", pants="#8fbf3a", hair="bald", face="kid", coll=c)
        n.face(t0, "joy")
        n.act(t0, "cheer")
        for k in range(int((t1 - t0) / 0.5) + 1):
            n.jump(t0 + k * 0.5 + 0.05, 0.9, 0.42)
    return D.collections["NOOBSRC"]


def sea(src, n, area, seed=1, scale=(0.7, 1.4), z=(0.0, 0.0), face=None, bob=True, prefix="sea", rot_range=180):
    """n instances of src scattered over area ((x0,x1),(y0,y1)); deterministic for a seed."""
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        x, y = rnd.uniform(*area[0]), rnd.uniform(*area[1])
        s = rnd.uniform(*scale)
        r = rnd.uniform(-rot_range, rot_range) if face is None else facing((x, y), face) + rnd.uniform(-15, 15)
        ob = instance(f"{prefix}{seed}_{i}", src, (x, y, rnd.uniform(*z)), (s, s, s), rot=(0, 0, r))
        if bob:
            noise(ob, "location", 2, 0.12, rnd.uniform(6, 12))
            noise(ob, "rotation_euler", 1, 0.05, 14)
        out.append(ob)
    return out


def pop_in(obs, t0, spread, seed=0):
    """Scale every object from 0 to its size with a staggered pop (multiplying ducks)."""
    rnd = random.Random(seed)
    for ob in obs:
        s = tuple(ob.scale)
        t = t0 + rnd.uniform(0, spread)
        ob.scale = (0.001,) * 3
        ob.keyframe_insert("scale", frame=F(t0 - 0.05))
        ob.keyframe_insert("scale", frame=F(t))
        ob.scale = tuple(v * 1.25 for v in s)
        ob.keyframe_insert("scale", frame=F(t + 0.1))
        ob.scale = s
        ob.keyframe_insert("scale", frame=F(t + 0.2))


def turn_to(obs, t, pt, dur=0.25):
    for ob in obs:
        ob.keyframe_insert("rotation_euler", index=2, frame=F(t))
        ob.rotation_euler[2] = math.radians(facing((ob.location[0], ob.location[1]), pt))
        ob.keyframe_insert("rotation_euler", index=2, frame=F(t + dur))


def swap(a_obs, b_obs, t, seed=0, spread=0.0):
    """Hide a_obs and show b_obs at t (staggered over spread)."""
    rnd = random.Random(seed)
    for ob in b_obs:
        sets.set_obj_visible(ob, 0.0, False)
    for a, b in zip(a_obs, b_obs):
        ts = t + rnd.uniform(0, spread)
        sets.set_obj_visible(a, ts, False)
        sets.set_obj_visible(b, ts, True)
    for b in b_obs[len(a_obs):]:
        sets.set_obj_visible(b, t + spread, True)


def duck_world(t0, t1, mood="gold", broken=True):
    """The obby after part 1: half the floor gone, the sky tinted by the mood."""
    obby(t0, t1, broken=(0.45, -10.0, 0.1) if broken else None)
    skies = {"gold": ((0.55, 0.35, 0.05), (1.0, 0.85, 0.35)), "red": ((0.25, 0.02, 0.04), (0.9, 0.2, 0.1)),
             "storm": ((0.04, 0.02, 0.08), (0.35, 0.12, 0.3)), "blue": ((0.03, 0.14, 0.72), (0.25, 0.55, 0.98))}
    top, bot = skies[mood]
    W.sky(1.0, top=top, bottom=bot)


DSEA_AREA = ((-9, 9), (-3, 12))
THRONE = (0.0, 2.0, 0.0)


def throne(coll=None):
    rnd = random.Random(21)
    for i in range(16):
        a, r = rnd.uniform(0, math.tau), rnd.uniform(0, 1.9)
        duck(f"throne{i}", (THRONE[0] + math.cos(a) * r, THRONE[1] + math.sin(a) * r, rnd.uniform(0, 2.2)),
             rnd.uniform(0.8, 1.3), rnd.uniform(-180, 180))
    return (THRONE[0], THRONE[1], 3.6)


def lightning(t, loc=(0, 30, 30)):
    lt = light(f"bolt{int(t * 100)}", "SUN", loc, 0, (0.8, 0.85, 1.0), 1.0, rot=(30, 0, 10))
    for dt, e in ((0, 0), (0.03, 25), (0.1, 3), (0.14, 18), (0.3, 0)):
        lt.data.energy = e
        lt.data.keyframe_insert("energy", frame=F(t + dt))
    sfx(t, "thunder")


def two_buttons(t_show=None):
    out = {}
    for name, x, col, label in (("undo", -2.6, "#2fd36b", "UNDO"), ("more", 2.6, "#ffd21f", "MORE\nDUCKS")):
        cyl(f"ped_{name}", 1.0, 2.4, (x, 6.0, 1.2), mat("pedestal", hexc("#3a3d46"), 0.4, metal=0.3), 32, bev=0.08)
        b = cyl(f"btn_{name}", 0.85, 0.5, (x, 6.0, 2.65), mat(f"btn_{name}", hexc(col), 0.2, emit=hexc(col), estr=1.6),
                40, bev=0.1)
        tx = text(f"lbl_{name}", label, (x, 5.2, 4.4), 0.62, mat(f"lbl_{name}", hexc(col), 0.3, emit=hexc(col), estr=4),
                  extrude=0.05, font=FONT)
        out[name] = b
        if t_show is not None:
            for ob in (b, tx, D.objects[f"ped_{name}"]):
                sets.set_obj_visible(ob, 0.0, False)
                sets.set_obj_visible(ob, t_show, True)
            W2.poof(f"bp_{name}", (x, 6.0, 2.0), t_show, 1.2)
    return out


def W_(i, k):
    """Start time of the k-th word of line i."""
    return V.words[LINES[i]["w0"] + k]["start"]


# ================================================================== PART 2 - THE DUCK ARMY
@T(1, 0.0, W_(1, 0), "HOOK: the crowned noob on a throne of ducks, push in")
def s01(t0, t1):
    duck_world(t0, t1, "gold")
    seat = throne()
    sea(duck_src(), 60, DSEA_AREA, seed=1, face=(0, -14))
    N = noob(t0, t1, "smug", loc=seat, rot=0, crown=True)
    N.pose(t0, legL=(85, 6), legR=(85, -6), armL=(30, 40), armR=(30, 40))
    N.act(t0 + 0.6, "shrug")
    say(N, 0, t0, t1)
    cam = Cam()
    cam.push(t0, t1, (0, 2, 5.6), 11.0, 5.5, yaw=0, pitch=6, lens=26, fstop=5.6)
    cam.crash(t0 + 0.05, 20, 26, 0.2)
    cam.handheld(0.8)
    sfx(t0 + 0.05, "choir_sting", 0.8)
    sfx(t0 + 1.2, "duck_quack", 0.6)


@T(2, W_(1, 0), W_(1, 1), "'WORST.' - pull back: ducks everywhere")
def s02(t0, t1):
    duck_world(t0, t1, "gold")
    seat = throne()
    sea(duck_src(), 120, ((-16, 16), (-6, 20)), seed=2, face=(0, -20))
    noob(t0, t1, "worried", loc=seat, rot=0, crown=True).pose(t0, legL=(85, 6), legR=(85, -6))
    cam = Cam()
    cam.push(t0, t1, (0, 3, 3), 12.0, 22.0, yaw=0, pitch=14, lens=22, fstop=11)
    cam.handheld(1.0)
    sfx(t0, "thud")


@T(3, W_(1, 1), W_(1, 2), "'IDEA.' - close on his face, eye twitch")
def s03(t0, t1):
    duck_world(t0, t1, "gold")
    seat = throne()
    N = noob(t0, t1, "sus", loc=seat, rot=0, crown=True)
    N.pose(t0, legL=(85, 6), legR=(85, -6))
    cam = Cam()
    cam.push(t0, t1, (seat[0], seat[1], seat[2] + 4.62), 3.4, 2.8, yaw=6, pitch=0, lens=36, fstop=4)
    cam.handheld(0.8)
    sfx(t0, "thud")


@T(4, W_(1, 2), LINES[2]["start"], "'EVER.' - aerial: an ocean of ducks, the obby is buried")
def s04(t0, t1):
    duck_world(t0, t1, "gold")
    throne()
    sea(duck_src(), 320, ((-30, 30), (-20, 40)), seed=3, scale=(0.8, 1.6))
    cam = Cam()
    cam.push(t0, t1, (0, 6, 0), 40.0, 52.0, yaw=8, pitch=58, lens=20, yaw1=16, fstop=16)
    cam.handheld(0.6)
    sfx(t0, "thud")
    sfx(t0 + 0.2, "duck_swarm", 0.8)


@T(5, LINES[2]["start"], W_(2, 3), "SYSTEM: 'WARNING. DUCK POPULATION' - yellow alert in the sky")
def s05(t0, t1):
    duck_world(t0, t1, "gold")
    banner("warn2", "WARNING!", (0, 22, 15), "#ffd21f", t0 + 0.05, 2.4)
    ds = sea(duck_src(), 80, DSEA_AREA, seed=4, face=(0, -14))
    N = noob(t0, t1, "gasp", crown=True)
    look_at(N, t0 + 0.1, (0, 22, 15))
    Fr = friend(t0, t1, "worried")
    look_at(Fr, t0 + 0.1, (0, 22, 15))
    cam = Cam()
    cam.push(t0, t1, (0, 4, 5.5), 16.0, 13.0, yaw=0, pitch=-6, lens=20, fstop=8)
    cam.handheld(1.5)
    sfx(t0, "alarm")


@T(6, W_(2, 3), LINES[3]["start"], "'TEN THOUSAND' - counter pops and ducks multiply in waves")
def s06(t0, t1):
    duck_world(t0, t1, "gold")
    banner("count", "DUCKS: 10,000", (0, 20, 12), "#ffd21f", t0, 2.0)
    ds = sea(duck_src(), 220, ((-16, 16), (-5, 22)), seed=5, face=(0, -20))
    pop_in(ds, t0, t1 - t0 - 0.2, seed=5)
    cam = Cam()
    cam.push(t0, t1, (0, 6, 2), 24.0, 28.0, yaw=-10, pitch=24, lens=20, fstop=11)
    cam.handheld(1.2)
    for k in range(4):
        sfx(t0 + k * 0.35, "pop", 0.7)
    sfx(t0 + 0.1, "duck_swarm")


@T(7, LINES[3]["start"], LINES[3]["end"] + 0.15, "Friend: 'BRO, THEY'RE MULTIPLYING!' ducks popping around him")
def s07(t0, t1):
    duck_world(t0, t1, "gold")
    Fr = friend(t0, t1, "panic")
    Fr.act(t0, "hands_head")
    Fr.shake(t0 + 0.3, 3)
    say(Fr, 3, t0, t1, "shout")
    ds = sea(duck_src(), 40, ((FRIEND_P[0] - 5, FRIEND_P[0] + 5), (FRIEND_P[1] - 1, FRIEND_P[1] + 8)), seed=6,
             face=(FRIEND_P[0], FRIEND_P[1]))
    ds = [d for d in ds if (Vector(d.location.xy) - Vector(FRIEND_P[:2])).length > 1.8]
    pop_in(ds, t0, t1 - t0, seed=6)
    cam = Cam()
    cam.push(t0, t1, (FRIEND_P[0], FRIEND_P[1], 4.4), 6.0, 4.6, yaw=-14, pitch=4, lens=26)
    cam.crash(t0 + 0.05, 26, 32, 0.1)
    cam.handheld(2.2)
    for k in range(5):
        sfx(t0 + 0.1 + k * 0.3, "pop", 0.6)


@T(8, LINES[3]["end"] + 0.15, LINES[5]["start"], "Noob: 'RELAX. DUCKS ARE HARMLESS.' ...every duck slowly turns to look")
def s08(t0, t1):
    duck_world(t0, t1, "gold")
    N = noob(t0, t1, "smug", crown=True)
    N.act(t0 + 0.05, "cross")
    say(N, 4, t0, t1)
    ds = sea(duck_src(), 90, ((-12, 12), (2, 18)), seed=8, bob=False, rot_range=180)
    turn_to(ds, LINES[4]["end"] - 0.2, (NOOB_P[0], NOOB_P[1] - 2), dur=0.35)
    cam = Cam()
    cam.push(t0, t1, (NOOB_P[0], NOOB_P[1], 4.2), 7.5, 6.0, yaw=24, pitch=6, lens=24, fstop=5.6)
    cam.handheld(0.6)
    sfx(LINES[4]["end"] - 0.2, "record_scratch", 0.8)


@T(9, LINES[5]["start"], LINES[6]["start"], "SYSTEM: 'DUCK ARMY ACTIVATED.' red eyes light up, the army marches")
def s09(t0, t1):
    duck_world(t0, t1, "red")
    tg = t0 + 0.55
    calm = sea(duck_src(), 180, ((-14, 14), (3, 26)), seed=9, face=(0, -20), bob=False)
    red = sea(duck_src(True), 180, ((-14, 14), (3, 26)), seed=9, face=(0, -20), bob=False, prefix="red")
    swap(calm, red, tg, seed=9, spread=0.25)
    for ob in red:
        ob.keyframe_insert("location", frame=F(tg))
        ob.location[1] -= 3.0
        ob.keyframe_insert("location", frame=F(t1))
        noise(ob, "location", 2, 0.25, 4)
    banner("army", "DUCK ARMY", (0, 34, 16), "#ff2a2a", tg, 2.8)
    cam = Cam()
    cam.push(t0, t1, (0, 6, 2.5), 14.0, 11.0, yaw=0, pitch=8, lens=18, fstop=8)
    cam.handheld(1.6)
    sfx(t0 + 0.05, "deep_horn")
    sfx(tg, "glitch")
    sfx(tg + 0.3, "stomp")
    sfx(tg + 0.7, "stomp")


@T(10, LINES[6]["start"], LINES[7]["start"], "Friend: 'HARMLESS?!' scream, red-eyed ducks swarm in, lightning")
def s10(t0, t1):
    duck_world(t0, t1, "storm")
    Fr = friend(t0, t1, "scream")
    Fr.act(t0, "recoil")
    say(Fr, 6, t0, t1, "shout")
    red = sea(duck_src(True), 60, ((-4, 10), (0, 12)), seed=10, face=(FRIEND_P[0], FRIEND_P[1]))
    for ob in red:
        ob.keyframe_insert("location", frame=F(t0))
        p = Vector(ob.location)
        d = (Vector((FRIEND_P[0], FRIEND_P[1], 0)) - p) * 0.35
        ob.location = p + d
        ob.keyframe_insert("location", frame=F(t1))
    cam = Cam()
    cam.push(t0, t1, (FRIEND_P[0], FRIEND_P[1], 4.6), 4.0, 3.0, yaw=-8, pitch=0, lens=30)
    cam.crash(t0 + 0.02, 24, 40, 0.12)
    cam.handheld(3.0)
    lightning(t0 + 0.5)
    sfx(t0 + 0.6, "duck_swarm")


# ------------------------------------------------------------------ the boss returns
@T(11, LINES[7]["start"], W_(7, 4), "The duck pile EXPLODES: the boss bursts out, ducks flying")
def s11(t0, t1):
    duck_world(t0, t1, "storm")
    B = boss(t0, t1, loc=(2.4, 8.0, -12))
    tb = t0 + 0.25
    B.pose(tb, loc=(2.4, 8.0, -12))
    B.pose(tb + 0.35, loc=(2.4, 8.0, 0))
    B.act(tb + 0.35, "fists")
    say(B, 7, t0, t1, "shout")
    rnd = random.Random(11)
    for i in range(14):
        d = duck(f"burst{i}", (2.4 + rnd.uniform(-3, 3), 8 + rnd.uniform(-3, 3), 0), rnd.uniform(1.0, 2.0),
                 rnd.uniform(-180, 180))
        d.keyframe_insert("location", frame=F(tb))
        d.location = (d.location[0] + rnd.uniform(-10, 10), d.location[1] + rnd.uniform(-6, 6), rnd.uniform(10, 24))
        d.keyframe_insert("location", frame=F(tb + 0.9))
        set_interp(d, "location", F(tb), "BEZIER", "EASE_OUT")
        spin(d, tb, tb + 1.0, 0)
    sea(duck_src(), 50, ((-6, 12), (4, 14)), seed=12)
    W2.poof("bossburst", (2.4, 11, 1.5), tb + 0.3, 2.6, n=7)
    cam = Cam()
    cam.push(t0, t1, (2.4, 8, 9.5), 22.0, 18.0, yaw=-6, pitch=-14, lens=18, fstop=11)
    cam.crash(tb + 0.35, 18, 24, 0.1)
    cam.handheld(3.0)
    sfx(tb + 0.3, "boom")
    sfx(tb + 0.35, "duck_swarm", 0.8)


@T(12, W_(7, 4), LINES[8]["start"], "Boss close-up: '...BURIED ME IN DUCKS!' a duck still sits on his head")
def s12(t0, t1):
    duck_world(t0, t1, "storm")
    B = boss(t0, t1, loc=(2.4, 8.0, 0))
    B.face(t0, "furious")
    B.act(t0 + 0.05, "fists")
    say(B, 7, t0, t1, "shout")
    hd = duck("headduck", (0, 0, 0.62), 0.45, 0)
    hd.parent = B.head
    hd.location = (0, 0, 0.62)
    hd.scale = (0.45 / B.root.scale[0],) * 3
    cam = Cam()
    hz = 4.62 * 3.4
    cam.push(t0, t1, (2.4, 8.0, hz), 14.0, 11.0, yaw=-4, pitch=-6, lens=26, fstop=8)
    cam.crash(LINES[7]["end"] - 0.45, 26, 34, 0.1)
    cam.handheld(2.4)
    sfx(LINES[7]["end"] - 0.45, "vine_boom")
    sfx(t1 - 0.2, "duck_quack", 0.8)


@T(13, LINES[8]["start"], LINES[9]["start"], "Noob: 'OKAY, THAT ONE'S FAIR.' shrug")
def s13(t0, t1):
    duck_world(t0, t1, "storm")
    N = noob(t0, t1, "bored", crown=True)
    N.act(t0 + 0.1, "shrug")
    N.nod(t0 + 0.6, 2)
    say(N, 8, t0, t1)
    cam = Cam()
    cam.push(t0, t1, (NOOB_P[0], NOOB_P[1], 4.6), 4.4, 3.8, yaw=10, pitch=2, lens=30)
    cam.handheld(0.8)


# ------------------------------------------------------------------ the betrayal
@T(14, LINES[9]["start"], W_(9, 4), "Friend lunges: 'GIVE ME THAT CROWN!' and snatches it")
def s14(t0, t1):
    duck_world(t0, t1, "storm")
    ts = t0 + 0.75
    N = noob(t0, t1, "gasp", loc=(-1.2, -0.6, 0), crown=True)
    crown_parts = [o for o in D.objects if o.name.startswith(("Noob_crown", "Noob_spk", "Noob_gem"))]
    for ob in crown_parts:
        sets.set_obj_visible(ob, ts, False)
    Fr = friend(t0, t1, "angry", loc=(2.4, -0.8, 0), rot=facing((2.4, -0.8), (-1.2, -0.6)))
    Fr.act(t0 + 0.05, "reach")
    Fr.pose(ts - 0.15, loc=(0.6, -0.7, 0))
    Fr.pose(ts + 0.25, loc=(1.6, -0.8, 0))
    say(Fr, 9, t0, t1, "shout")
    fc = add_crown(Fr)
    for ob in [o for o in D.objects if o.name.startswith(("Friend_crown", "Friend_spk", "Friend_gem"))]:
        sets.set_obj_visible(ob, 0.0, False)
        sets.set_obj_visible(ob, ts, True)
    N.face(ts + 0.05, "shock")
    cam = Cam()
    cam.push(t0, t1, (0.4, -0.7, 4.4), 8.5, 7.0, yaw=0, pitch=4, lens=24, fstop=8)
    cam.handheld(1.6)
    sfx(ts - 0.1, "whoosh")
    sfx(ts, "click")


@T(15, W_(9, 4), LINES[10]["start"], "Friend, crowned: 'I'M THE ADMIN NOW!' villain laugh")
def s15(t0, t1):
    duck_world(t0, t1, "storm")
    Fr = friend(t0, t1, "grin")
    add_crown(Fr)
    Fr.act(t0 + 0.05, "cheer")
    say(Fr, 9, t0, t1, "shout")
    cam = Cam()
    cam.push(t0, t1, (FRIEND_P[0], FRIEND_P[1], 4.8), 6.0, 4.0, yaw=-12, pitch=-14, lens=26)
    cam.handheld(1.0)
    lightning(t0 + 0.4)
    sfx(t0 + 0.1, "choir_sting", 0.7)


@T(16, LINES[10]["start"], W_(10, 3), "SYSTEM: 'NEW ADMIN DETECTED.' the sky turns blood red")
def s16(t0, t1):
    duck_world(t0, t1, "red")
    banner("newadmin", "NEW ADMIN", (0, 22, 15), "#ff2a2a", t0 + 0.05, 2.4)
    Fr = friend(t0, t1, "smug")
    add_crown(Fr)
    N = noob(t0, t1, "worried")
    sea(duck_src(True), 80, ((-12, 12), (4, 20)), seed=16, face=(0, -14))
    cam = Cam()
    cam.orbit(t0, t1, (0, 2, 3.5), 15, -20, 12, pitch=10, lens=20, fstop=8)
    cam.handheld(1.2)
    sfx(t0, "glitch")


@T(17, W_(10, 3), LINES[11]["start"], "'CHAOS LEVEL: MAXIMUM' - storm, lightning, the floor cracks apart")
def s17(t0, t1):
    obby(t0, t1, broken=(0.75, t0 + 0.1, 1.2))
    W.sky(1.0, top=(0.04, 0.02, 0.08), bottom=(0.5, 0.05, 0.08))
    banner("max", "CHAOS: MAX", (0, 22, 14), "#ff2a2a", t0, 2.6)
    flyers(t0, t1 + 1, 5, seed=17)
    sea(duck_src(True), 120, ((-16, 16), (-4, 24)), seed=17, face=(0, -20))
    cam = Cam()
    cam.push(t0, t1, (0, 4, 2), 22.0, 26.0, yaw=14, pitch=26, lens=18, fstop=11)
    cam.handheld(3.2)
    lightning(t0 + 0.2)
    lightning(t0 + 1.1, (10, 30, 30))
    sfx(t0 + 0.3, "boom")


@T(18, LINES[11]["start"], LINES[12]["start"], "Friend: 'WAIT. WHAT DOES THAT MEAN?' the ground starts shaking")
def s18(t0, t1):
    duck_world(t0, t1, "storm")
    Fr = friend(t0, t1, "worried")
    add_crown(Fr)
    Fr.act(t0 + 0.1, "think")
    say(Fr, 11, t0, t1)
    look_at(Fr, LINES[11]["end"], (0, 20, 14))
    Fr.face(LINES[11]["end"], "lookup")
    cam = Cam()
    cam.push(t0, t1, (FRIEND_P[0], FRIEND_P[1], 4.6), 4.6, 4.0, yaw=-10, pitch=2, lens=28)
    cam.handheld(1.0)
    cam.shake(0.012, 3)
    sfx(LINES[11]["end"], "deep_horn")


# ------------------------------------------------------------------ the Duck King
@T(19, LINES[12]["start"], LINES[13]["start"], "SYSTEM: 'DUCK KING SPAWNED.' a colossal crowned duck rises")
def s19(t0, t1):
    duck_world(t0, t1, "storm")
    k = duck("duck_king", (0, 30, -40), 11.0, -180, red=True, crown=True)
    tk = t0 + 0.15
    k.keyframe_insert("location", frame=F(tk))
    k.location = (0, 30, 0)
    k.keyframe_insert("location", frame=F(tk + 1.2))
    set_interp(k, "location", F(tk), "BEZIER", "EASE_OUT")
    sea(duck_src(True), 140, ((-20, 20), (6, 40)), seed=19, face=(0, -14))
    N = noob(t0, t1, "terror", rot=180)
    N.pose(t0 + 0.4, rot=200)
    Fr = friend(t0, t1, "terror", rot=170)
    add_crown(Fr)
    banner("king", "DUCK KING", (0, 60, 52), "#ff2a2a", tk + 0.9, 5.0)
    cam = Cam()
    cam.push(t0, t1, (0, 18, 18), 32.0, 28.0, yaw=0, pitch=-16, lens=18, fstop=16)
    cam.crash(tk + 1.2, 18, 22, 0.1)
    cam.handheld(2.0)
    sfx(t0, "choir_sting")
    sfx(tk + 0.2, "deep_horn")
    sfx(tk + 1.2, "boom")
    sfx(tk + 1.3, "duck_quack")


# ------------------------------------------------------------------ two buttons
@T(20, LINES[13]["start"], LINES[14]["start"], "Noob: 'LOOK! TWO BUTTONS!' whip pan as they poof into existence")
def s20(t0, t1):
    duck_world(t0, t1, "storm")
    two_buttons(t0 + 0.35)
    N = noob(t0, t1, "gasp", loc=(-1.0, -1.5, 0))
    N.act(t0 + 0.05, "point")
    say(N, 13, t0, t1, "shout")
    cam = Cam()
    cam.whip(t0, t0 + 0.3, (-3, -6, 4.6), (-1.0, -1.5, 4.6), (0, -5.5, 4.2), (0, 6, 3.0), lens=22)
    cam.key(t1, (0, -5.2, 4.2), (0, 6, 3.0), lens=24)
    cam.handheld(1.0)
    sfx(t0 + 0.35, "poof")
    sfx(t0 + 0.4, "sparkle")


@T(21, LINES[14]["start"], W_(14, 1), "Insert: the green UNDO button")
def s21(t0, t1):
    duck_world(t0, t1, "storm")
    two_buttons()
    cam = Cam()
    cam.push(t0, t1, (-2.6, 6.0, 3.4), 5.0, 3.8, yaw=0, pitch=12, lens=30, fstop=4)
    cam.handheld(0.6)
    Fr = friend(t0, t1, "confused", loc=(4.8, 1.2, 0))
    add_crown(Fr)
    say(Fr, 14, t0, t1)
    sfx(t0, "ding", 0.7)


@T(22, W_(14, 1), W_(14, 2), "Insert: ...and the yellow MORE DUCKS button")
def s22(t0, t1):
    duck_world(t0, t1, "storm")
    two_buttons()
    cam = Cam()
    cam.push(t0, t1, (2.6, 6.0, 3.4), 5.0, 3.8, yaw=0, pitch=12, lens=30, fstop=4)
    cam.handheld(0.6)
    sfx(t0, "duck_quack", 0.7)


@T(23, W_(14, 2), LINES[15]["start"], "Friend: 'MORE DUCKS?!' crash zoom, the Duck King looms behind")
def s23(t0, t1):
    duck_world(t0, t1, "storm")
    duck("duck_king", (0, 30, 0), 11.0, -180, red=True, crown=True)
    Fr = friend(t0, t1, "panic")
    add_crown(Fr)
    Fr.act(t0, "hands_head")
    say(Fr, 14, t0, t1, "shout")
    cam = Cam()
    cam.push(t0, t1, (FRIEND_P[0], FRIEND_P[1], 4.8), 6.0, 4.2, yaw=-18, pitch=-8, lens=24, fstop=8)
    cam.crash(t0 + 0.05, 24, 32, 0.1)
    cam.handheld(2.4)
    sfx(t0 + 0.05, "vine_boom")


@T(24, LINES[15]["start"], LINES[16]["start"], "Noob: 'EENY, MEENY...' finger swings between the buttons... SLAM")
def s24(t0, t1):
    duck_world(t0, t1, "storm")
    bt = two_buttons()
    duck("duck_king", (0, 30, 0), 11.0, -180, red=True, crown=True)
    N = noob(t0, t1, "sus", loc=(0, 3.4, 0), rot=180)
    light("facefill", "POINT", (0, 5.6, 5.2), 1400, (1, 0.95, 0.9), 1.5)
    say(N, 15, t0, t1)
    for k, tt in enumerate((t0 + 0.1, t0 + 0.45, t0 + 0.8, t0 + 1.1)):
        N.pose(tt, armR=(90, -35 if k % 2 == 0 else 35), head=(-25 if k % 2 == 0 else 25, 6, 0))
        sfx(tt, "click", 0.5)
    tp = t1 - 0.3
    N.pose(tp - 0.12, armR=(150, 35), torso=(0, -6, 0))
    N.pose(tp, armR=(70, 35), torso=(0, 18, 0), loc=(0.9, 4.4, 0))
    N.face(tp, "determined")
    press(bt["undo"], tp)
    cam = Cam()
    cam.push(t0, t1, (0, 5, 3.4), 6.0, 5.0, yaw=180, pitch=14, lens=24, fstop=8)
    cam.crash(tp, 24, 34, 0.08)
    cam.handheld(1.0)
    sfx(t0, "heartbeat")
    sfx(t0 + 0.7, "heartbeat")
    sfx(tp, "bonk")
    sfx(tp + 0.04, "vine_boom")


# ------------------------------------------------------------------ the conversion
@T(25, LINES[16]["start"], W_(16, 3), "SYSTEM: 'CONVERTING ALL DUCKS...' glitch wave across the duck sea")
def s25(t0, t1):
    duck_world(t0, t1, "gold")
    ds = sea(duck_src(True), 200, ((-18, 18), (-4, 26)), seed=25, face=(0, -20))
    banner("conv", "CONVERTING...", (0, 26, 15), "#2fd36b", t0 + 0.05, 2.4)
    for k in range(6):
        W2.poof(f"cv{k}", (random.uniform(-10, 10), random.uniform(2, 20), 1.5), t0 + 0.2 + k * 0.3, 2.5, seed=k)
    cam = Cam()
    cam.orbit(t0, t1, (0, 8, 2), 26, -16, 16, pitch=28, lens=18, fstop=16)
    cam.handheld(1.6)
    sfx(t0 + 0.05, "glitch")
    sfx(t0 + 0.3, "power_up")


@T(26, W_(16, 3), LINES[17]["start"], "'...INTO NOOBS.' every duck POOFS into a cheering noob")
def s26(t0, t1):
    duck_world(t0, t1, "blue")
    area = ((-16, 16), (-3, 24))
    ds = sea(duck_src(True), 160, area, seed=26, face=(0, -20), bob=False)
    ns = sea(noob_src(t0, t1 + 6), 160, area, seed=26, scale=(0.5, 0.7), face=(0, -20), bob=False, prefix="nb")
    tc = t0 + 0.15
    swap(ds, ns, tc, seed=26, spread=1.1)
    rnd = random.Random(3)
    for k in range(10):
        W2.poof(f"np{k}", (rnd.uniform(-12, 12), rnd.uniform(0, 20), 1.5), tc + k * 0.11, 2.2, seed=k)
    cam = Cam()
    cam.push(t0, t1, (0, 8, 1.5), 24.0, 30.0, yaw=0, pitch=24, lens=18, fstop=16)
    cam.handheld(1.4)
    for k in range(5):
        sfx(tc + k * 0.22, "poof", 0.7)
    sfx(tc + 0.9, "cheer")


@T(27, LINES[17]["start"], LINES[18]["start"], "Friend, deadpan: 'Oh no.' surrounded by bouncing noobs")
def s27(t0, t1):
    duck_world(t0, t1, "blue")
    Fr = friend(t0, t1, "bored")
    add_crown(Fr)
    say(Fr, 17, t0, t1)
    sea(noob_src(t0 - 2, t1 + 4), 40, ((FRIEND_P[0] - 7, FRIEND_P[0] + 7), (FRIEND_P[1] + 2, FRIEND_P[1] + 12)),
        seed=27, scale=(0.55, 0.7), face=(FRIEND_P[0], FRIEND_P[1] - 3))
    cam = Cam()
    cam.push(t0, t1, (FRIEND_P[0], FRIEND_P[1], 4.6), 3.8, 3.4, yaw=0, pitch=0, lens=30)
    sfx(t0 + 0.05, "crickets", 0.6)


@T(28, LINES[18]["start"], LINES[19]["start"], "Noob: 'OH YES. NOOB ARMY!' aerial: thousands of cheering noobs, confetti")
def s28(t0, t1):
    duck_world(t0, t1, "blue")
    N = noob(t0, t1, "joy", loc=(0, 0, 0))
    N.act(t0 + 0.05, "cheer")
    N.jump(t0 + 0.6, 1.4, 0.5)
    say(N, 18, t0, t1, "shout")
    sea(noob_src(t0 - 4, t1 + 4), 260, ((-26, 26), (-12, 34)), seed=28, scale=(0.5, 0.7), face=(0, 0))
    story.confetti("cf2", (0, 6, 10), (14, 12, 4), t0 + 0.6, 1.6, 160, seed=4)
    cam = Cam()
    cam.push(t0, t1, (0, 0, 4.6), 6.0, 30.0, yaw=0, pitch=36, lens=22, pitch1=52, fstop=16)
    cam.handheld(1.2)
    sfx(t0 + 0.05, "choir_sting")
    sfx(t0 + 0.6, "confetti")
    sfx(t0 + 0.7, "cheer")


@T(29, LINES[19]["start"], LINES[19]["end"] + 0.5, "Boss, alone, buried in noobs: '...I quit.' rimshot")
def s29(t0, t1):
    duck_world(t0, t1, "blue")
    B = boss(t0, t1, loc=(0, 8, 0))
    B.face(t0, "bored")
    B.act(t0 + 0.1, "slump")
    say(B, 19, t0, t1)
    sea(noob_src(t0 - 4, t1 + 4), 70, ((-8, 8), (4, 12)), seed=29, scale=(0.55, 0.7), face=(0, -4))
    cam = Cam()
    cam.push(t0, t1, (0, 8, 9), 18.0, 16.5, yaw=0, pitch=4, lens=22, fstop=11)
    sfx(LINES[19]["end"] + 0.05, "rimshot")


@T(30, LINES[19]["end"] + 0.5, V.end, "END CARD: PART 3???")
def s30(t0, t1):
    world((0.0, 0.0, 0.0), 0.0)
    banner("part3", "PART 3???", (0, 10, 7.8), "#2fd36b", t0 + 0.1, 1.5)
    nb = noob(t0, t1, "wink", loc=(0, 10, 0), rot=0, crown=True)
    light("endkey", "AREA", (0, 4, 7), 700, (1, 1, 1), 4.0, rot=(-40, 0, 0))
    light("endface", "POINT", (0, 7.2, 4.8), 1500, (1, 0.95, 0.85), 1.5)
    cam = Cam()
    cam.push(t0, t1, (0, 10, 5.4), 18.0, 16.0, yaw=0, pitch=2, lens=30, fstop=11)
    sfx(t0 + 0.1, "ding")
    sfx(t0 + 0.6, "duck_quack", 0.8)
