"""Trees of affiliations and occupations, which group lies in which.

Like places.py: every group names only its direct parent. A character in the Marines
belongs to 'World Government' as well. Sub-groups from the wiki (Marines > G-5) stay
below their group. Entries marked with '?' are guesses that still need checking.
"""

# --- Affiliations: group -> parent group ---

AFFILIATION_PARENTS = {
    # World Government
    "Marines": "World Government",
    "SWORD": "Marines",
    "Cipher Pol": "World Government",
    "CP0": "Cipher Pol",
    "CP9": "Cipher Pol",
    "Impel Down": "World Government",
    "Newkama Land": "Impel Down",  # ? inside Impel Down, but its own group of escapees
    "Enies Lobby": "World Government",
    "World Nobles": "World Government",
    "Five Elders": "World Government",
    "Knights of God": "World Government",
    "Seven Warlords of the Sea": "World Government",
    "Seraphim": "World Government",

    # Crews and their parts
    "Buggy's Delivery": "Cross Guild",  # ?
    "Buggy Pirates": "Buggy's Delivery",  # ?
    "Charlotte Family": "Big Mom Pirates",  # a family, but almost all are crew members
    "Tontatta Pirates": "Straw Hat Grand Fleet",
    "New Giant Warrior Pirates": "Straw Hat Grand Fleet",
    "Barto Club": "Straw Hat Grand Fleet",
    "Beautiful Pirates": "Straw Hat Grand Fleet",
    "Happo Navy": "Straw Hat Grand Fleet",
    "Yonta Maria Grand Fleet": "Straw Hat Grand Fleet",
    "Ideo Pirates": "Straw Hat Grand Fleet",
    "Kuja Pirates": "Kuja",
    "NEO MADS": "MADS",

    # Countries and the groups inside them
    "Nefertari Family": "Arabasta Kingdom",
    "Germa 66": "Germa Kingdom",
    "Vinsmoke Family": "Germa Kingdom",
    "Neptune Family": "Ryugu Kingdom",
    "Tonta Corps": "Tontatta Kingdom",
    "Inuarashi Musketeer Squad": "Mokomo Dukedom",
    "Guardians": "Mokomo Dukedom",  # ?
    "Elbaph Royal Family": "Elbaph",
    "Riku Family": "Dressrosa",
    "Kouzuki Family": "Wano Country",
    "Kurozumi Family": "Wano Country",
    "Orochi Oniwabanshu": "Wano Country",
    "Mimawarigumi": "Wano Country",
    "Nine Red Scabbards": "Kouzuki Family",
    "Galley-La Company": "Water 7",
    "Franky Family": "Water 7",
    "Tom's Workers": "Water 7",
    "Shandia": "Skypiea",
    "God's Army": "Skypiea",
    "God's Guards": "Skypiea",
}

# --- Occupations: occupation -> parent group ---

ROYALTY = "Royalty"
MILITARY = "Military"
CRIME = "Crime"
CRAFTS = "Crafts"
FOOD = "Food and Drink"
ENTERTAINMENT = "Entertainment"
KNOWLEDGE = "Science and Knowledge"
POLITICS = "Politics"
PRISON = "Prison"
ANIMALS = "Animals and Objects"

OCCUPATION_PARENTS = {
    # Marine ranks
    "Fleet Admiral": "Marine",
    "Admiral": "Marine",
    "Vice Admiral": "Marine",
    "Rear Admiral": "Marine",
    "Commodore": "Marine",
    "Marine Captain": "Marine",
    "Lieutenant Commander": "Marine",
    "Lieutenant": "Marine",
    "Lieutenant Junior Grade": "Marine",
    "Ensign": "Marine",
    "Chief Petty Officer": "Marine",
    "Master Chief Petty Officer": "Marine",
    "Seaman Recruit": "Marine",
    "Marine Officer": "Marine",
    "Base Commander": "Marine",
    "Marine": "World Government",
    "Cipher Pol Agent": "World Government",

    # Pirates
    "Captain": "Pirate",
    "First Mate": "Pirate",
    "Pirate Apprentice": "Pirate",
    "Pretend Pirate": "Pirate",
    "Pirate Officer": "Pirate",
    "Pirate Executive Officer": "Pirate Officer",
    "Pirate Elite Officer": "Pirate Officer",
    "Division Commander": "Pirate Officer",
    "Titanic Captain": "Pirate Officer",
    "Shinuchi": "Pirate Officer",
    "Sweet Commander": "Pirate Officer",
    "Senior Officer": "Pirate Officer",
    "Officer Agent": "Pirate Officer",
    "Frontier Agent": "Pirate Officer",
    "Gifter": "Pirate",
    "Combatant": "Pirate",
    "Navigator": "Pirate",
    "Helmsman": "Pirate",

    # Royalty and nobility
    "King": ROYALTY,
    "Queen": ROYALTY,
    "Prince": ROYALTY,
    "Princess": ROYALTY,
    "Shogun": ROYALTY,
    "Daimyo": ROYALTY,
    "Ruler": ROYALTY,
    "Noble": ROYALTY,
    "World Noble": ROYALTY,
    "Empress of Amazon Lily": ROYALTY,

    # Politics
    "Minister": POLITICS,
    "Mayor": POLITICS,
    "Co-Head of the World Government": POLITICS,
    "Chief Justices of Enies Lobby": POLITICS,
    "Village headman": POLITICS,

    # Fighters and soldiers
    "Soldier": MILITARY,
    "Royal Guard": MILITARY,
    "Guard": MILITARY,
    "Warrior": MILITARY,
    "Shandia Warrior": "Warrior",
    "Warrior God": "Warrior",
    "Samurai": MILITARY,
    "Ninja": MILITARY,
    "Kunoichi": "Ninja",
    "Mercenary": MILITARY,
    "Swordsman": MILITARY,
    "Sniper": MILITARY,
    "Martial Artist": MILITARY,
    "Bounty Hunter": MILITARY,  # ?

    # Crime
    "Bandit": CRIME,
    "Thief": CRIME,
    "Assassin": CRIME,
    "Hitman": CRIME,
    "Con Artist": CRIME,
    "Mobster": CRIME,
    "Yakuza": CRIME,
    "Yakuza Boss": "Yakuza",
    "Highway Robber": CRIME,
    "Graverobber": CRIME,
    "Slave trader": CRIME,
    "Debt Collector": CRIME,
    "Criminal": CRIME,
    "Fugitive": CRIME,

    # Prison
    "Prisoner": PRISON,
    "Prison Guard": PRISON,
    "Prisoner Mine Guard": PRISON,
    "Head Jailer": PRISON,
    "Vice Warden": PRISON,
    "Chief Warden": PRISON,
    "Jailer Beast": PRISON,

    # Crafts
    "Shipwright": CRAFTS,
    "Carpenter": CRAFTS,
    "Blacksmith": CRAFTS,
    "Swordsmith": CRAFTS,
    "Dismantler": CRAFTS,
    "Coating Mechanic": CRAFTS,
    "Dyer": CRAFTS,
    "Jewelry Designer": CRAFTS,
    "Fashion Designer": CRAFTS,
    "Firework maker": CRAFTS,
    "Pyrotechnician": CRAFTS,
    "Dock One Foreman": CRAFTS,

    # Food and drink
    "Cook": FOOD,
    "Chef": FOOD,
    "Head Chef": "Chef",
    "Pastry Chef": "Chef",
    "Waiter": FOOD,
    "Bartender": FOOD,
    "Restaurant Owner": FOOD,
    "Takoyaki seller": FOOD,
    "Fishmonger": FOOD,

    # Entertainment
    "Actor": ENTERTAINMENT,
    "Dancer": ENTERTAINMENT,
    "Backup dancer": "Dancer",
    "Musician": ENTERTAINMENT,
    "Singer": ENTERTAINMENT,
    "DJ": ENTERTAINMENT,
    "Announcer": ENTERTAINMENT,
    "Magician": ENTERTAINMENT,
    "Geisha": ENTERTAINMENT,
    "Kamuro": "Geisha",
    "Wrestler": ENTERTAINMENT,
    "Sumo Wrestler": "Wrestler",
    "Gladiator": ENTERTAINMENT,
    "Turtle Car Racer": ENTERTAINMENT,
    "Impersonator": ENTERTAINMENT,

    # Science and knowledge
    "Scientist": KNOWLEDGE,
    "Doctor": KNOWLEDGE,
    "Nurse": "Doctor",
    "Archaeologist": KNOWLEDGE,
    "Botanist": KNOWLEDGE,
    "Teacher": KNOWLEDGE,
    "Student": KNOWLEDGE,
    "Quiz Researcher": KNOWLEDGE,
    "Reporter": KNOWLEDGE,
    "Explorer": KNOWLEDGE,
    "Adventurer": "Explorer",

    # Zombies of Thriller Bark
    "General Zombie": "Zombie",
    "Soldier Zombie": "Zombie",
    "Wild Zombie": "Zombie",

    # Animals and objects with a job
    "Pet": ANIMALS,
    "Steed": ANIMALS,
    "Mount": ANIMALS,
    "Kingsbird": ANIMALS,
    "Transportation": ANIMALS,
    "Royal Transport": ANIMALS,
    "Sword": ANIMALS,
    "Living Weapon": ANIMALS,
    "human weapons": ANIMALS,
    "Cyborgs": ANIMALS,
}


def parents_of(name, tree):
    """All groups above a group, from the top down: 'SWORD' -> ['World Government', 'Marines']."""
    parents = []
    while name in tree:
        name = tree[name]
        parents.append(name)
    return parents[::-1]