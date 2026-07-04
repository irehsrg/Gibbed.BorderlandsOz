"""Generate partinfo.json for the TPS save editor from bl2.parts YAML data.

Data source: https://github.com/apple1417/bl2.parts (_data/*.yml), which is
dumped from both BL2 and TPS game engines and merged. This script filters the
merged data down to what is correct for Borderlands: The Pre-Sequel:
  - drops Bandit-restricted prefixes (BL2-only; TPS equivalent is Scav)
  - drops BL2 "Hyperion" prefixes when a TPS "Old Hyperion" variant exists,
    then renames "Old Hyperion" to "Hyperion" (TPS's in-game brand name)
  - drops slag bonuses (slag does not exist in TPS) and renames Ice -> Cryo
  - adds hand-curated Luneshine (moonstone) attachment entries

Output: { "GD_...path": {"n": name, "b": bonuses, "p": prefixes, "u": 1} }
"""

import glob
import json
import os
import re

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data")
OUT_PATH = os.path.join(
    HERE, "..", "projects", "Gibbed.BorderlandsOz.SaveEdit",
    "Resources", "PartsData", "partinfo.json",
)

# Grade-slot display names. Positive grades are always in the player-favorable
# direction on the item card (e.g. +WeaponSpread grades mean tighter spread).
SLOT_NAMES = {
    "WeaponDamage": "Damage",
    "WeaponFireRate": "Fire Rate",
    "WeaponFireInterval": "Fire Rate",
    "WeaponReloadSpeed": "Reload Speed",
    "WeaponMagSize": "Mag Size",
    "WeaponSpread": "Accuracy",
    "AccuracyMin": "Accuracy (min)",
    "AccuracyMax": "Accuracy (max)",
    "AccuracyRegen": "Accuracy Regen",
    "WeaponAccuracyImpulse": "Recoil",
    "WeaponBurstImpulse": "Burst Recoil",
    "WeaponBurstInterval": "Burst Delay",
    "WeaponZoomFOV": "Zoom",
    "WeaponRocketSpeed": "Rocket Speed",
    "ProjectilesPerShot": "Projectiles",
    "Damage": "Damage",
    "DamageRadius": "Blast Radius",
    "FuseTime": "Fuse Time",
    "ChildCount": "Child Grenades",
    "Capacity": "Capacity",
    "RechargeRate": "Recharge Rate",
    "RechargeDelay": "Recharge Delay",
    "DeflectChance": "Deflect Chance",
}

ELEMENT_RENAME = {"Ice": "Cryo", "Incendiary": "Incendiary", "Shock": "Shock", "Corrosive": "Corrosive"}


def camel_split(s):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", s)


def slot_label(slot, overrides):
    if slot in overrides:
        return overrides[slot]
    if slot in SLOT_NAMES:
        return SLOT_NAMES[slot]
    m = re.match(r"StatusEffectChanceModifier_(\w+)", slot)
    if m:
        return f"{ELEMENT_RENAME.get(m.group(1), m.group(1))} Chance"
    m = re.match(r"StatusEffectDamage_(\w+)", slot)
    if m:
        return f"{ELEMENT_RENAME.get(m.group(1), m.group(1))} DoT Damage"
    m = re.match(r"(\w+?)(Damage)?Resist$", slot)
    if m:
        return f"{ELEMENT_RENAME.get(m.group(1), m.group(1))} Resist"
    return camel_split(slot)


def fmt_num(v):
    if isinstance(v, (int, float)):
        s = f"{v:+.4g}"
        return s
    return str(v)


def fmt_value(bonus, attr_info):
    v = bonus.get("value")
    t = bonus.get("type")
    percent = False
    if t == "scale":
        percent = True
    elif attr_info is not None and attr_info.get("percent"):
        percent = True
    if percent and isinstance(v, (int, float)):
        s = f"{v * 100:+.4g}%"
    else:
        s = fmt_num(v)
    formula = bonus.get("value_formula") or {}
    mult = formula.get("multiplier_str")
    if mult:
        mult = mult.replace("&beta;", "β").replace("[Shield Level]", "lvl")
        s += f"×{mult}"
    if formula.get("offset"):
        s += f"{formula['offset']:+g}"
    return s


def fmt_bonus(bonus, attrs, overrides):
    if "slot" in bonus:
        label = slot_label(bonus["slot"], overrides)
        if "Slag" in bonus["slot"]:
            return None
        value = fmt_value(bonus, None)
    else:
        attr = bonus.get("attribute", "")
        if "Slag" in attr:
            return None
        info = attrs.get(attr)
        if info is not None:
            if info.get("invalid"):
                return None
            label = info["name"]
        else:
            label = camel_split(attr.rsplit(".", 1)[-1])
        label = label.replace("Slag", "Slag").replace("Ice ", "Cryo ")
        value = fmt_value(bonus, info)
    restrict = bonus.get("restrict") or {}
    suffix = ""
    manu = restrict.get("manu")
    if manu:
        manu = "Hyperion" if manu == "Old Hyperion" else manu
        if manu == "Bandit":
            manu = "Scav"
        suffix += f" [{manu}]"
    if restrict.get("zoom"):
        suffix += " [zoomed]"
    if restrict.get("post_init"):
        suffix += " [hidden]"
    return f"{value} {label}{suffix}"


def fmt_prefixes(prefixes):
    if not prefixes:
        return None
    manus = {p.get("restrict") for p in prefixes}
    has_old_hyperion = "Old Hyperion" in manus
    out = []
    for p in prefixes:
        manu = p.get("restrict")
        if manu == "Bandit":
            continue
        if manu == "Hyperion" and has_old_hyperion:
            continue
        if manu == "Old Hyperion":
            manu = "Hyperion"
        out.append(f"{p['name']} ({manu})")
    return ", ".join(out) if out else None


# ---------------------------------------------------------------------------
# Friendly one-line summaries: merge related stats into player-facing groups
# and express net effect as arrows (▲ = better for you, ▼ = worse).
# Exact numbers stay in the detailed string shown in tooltips.

GROUP_ORDER = [
    ("dmg", "Damage"),
    ("acc", "Accuracy"),
    ("recoil", "Recoil"),
    ("rate", "Fire Rate"),
    ("reload", "Reload"),
    ("mag", "Mag"),
    ("crit", "Crit"),
    ("melee", "Melee"),
    ("elem", "Elemental"),
    ("projspeed", "Bullet Speed"),
    ("zoom", "Zoom"),
    ("cap", "Capacity"),
    ("rrate", "Recharge"),
    ("rdelay", "Recharge Delay"),
    ("radius", "Blast Radius"),
    ("fuse", "Fuse"),
    ("child", "Child Grenades"),
    ("resist", "Resistance"),
    ("special", "Special Effect"),
]

SLOT_GROUP = {
    "WeaponDamage": "dmg", "Damage": "dmg",
    "WeaponFireRate": "rate", "WeaponFireInterval": "rate", "WeaponBurstInterval": "rate",
    "WeaponReloadSpeed": "reload",
    "WeaponMagSize": "mag",
    "WeaponSpread": "acc", "AccuracyMin": "acc", "AccuracyMax": "acc", "AccuracyRegen": "acc",
    "WeaponAccuracyImpulse": "recoil", "WeaponBurstImpulse": "recoil",
    "WeaponZoomFOV": "zoom",
    "WeaponRocketSpeed": "projspeed",
    "WeaponCriticalHitDamage": "crit",
    "Capacity": "cap", "RechargeRate": "rrate", "RechargeDelay": "rdelay",
    "DamageRadius": "radius", "FuseTime": "fuse", "ChildCount": "child",
    "DeflectChance": "special",
}

ATTR_GROUP_KEYWORDS = [
    ("MeleeDamage", "melee"),
    ("CriticalHit", "crit"),
    ("StatusEffect", "elem"),
    ("ProjectileSpeed", "projspeed"),
    ("RocketSpeed", "projspeed"),
    ("FireInterval", "rate"),
    ("FireRate", "rate"),
    ("BurstInterval", "rate"),
    ("ClipSize", "mag"),
    ("MagSize", "mag"),
    ("ReloadSpeed", "reload"),
    ("Impulse", "recoil"),
    ("Spread", "acc"),
    ("AccuracyMax", "acc"),
    ("AccuracyMin", "acc"),
    ("ZoomFOV", "zoom"),
    ("Resist", "resist"),
    ("GrenadeDamage", "dmg"),
    ("Damage", "dmg"),
]


def slot_group(slot):
    if slot in SLOT_GROUP:
        return SLOT_GROUP[slot]
    if slot.startswith("StatusEffect"):
        return "elem"
    if slot.endswith("Resist"):
        return "resist"
    if slot.startswith("Special"):
        return "special"
    return None


def attr_group(short_name):
    for keyword, group in ATTR_GROUP_KEYWORDS:
        if keyword in short_name:
            return group
    return None


def arrows(score):
    n = 3 if abs(score) >= 6 else (2 if abs(score) >= 3 else 1)
    return ("▲" if score > 0 else "▼") * n


def friendly_bonuses(part, attrs, prefer_detail_on_empty=True):
    """One glanceable line: 'Damage ▲▲ · Recoil ▼ · +1 pellet'."""
    scores = {}
    extras = []
    has_match_bonus = False
    for bonus in part.get("bonuses") or []:
        v = bonus.get("value")
        if not isinstance(v, (int, float)):
            continue
        restrict = bonus.get("restrict") or {}
        if restrict.get("zoom") or restrict.get("post_init"):
            continue
        if restrict.get("manu"):
            has_match_bonus = True
            continue

        slot = bonus.get("slot")
        if slot is not None:
            if "Slag" in slot:
                continue
            group = slot_group(slot)
            if group is None:
                continue
            # positive grade points are always in the player-favorable direction
            scores[group] = scores.get(group, 0.0) + v
            continue

        attr = bonus.get("attribute", "")
        if "Slag" in attr:
            continue
        short = attr.rsplit(".", 1)[-1]
        info = attrs.get(attr) or {}
        if info.get("invalid"):
            continue

        if "ProjectilesPerShot" in short:
            if bonus.get("type") in ("pre-add", "post-add") and v > 0:
                extras.append(f"+{v:g} pellet" + ("s" if v > 1 else ""))
            else:
                scores["dmg"] = scores.get("dmg", 0.0) + (v * 100 / 20.0)
            continue
        if "ShotCost" in short:
            if v > 0:
                extras.append(f"+{v:g} ammo/shot")
            continue

        group = attr_group(short)
        if group is None:
            continue
        good = info.get("add_good", True)
        percent = bonus.get("type") == "scale" or info.get("percent")
        points = (v * 100 / 5.0) if percent else v
        if not good:
            points = -points
        scores[group] = scores.get(group, 0.0) + points

    parts_out = []
    for key, label in GROUP_ORDER:
        score = scores.get(key, 0.0)
        if abs(score) < 0.25:
            continue
        parts_out.append(f"{label} {arrows(score)}")
    parts_out.extend(extras)
    if has_match_bonus:
        parts_out.append("brand-match bonus")
    return " · ".join(parts_out) if parts_out else None


LUNESHINE = {
    "GD_Weap_Accessories.Moonstone.Moonstone_Attachment_None": ("No Luneshine", None),
    "GD_Weap_Accessories.Moonstone.Moonstone_Attachment_Boominator": (
        "Luneshine: Boominator", "+5% grenade damage"),
    "GD_Weap_Accessories.Moonstone.Moonstone_Attachment_FastLearner": (
        "Luneshine: Fast Learner", "Bonus XP from kills with this weapon"),
    "GD_Weap_Accessories.Moonstone.Moonstone_Attachment_HardenUp": (
        "Luneshine: Harden Up", "+3% maximum shield capacity"),
    "GD_Weap_Accessories.Moonstone.Moonstone_Attachment_Oxygenator": (
        "Luneshine: Oxygenator", "Restores O2 for damage dealt"),
    "GD_Weap_Accessories.Moonstone.Moonstone_Attachment_PiercingRounds": (
        "Luneshine: Piercing Rounds", "Shots can pierce enemy shields"),
    "GD_Weap_Accessories.Moonstone.Moonstone_Attachment_Punisher": (
        "Luneshine: Punisher", "+10% critical hit damage"),
    "GD_Weap_Accessories.Moonstone.Moonstone_Attachment_Safeguard": (
        "Luneshine: Safeguard", "Restores 3% shield on kill"),
    "GD_Weap_Accessories.Moonstone.Moonstone_Attachment_Serenity": (
        "Luneshine: Serenity", "-20% O2 consumption"),
    "GD_Weap_Accessories.Moonstone.Moonstone_Attachment_MoonHunter": (
        "Luneshine: Moon Hunter", None),
    "GD_Weap_Accessories.Moonstone.Moonstone_Attachment_MoonstoneMiner": (
        "Luneshine: Moonstone Miner", None),
    "GD_Weap_Accessories.Moonstone.Moonstone_Attachment_Slaminator": (
        "Luneshine: Slaminator", None),
}


def main():
    with open(os.path.join(DATA_DIR, "attributes.yml"), encoding="utf-8") as f:
        attrs = {a["obj"]: a for a in yaml.safe_load(f)}

    db = {}
    for path in sorted(glob.glob(os.path.join(DATA_DIR, "*.yml"))):
        if os.path.basename(path) == "attributes.yml":
            continue
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)

        overrides = {}
        meta = data.get("meta") or {}
        for slot, info in (meta.get("grade_overrides") or {}).items():
            if isinstance(info, dict) and info.get("name"):
                overrides[slot] = info["name"]

        for key, parts in data.items():
            if key == "meta" or not isinstance(parts, list):
                continue
            for part in parts:
                obj = part.get("_obj_name")
                name = part.get("name")
                if not obj or not name:
                    continue
                name = name.strip('"')
                # TPS's Scav brand reuses the BL2 "Bandit" internal names
                if name == "Bandit":
                    name = "Scav (Bandit)"
                elif name.startswith("Bandit "):
                    name = "Scav " + name[len("Bandit "):]
                bonuses = [
                    b for b in (
                        fmt_bonus(bonus, attrs, overrides)
                        for bonus in part.get("bonuses") or []
                    ) if b
                ]
                entry = {"n": name}
                friendly = friendly_bonuses(part, attrs)
                if friendly:
                    entry["b"] = friendly
                if bonuses:
                    entry["d"] = ", ".join(bonuses)
                prefixes = fmt_prefixes(part.get("prefixes"))
                if prefixes:
                    entry["p"] = prefixes
                if part.get("unique"):
                    entry["u"] = 1
                existing = db.get(obj)
                if existing is not None and existing != entry:
                    # same part reused by several item types; merge, keep first
                    for k, v in entry.items():
                        existing.setdefault(k, v)
                    continue
                db[obj] = entry

    for obj, (name, effect) in LUNESHINE.items():
        entry = {"n": name}
        if effect:
            entry["b"] = effect
        db.setdefault(obj, entry)

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    size = os.path.getsize(OUT_PATH)
    print(f"wrote {len(db)} entries to {OUT_PATH} ({size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
