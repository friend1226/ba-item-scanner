import json
from collections import defaultdict

with open("../data/names.json", encoding="utf-8") as f:
    items = json.load(f)

icon_map = defaultdict(list)
for item in items:
    icon_map[item["icon"]].append(item)

dups = {icon: entries for icon, entries in icon_map.items() if len(entries) > 1}

if not dups:
    print("중복 없음")
else:
    print(f"중복 icon {len(dups)}개:\n")
    for icon, entries in sorted(dups.items()):
        print(f"  {icon}")
        for e in entries:
            print(f"    [{e['category']}] {e['name']}  (id={e['id']})")
