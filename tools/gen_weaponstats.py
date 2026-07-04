"""Generate weaponstats.json — structured stat data for the live gun preview.

Exports, from the bl2.parts YAML dumps (see gen_partinfo.py for source/filtering
notes), the numbers needed to recompute item-card stats:
  - definitions: per weapon-type object, base attribute values (with beta level
    scaling flags) and the grade->bonus conversion table
  - parts: per part object, its raw bonuses (grade points or attribute
    modifiers, with manufacturer/zoom/post-init restrictions preserved)

The save editor's WeaponStatsCalculator.cs consumes this at runtime.
"""

import glob
import json
import os

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data")
OUT_PATH = os.path.join(
    HERE, "..", "projects", "Gibbed.BorderlandsOz.SaveEdit",
    "Resources", "PartsData", "weaponstats.json",
)

WEAPON_FILES = ["lasers", "launchers", "pistols", "rifles", "shotguns", "smgs", "snipers"]

WEAPON_ATTR_PREFIX = "D_Attributes.Weapon."


def short_attr(attr):
    if attr.startswith(WEAPON_ATTR_PREFIX):
        return attr[len(WEAPON_ATTR_PREFIX):]
    return attr


def is_beta(entry):
    formula = entry.get("value_formula") or {}
    return formula.get("multiplier_str") == "&beta;"


def conv_base(entries):
    out = []
    for e in entries or []:
        if not isinstance(e.get("value"), (int, float)):
            continue
        item = {"a": short_attr(e["attribute"]), "v": e["value"]}
        if is_beta(e):
            item["beta"] = 1
        out.append(item)
    return out


def conv_grades(entries):
    out = []
    for e in entries or []:
        if not isinstance(e.get("per_grade"), (int, float)):
            continue
        out.append({
            "s": e["slot"],
            "a": short_attr(e["attribute"]),
            "t": e["type"],
            "b": e.get("base", 0) or 0,
            "p": e["per_grade"],
        })
    return out


def conv_bonuses(bonuses):
    out = []
    for b in bonuses or []:
        v = b.get("value")
        if not isinstance(v, (int, float)):
            continue
        if "Slag" in (b.get("slot") or "") or "Slag" in (b.get("attribute") or ""):
            continue
        restrict = b.get("restrict") or {}
        if b.get("type") == "grade":
            item = {"s": b["slot"], "v": v}
        else:
            item = {"a": short_attr(b["attribute"]), "t": b["type"], "v": v}
            if is_beta(b):
                item["beta"] = 1
        manu = restrict.get("manu")
        if manu:
            item["m"] = manu
        if restrict.get("zoom"):
            item["z"] = 1
        if restrict.get("post_init"):
            item["pi"] = 1
        out.append(item)
    return out


def main():
    out = {"definitions": {}, "parts": {}}
    for name in WEAPON_FILES:
        with open(os.path.join(DATA_DIR, f"{name}.yml"), encoding="utf-8") as f:
            data = yaml.safe_load(f)

        for defn in (data.get("meta") or {}).get("definitions") or []:
            obj = defn.get("_obj_name")
            if not obj:
                continue
            out["definitions"][obj] = {
                "base": conv_base(defn.get("base")),
                "grades": conv_grades(defn.get("grades")),
            }

        # every part slot, including the top-level "definitions" slot, which
        # holds the bonuses the weapon-type objects themselves grant
        for key, parts in data.items():
            if key == "meta" or not isinstance(parts, list):
                continue
            for part in parts:
                obj = part.get("_obj_name")
                if not obj:
                    continue
                bonuses = conv_bonuses(part.get("bonuses"))
                if bonuses:
                    existing = out["parts"].get(obj)
                    if existing is None or len(bonuses) > len(existing):
                        out["parts"][obj] = bonuses

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    print(f"wrote {len(out['definitions'])} definitions, {len(out['parts'])} parts "
          f"({os.path.getsize(OUT_PATH) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
