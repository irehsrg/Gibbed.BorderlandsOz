"""Calibration harness: recompute card stats in Python (mirroring
WeaponStatsCalculator.cs) against ground-truth in-game cards, to debug the
damage gap and derive the status-chance model. Ground truth: user's in-game
screenshots of three level-11 Maliwan SMG variants (2026-07-04)."""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = json.load(open(os.path.join(
    HERE, "..", "projects", "Gibbed.BorderlandsOz.SaveEdit",
    "Resources", "PartsData", "weaponstats.json"), encoding="utf-8"))

WT = "GD_Weap_SMG.A_Weapons.WT_SMG_Maliwan"
LEVEL = 11
BETA = 1.10 ** LEVEL
MANU = "Maliwan"

DONOR = [
    "GD_Weap_SMG.Body.SMG_Body_Maliwan_VarC",
    "GD_Weap_SMG.Grip.SMG_Grip_Maliwan",
    "GD_Weap_SMG.Barrel.SMG_Barrel_Maliwan",
    "GD_Weap_SMG.Sight.SMG_Sight_Maliwan",
    "GD_Weap_SMG.Stock.SMG_Stock_Hyperion",
    "GD_Weap_SMG.elemental.SMG_Elemental_Fire",
    "GD_Weap_SMG.Accessory.SMG_Accessory_Body3_Accelerated",
    "GD_Weap_Accessories.Moonstone.Moonstone_Attachment_Punisher",
    "GD_Weap_SMG.ManufacturerMaterials.Mat_Maliwan_4",
]

def variant(**swaps):
    parts = list(DONOR)
    for i, p in swaps.items():
        parts[int(i)] = p
    return parts

GUNS = {
    # card ground truth: (damage, accuracy, firerate, reload, mag, chance%)
    "Guileless": (variant(**{"6": "GD_Weap_SMG.Accessory.SMG_Accessory_Body1_Accurate"}),
                  (30, 94.6, 8.0, 2.5, 32, 18.7)),
    "Arctic":    (variant(**{"5": "GD_Weap_SMG.elemental.SMG_Elemental_Ice"}),
                  (30, 93.8, 9.0, 2.5, 32, 18.7)),
    "Lucid":     (variant(**{"1": "GD_Weap_SMG.Grip.SMG_Grip_Bandit",
                             "4": "GD_Weap_SMG.Stock.SMG_Stock_Dahl",
                             "6": "GD_Weap_SMG.Accessory.SMG_Accessory_Stock1_Stabilized"}),
                  (30, 93.1, 8.0, 3.5, 32, 16.5)),
}


def manu_matches(restrict):
    return restrict == MANU


def compute(parts, verbose=False):
    definition = DATA["definitions"][WT]
    acc = {}

    def get(a):
        return acc.setdefault(a, {"base": 0.0, "pre": 0.0, "sp": 0.0, "sn": 0.0, "post": 0.0})

    for e in definition["base"]:
        get(e["a"])["base"] = e["v"] * (BETA if e.get("beta") else 1.0)

    # multiplicative attribute with implicit base 1.0
    get("WeaponStatusEffectChanceModifier")["base"] = 1.0

    grades = {}
    for path in [WT] + parts:
        for b in DATA["parts"].get(path, []):
            if "s" in b:
                grades[b["s"]] = grades.get(b["s"], 0.0) + b["v"]
                continue
            if b.get("z") or b.get("pi"):
                continue
            if b.get("m") and not manu_matches(b["m"]):
                continue
            v = b["v"] * (BETA if b.get("beta") else 1.0)
            a = get(b["a"])
            if b["t"] == "pre-add":
                a["pre"] += v
            elif b["t"] == "post-add":
                a["post"] += v
            elif b["t"] == "scale":
                if v >= 0:
                    a["sp"] += v
                else:
                    a["sn"] += v
            if verbose:
                print(f"    {path.split('.')[-1]}: {b['t']} {v:+.4g} -> {b['a']}")

    for g in definition["grades"]:
        pts = grades.get(g["s"], 0.0)
        v = g["b"] + g["p"] * pts
        if abs(v) < 1e-9:
            continue
        a = get(g["a"])
        if g["t"] == "pre-add":
            a["pre"] += v
        elif g["t"] == "post-add":
            a["post"] += v
        elif g["t"] == "scale":
            if v >= 0:
                a["sp"] += v
            else:
                a["sn"] += v
        if verbose:
            print(f"    grades[{g['s']}]={pts:g}: {g['t']} {v:+.4g} -> {g['a']}")

    def final(name, fallback=0.0):
        if name not in acc:
            return fallback
        a = acc[name]
        return (a["base"] + a["pre"]) * (1 + a["sp"]) / (1 - a["sn"]) + a["post"]

    return acc, final, grades


SURFACE = {"Fire": 0.20, "Ice": 0.15, "Shock": 0.20, "Corrosive": 0.20}

for name, (parts, truth) in GUNS.items():
    print(f"== {name} (card: dmg={truth[0]} acc={truth[1]} fr={truth[2]} rld={truth[3]} mag={truth[4]} chance={truth[5]}%)")
    acc, final, grades = compute(parts)
    elem = "Ice" if any("Ice" in p for p in parts) else "Fire"
    dmg = final("WeaponDamage")
    spread = final("WeaponSpread")
    print(f"   damage={dmg:.2f}  acc={100 - spread * 100 / 15:.1f}  "
          f"fr={1 / final('WeaponFireInterval'):.1f}  rld={final('WeaponReloadSpeed'):.1f}  "
          f"mag={int(final('WeaponClipSize'))}")
    a = acc["WeaponDamage"]
    print(f"   dmg detail: base={a['base']:.3f} pre={a['pre']:.3f} sp={a['sp']:.4f} sn={a['sn']:.4f} post={a['post']:.3f}")
    base_mod = final("WeaponBaseStatusEffectChanceModifier")
    chance_mod = final("WeaponStatusEffectChanceModifier")
    for surf_name, surf in (("std", SURFACE[elem]), ("0.2", 0.20)):
        print(f"   chance[{surf_name}]: {surf} * {base_mod:.4f} * {chance_mod:.4f} = {surf * base_mod * chance_mod * 100:.2f}%")
