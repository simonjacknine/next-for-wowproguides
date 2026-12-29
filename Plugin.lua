local _, NS = ...

NS.Register({
    id="jacknine.next.wowpro", logicalSourceId="guide:wowpro",
    title="WoW-Pro", version="1.0.0", apiMajor=1, minApiMinor=0,
    upstream={"WoWPro", "WoWPro_Leveling"}, interfaces={16001, 11509, 20506, 50504}, capabilities={"targetSource"},
}, true)
