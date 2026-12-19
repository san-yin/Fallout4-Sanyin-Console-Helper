import re
from collections import Counter

path = r"c:\Users\三音大人\.trae-cn\work\.trae\toolcall-output\call_p1e2tHnxXwEU449TLRpTD6L3.txt"
lines = open(path, encoding="utf-8").read().splitlines()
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

PREFIX = {
    "FO4AUT": "01",
    "FO4WW": "02",
    "FO4FH": "03",
    "FO4CW": "04",
    "FO4VT": "05",
    "FO4NW": "06",
}

parsed = []
for cells in rows:
    section_name = cells[0]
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
    prefix = ""
    if is_dlc or code.startswith("XX"):
        m = re.search(r"\{\{Icon\|(FO4[A-Z]+)", joined)
        if m and m.group(1) in PREFIX:
            prefix = PREFIX[m.group(1)]
        else:
            prefix = "??"
        if code.startswith("XX"):
            code = code[2:]
        code = prefix + code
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
    parsed.append((section_name, name, code, is_dlc, "FO4FH" in joined, "FO4NW" in joined))

print("rows", len(parsed))
print(Counter(r[0] for r in parsed))
print("unresolved", [r for r in parsed if "??" in r[2]])
for r in parsed:
    print(r[0], "|", r[1], "|", r[2], "|", "DLC" if r[3] else "")
