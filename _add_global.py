import json

PATH = "items.json"

with open(PATH, encoding="utf-8") as f:
    data = json.load(f)

new_items = [
    {
        "分类": "全局功能",
        "中文名称": "技能点 +10 （升级用）",
        "物品代码": 'CallGlobalFunction "Game.AddPerkPoints" 10',
        "是否直接入背包": "否",
    },
    {
        "分类": "全局功能",
        "中文名称": "人物直接升到 50 级",
        "物品代码": "player.setlevel 50",
        "是否直接入背包": "否",
    },
    {
        "分类": "全局功能",
        "中文名称": "增加 1000 经验值",
        "物品代码": "player.addxp 1000",
        "是否直接入背包": "否",
    },
    {
        "分类": "全局功能",
        "中文名称": "所有 SPECIAL 属性全满 (10点)",
        "物品代码": [
            "player.setav strength 10",
            "player.setav perception 10",
            "player.setav endurance 10",
            "player.setav charisma 10",
            "player.setav intelligence 10",
            "player.setav agility 10",
            "player.setav luck 10",
        ],
        "是否直接入背包": "否",
    },
    {
        "分类": "全局功能",
        "中文名称": "负重上限增加至 10000",
        "物品代码": "player.setav carryweight 10000",
        "是否直接入背包": "否",
    },
    {
        "分类": "全局功能",
        "中文名称": "开启/关闭 上帝模式",
        "物品代码": "tgm",
        "是否直接入背包": "否",
    },
    {
        "分类": "全局功能",
        "中文名称": "开启/关闭 穿墙模式",
        "物品代码": "tcl",
        "是否直接入背包": "否",
    },
    {
        "分类": "全局功能",
        "中文名称": "解锁地图所有地点",
        "物品代码": "tmm 1",
        "是否直接入背包": "否",
    },
]

existing = {item["中文名称"] for item in data["物品列表"]}
for item in new_items:
    assert item["中文名称"] not in existing, "duplicate name: " + item["中文名称"]
    existing.add(item["中文名称"])

data["物品列表"].extend(new_items)

with open(PATH, "w", encoding="utf-8", newline="\n") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
    f.write("\n")

print("added", len(new_items), "total", len(data["物品列表"]))
