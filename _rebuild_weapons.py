import json
import re
from collections import Counter
from pathlib import Path

SRC = Path(r"c:\Users\三音大人\.trae-cn\work\.trae\toolcall-output\call_p1e2tHnxXwEU449TLRpTD6L3.txt")
OUT = Path("items.json")

WEAPON_ORDER = ["弹道武器", "能量武器", "放射性武器", "有毒武器", "爆炸物", "陷阱", "近战武器", "徒手武器"]

PREFIX = {
    "FO4AUT": "01",
    "FO4WW": "02",
    "FO4FH": "03",
    "FO4CW": "04",
    "FO4VT": "05",
    "FO4NW": "06",
}

TRANSLATIONS = {
    # 弹道
    "Handmade rifle": "手工步枪（核子世界）",
    "The Problem Solver": "问题解决者",
    "Splattercannon": "飞溅加农炮",
    "Lever-action rifle": "杠杆式步枪",
    "Lucky Eddy": "幸运埃迪",
    "Old Reliable": "老可靠",
    "Radium rifle": "镭步枪",
    "Kiloton radium rifle": "千吨镭步枪",
    "Radical Conversion": "激进转换",
    "Railway rifle": "铁路步枪",
    "Prototype railway rifle": "原型铁路步枪",
    "Syringer": "注射器步枪",
    "Justice": "正义",
    "Le Fusil Terribles": "恐怖的步枪",
    "Fat Man": "胖子核弹发射器",
    "Big Boy": "大男孩",
    "The Striker": "打击者",
    "Nuka-nuke launcher": "核子核弹发射器",
    "Flamer": "火焰喷射器",
    "Sergeant Ash": "灰烬中士",
    "Harpoon gun": "鱼叉枪",
    "Admiral's Friend": "海军上将之友",
    "Skipper's Last Stand": "船长的最后防线",
    "Defender's Harpoon Gun": "守卫者鱼叉枪",
    "Junk Jet": "垃圾喷射器",
    "Ashmaker": "灰烬制造者",
    "Missile launcher": "导弹发射器",
    "Partystarter": "派对启动器",
    "Broadsider": "舰炮",
    "Cryolator": "冷冻枪",
    # 能量
    "Virgil's rifle": "维吉尔之枪",
    "Protectron's Gaze": "保护者凝视",
    "Good Intentions": "善意",
    'Prototype UP77 "Limitless Potential"': "原型UP77“无限潜能”",
    "Righteous Authority": "正义权威",
    "Salvaged Assaultron head": "回收的突击者头部",
    "Final Judgment": "最终审判",
    "Aeternus": "永恒",
    "Plasma gun": "等离子枪",
    "Experiment 18-A": "实验18-A",
    "Sentinel's Plasmacaster": "哨兵的等离子投射器",
    "Alien blaster pistol": "外星手枪",
    "Hub's Alien Blaster": "哈勃的外星手枪",
    "Tesla rifle": "特斯拉步枪",
    "Thirst Zapper": "解渴枪",
    # 放射性 / 有毒
    "Gamma gun": "伽马枪",
    "Lorenzo's Artifact gun": "洛伦佐神器枪",
    "Zeta gun": "泽塔枪",
    "Acid Soaker": "酸液浸透枪",
    # 爆炸物
    "Baseball grenade": "棒球手榴弹",
    "Cryogenic grenade": "低温手榴弹",
    "Fragmentation grenade": "破片手榴弹",
    "Fragmentation grenade MIRV": "破片手榴弹 MIRV",
    "Smart fragmentation grenade": "智能破片手榴弹",
    "HalluciGen gas grenade": "哈卢西根毒气手榴弹",
    "Fury grenade": "狂怒手榴弹",
    "Persuasion grenade": "说服手榴弹",
    "Predator grenade": "掠食者手榴弹",
    "Homing beacon": "归航信标",
    "Institute EM pulse grenade": "学院电磁脉冲手榴弹",
    "Molotov cocktail": "燃烧瓶",
    "Nuka grenade": "核子手榴弹",
    "Nuka Cherry grenade": "核子樱桃手榴弹",
    "Nuka Quantum grenade": "核子量子手榴弹",
    "Plasma grenade": "等离子手榴弹",
    "Pulse grenade": "脉冲手榴弹",
    "Bottlecap mine": "瓶盖地雷",
    "Cryo mine": "冷冻地雷",
    "Fragmentation mine": "破片地雷",
    "Nuke mine": "核弹地雷",
    "Plasma mine": "等离子地雷",
    "Pulse mine": "脉冲地雷",
    "Artillery smoke grenade": "炮兵烟雾手榴弹",
    "Institute beacon": "学院信标",
    "Synth relay grenade": "合成人传送手榴弹",
    "Vertibird signal grenade": "飞鸟信号手榴弹",
    # 陷阱
    "Bear trap": "捕熊夹",
    "Bleeding bear trap": "流血捕熊夹",
    "Caltrops": "铁蒺藜",
    "Poisoned caltrops": "毒铁蒺藜",
    # 近战
    "Assaultron blade": "突击者刀刃",
    "Chinese officer sword": "中国军官剑",
    "General Chao's Revenge": "赵将军的复仇",
    "Sword of Wonders": "奇迹之剑",
    "Zao's sword": "赵的剑",
    "Combat knife": "战斗刀",
    "Pickman's Blade": "皮克曼的刀刃",
    "Disciples blade": "弟子帮刀刃",
    "Throatslicer": "割喉者",
    "Grognak's axe": "格罗格纳克之斧",
    "Machete": "砍刀",
    "Kremvh's Tooth": "克雷姆夫的牙齿",
    "Mr. Handy buzz blade": "巧手先生锯刃",
    "Revolutionary sword": "革命剑",
    "Shem Drowne sword": "谢姆·德龙之剑",
    "Ripper": "撕裂者",
    "Reckoning": "清算",
    "The Harvester": "收割者",
    "Shishkebab": "烤肉串",
    "Switchblade": "弹簧刀",
    "Baseball bat": "棒球棍",
    "2076 World Series baseball bat": "2076世界大赛棒球棍",
    "Cito's Shiny Slugger": "西托的闪亮重击棒",
    "Fencebuster": "破栏者",
    "Baton": "警棍",
    "Board": "木板",
    "Commie Whacker": "共产主义打击者",
    "Lead pipe": "铅管",
    "Pipe wrench": "管钳",
    "Big Jim": "大吉姆",
    "Pole hook": "长杆钩",
    "Bloodletter": "放血者",
    "The Fish Catcher": "捕鱼者",
    "Pool cue": "台球杆",
    "Rolling pin": "擀面杖",
    "Sledgehammer": "大锤",
    "Super sledge": "超级大锤",
    "Atom's Judgement": "原子审判",
    "Swatter": "苍蝇拍",
    "Rockville Slugger": "罗克维尔重击棒",
    "Tire iron": "轮胎撬棍",
    "Walking cane": "手杖",
    # 徒手
    "Boxing glove": "拳击手套",
    "Deathclaw gauntlet": "死爪护手",
    "Large deathclaw gauntlet": "大型死爪护手",
    "Knuckles": "指虎",
    "Meat hook": "肉钩",
    "Butcher's Hook": "屠夫钩",
    "Power fist": "动力拳套",
}

ARMOR = [
    ("战斗护甲胸甲", "0011D3C3"),
    ("战斗护甲头盔", "0011E2C8"),
    ("战斗护甲左臂", "0011D3C7"),
    ("战斗护甲右臂", "0011D3C6"),
    ("战斗护甲左腿", "0011D3C5"),
    ("战斗护甲右腿", "0011D3C4"),
    ("皮革护甲胸甲", "0007B9C6"),
    ("皮革护甲左臂", "0007B9C7"),
    ("皮革护甲右臂", "0007B9C3"),
    ("皮革护甲左腿", "0007B9C4"),
    ("皮革护甲右腿", "0007B9C5"),
    ("金属护甲胸甲", "000536C4"),
    ("金属护甲头盔", "000787D3"),
    ("金属护甲左臂", "0004B933"),
    ("金属护甲右臂", "000536C1"),
    ("金属护甲左腿", "000536C2"),
    ("金属护甲右腿", "000536C3"),
    ("掠夺者护甲胸甲", "0018E415"),
    ("掠夺者护甲左臂", "0018E411"),
    ("掠夺者护甲右臂", "0018E413"),
    ("掠夺者护甲左腿", "0018E40F"),
    ("掠夺者护甲右腿", "0018E40D"),
    ("合成人护甲胸甲", "00187974"),
    ("合成人护甲头盔", "00187976"),
    ("合成人战地头盔", "0018796A"),
    ("合成人护甲左臂", "0018796C"),
    ("合成人护甲右臂", "0018796E"),
    ("合成人护甲左腿", "00187972"),
    ("合成人护甲右腿", "00187970"),
    ("海军陆战队护甲胸甲（远港）", "03009E5B"),
    ("海军陆战队护甲头盔（远港）", "03009E58"),
    ("海军陆战队护甲左臂（远港）", "03009E56"),
    ("海军陆战队护甲右臂（远港）", "03009E57"),
    ("海军陆战队护甲左腿（远港）", "03009E59"),
    ("海军陆战队护甲右腿（远港）", "03009E5A"),
    ("陷捕者护甲胸甲（远港）", "0300EE79"),
    ("陷捕者护甲左臂（远港）", "0300EE75"),
    ("陷捕者护甲右臂（远港）", "0300EE76"),
    ("陷捕者护甲左腿（远港）", "0300EE77"),
    ("陷捕者护甲右腿（远港）", "0300EE78"),
    ("重型陷捕者护甲胸甲（远港）", "0300F04E"),
    ("重型陷捕者护甲左臂（远港）", "0300F04A"),
    ("重型陷捕者护甲右臂（远港）", "0300F04B"),
    ("重型陷捕者护甲左腿（远港）", "0300F04C"),
    ("重型陷捕者护甲右腿（远港）", "0300F04D"),
    ("特工帮护甲左臂（核子世界）", "06028739"),
    ("特工帮护甲右臂（核子世界）", "0602873B"),
    ("特工帮护甲左腿（核子世界）", "0602873F"),
    ("特工帮护甲右腿（核子世界）", "06028741"),
    ("特工帮护甲胸甲（核子世界）", "06036673"),
    ("特工帮重装护甲左臂（核子世界）", "06028731"),
    ("特工帮重装护甲右臂（核子世界）", "06028733"),
    ("特工帮重装护甲左腿（核子世界）", "06028735"),
    ("特工帮重装护甲右腿（核子世界）", "06028737"),
    ("特工帮重装护甲胸甲（核子世界）", "06028738"),
    ("特工帮轻装护甲左臂（核子世界）", "06028730"),
    ("特工帮轻装护甲右臂（核子世界）", "06028732"),
    ("特工帮轻装护甲左腿（核子世界）", "06028734"),
    ("特工帮轻装护甲右腿（核子世界）", "06028736"),
    ("特工帮轻装护甲胸甲（核子世界）", "06028743"),
    ("弟子帮尖刺护甲左臂（核子世界）", "06026BC0"),
    ("弟子帮尖刺护甲右臂（核子世界）", "06026BBE"),
    ("弟子帮尖刺护甲左腿（核子世界）", "06026BBB"),
    ("弟子帮尖刺护甲右腿（核子世界）", "06026BB9"),
    ("弟子帮尖刺护甲头盔（核子世界）", "06026BB6"),
    ("弟子帮捆绑护甲右臂（核子世界）", "0603B558"),
    ("弟子帮捆绑护甲右腿（核子世界）", "0603B555"),
    ("弟子帮襄布护甲左臂（核子世界）", "06026BB4"),
    ("弟子帮襄布护甲右臂（核子世界）", "06026BB2"),
    ("弟子帮襄布护甲左腿（核子世界）", "06026BAF"),
    ("弟子帮襄布护甲右腿（核子世界）", "06026BAD"),
    ("弟子帮金属护甲左臂（核子世界）", "06026BC1"),
    ("弟子帮金属护甲右臂（核子世界）", "06026BBF"),
    ("弟子帮金属护甲左腿（核子世界）", "06026BBC"),
    ("弟子帮金属护甲右腿（核子世界）", "06026BBA"),
    ("DC守卫头盔", "000AF0F6"),
    ("DC守卫重型头盔", "000AF0F7"),
    ("DC守卫左臂护甲", "000AF0F1"),
    ("DC守卫左前臂", "000AF0EB"),
    ("DC守卫左肩甲", "000AF0EA"),
    ("DC守卫右臂护甲", "000AF0F2"),
    ("DC守卫右前臂", "000AF0EC"),
    ("DC守卫右肩甲", "000AF0ED"),
    ("DC守卫裁判护垫", "000AF0EE"),
]


def parse_weapons():
    lines = SRC.read_text(encoding="utf-8").splitlines()
    section = None
    rows = []
    row = None
    for line in lines:
        if line.startswith("== ") and not line.startswith("=== "):
            section = line[3:].strip("= ").strip()
        if line.startswith("|-"):
            if row:
                rows.append(row)
            row = [section]
            continue
        if row is not None:
            if line.startswith("|}"):
                rows.append(row)
                row = None
                continue
            if line.startswith("|"):
                row.append(line[1:].strip())
    if row:
        rows.append(row)

    parsed = []
    for cells in rows:
        section_name = cells[0]
        if section_name not in WEAPON_ORDER:
            continue
        cells = cells[1:]
        joined = "\n".join(cells)
        ids = re.findall(r"\{\{(DLC )?ID\|([^}]+)\}\}", joined, flags=re.I)
        if not ids:
            continue
        is_dlc, raw = ids[-1]
        raw = raw.strip()
        code = None
        if re.fullmatch(r"xx[0-9A-Fa-f]{6}", raw, flags=re.I):
            code = "XX" + raw[2:].upper()
        elif is_dlc:
            if re.fullmatch(r"[0-9A-Fa-f]{5,6}", raw):
                code = "XX" + raw.zfill(6).upper()
            elif re.fullmatch(r"[0-9A-Fa-f]{8}", raw):
                code = raw.upper()
        elif re.fullmatch(r"[0-9A-Fa-f]{3,8}", raw):
            code = raw.zfill(8).upper()
        if not code:
            continue
        if code.startswith("XX"):
            m = re.search(r"\{\{Icon\|(FO4[A-Z]+)", joined)
            if not m or m.group(1) not in PREFIX:
                continue
            code = PREFIX[m.group(1)] + code[2:]

        name = None
        for cell in cells:
            for text, url in re.findall(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", cell):
                if "File:" in text or "文件:" in text or "Form ID" in text:
                    continue
                name = (url or text).strip()
                break
            if name:
                break
        if not name:
            name = cells[1] if len(cells) > 1 else "?"
        name = re.sub(r"<[^>]+>", "", name)
        name = name.replace("“", "").replace("”", "").strip()
        name = TRANSLATIONS.get(name, name)
        if section_name == "弹道武器" and name == "冷冻枪":
            name = "冷冻枪（重武器）"
        elif section_name == "能量武器" and name == "冷冻枪":
            name = "冷冻枪（能量）"
        parsed.append((section_name, name, code))
    return parsed


weapons = parse_weapons()

data = json.loads(OUT.read_text(encoding="utf-8"))
old_items = data["物品列表"]
kept = [item for item in old_items if item["分类"] != "武器与装备"]

new_items = []
for category in ["基础材料"]:
    new_items.extend(item for item in kept if item["分类"] == category)

for section in WEAPON_ORDER:
    for category, name, item_id in weapons:
        if category != section:
            continue
        new_items.append({
            "分类": section,
            "中文名称": name,
            "物品代码": f"player.additem {item_id} 1",
            "是否直接入背包": "是",
        })

for name, item_id in ARMOR:
    new_items.append({
        "分类": "装备",
        "中文名称": name,
        "物品代码": f"player.additem {item_id} 1",
        "是否直接入背包": "是",
    })

for category in ["服装", "动力装甲", "收集品", "消耗品", "杂项"]:
    new_items.extend(item for item in kept if item["分类"] == category)

data["说明"] = (
    "本文件按《辐射4》控制台代码整理。物品代码为字符串时发送单条命令；为数组时按顺序发送多条命令。"
    "武器分类按 Fallout 中文维基《武器（辐射4）》划分为：弹道武器、能量武器、放射性武器、有毒武器、爆炸物、陷阱、近战武器、徒手武器。"
    "普通武器和独特武器均有固定 FormID；传奇武器为随机附魔，没有固定 FormID，需用普通武器配合传奇附魔获得。"
    "“装备”收录战斗、皮革、金属、掠夺者、合成人、远港海军陆战队/陷捕者、核子世界各帮派护甲散件；“服装”收录服装、头饰与饰品；“动力装甲”单独收录。"
    "DLC 代码默认前缀：远港 03、核子世界 06、机械守卫 01；若加载顺序不同，请替换前两位。"
    "本表不含 Creation Club 中无可靠 FormID 的物品。使用前请备份存档。"
)
data["物品列表"] = new_items

# 校验
keys = {"分类", "中文名称", "物品代码", "是否直接入背包"}
names = set()
for index, item in enumerate(new_items, start=1):
    assert set(item) == keys, f"第 {index} 项字段不正确: {item.keys()}"
    assert item["是否直接入背包"] in ("是", "否")
    assert item["中文名称"] not in names, f"中文名称重复: {item['中文名称']}"
    names.add(item["中文名称"])
    commands = item["物品代码"] if isinstance(item["物品代码"], list) else [item["物品代码"]]
    for command in commands:
        assert isinstance(command, str) and command.isascii()
        assert re.search(r"player\.(?:additem|placeatme)\s+[0-9A-Fa-f]{8}\s+\d+", command), f"命令格式不正确: {command}"

OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

print("weapons:", len(weapons))
print("weapon categories:", dict(Counter(w[0] for w in weapons)))
print("armor:", len(ARMOR))
print("total:", len(new_items))
print("categories:", dict(Counter(item["分类"] for item in new_items)))
