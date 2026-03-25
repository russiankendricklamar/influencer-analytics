"""Target accounts configuration organized by niche and platform.

Each niche maps to a dict of platform -> list of usernames.
The orchestrator merges all active niches into a flat TARGET_ACCOUNTS dict.
"""

NICHE_ACCOUNTS: dict[str, dict[str, list[str]]] = {
    "girl-next-door": {
        "tiktok": [
            # --- Already tracked (22 accounts) ---
            "addisonre", "gabxxrielle",
            "theglownarrative", "_luna.rayne_",
            "roomie.ro", "ari_n3ko",
            "brookemonk_", "icryatwork",
            "rachellldaguanno", "jesskeo",
            "eliana.kalogeras", "kaylamalecc",
            "domelipa", "xkarentorresx",
            "viola_taxz", "noelchristin111",
            "millane", "shaana_violeta",
            "dasha__shamarina", "kkamaaaaa",
            "lunavale0128", "kessie.x5",
            # --- New: Lifestyle / everyday vibe (10K-1M) ---
            "alix.earle", "mikayla.nogueira",
            "tinx", "chrissychlapecka",
            "sarahmagusara", "itsaishasofia",
            "emilyhafner", "caleighcounts",
            "paigehenze", "sydneyserena",
            "zoelaverne", "laurenkettering",
            "mikirae", "notyourgirlfriendshow",
            "marianacastroo", "olivia.ponton",
            "avanigregg", "madimonroe",
            "dixiedamelio", "rileyhubatka",
            "sofia.fillippaaa", "breckie.hill",
            "tabitha_swatosh", "oliviarodrigoo",
            "isabellaavila_", "noeneubanks",
            "sarahfriedelx", "chloeting",
            "kelz.wright", "gigihadids",
            "makaylathompsonn", "kelseykreppel",
            "camilaraznovich", "daniellekang",
            "camimendes", "sofiawylie",
            "mahjabin_jannat", "zaralarssonofficial",
            "claudiatihan", "joshrichards",
            "taylorholderr", "laurenschwab_",
            "briandatobar", "isabelamoner",
            "summermckeen", "jasminhernandezz",
            "ellenmademedoit", "tatemcrae",
            "littlesimsie", "jazminesullivan",
            # --- New: Relatable / GRWM / daily routine ---
            "maryannevig", "kellyymariee",
            "itsjustjazz_", "isabellarosas",
            "averyywoods", "chloe.bailey",
            "naliachami", "stassie",
            "valentinafradegrada", "carodaur",
            "hannahstocking", "itsyagirljojo",
            "sofiamirana", "chiaraloves",
            "nataliehalcro", "matildalov",
            "elliezeiler", "lorengray",
            "nessabarrett", "jadenmcneil",
            "bellapoarch", "waifumia",
            "meganplays", "sofiavergara",
            "lainey.wilson", "katiefeeneyy",
            "sienamae", "sadiegrowtik",
            "haleybaylee", "livmorgan",
            # --- New: Micro-influencers (10K-100K) ---
            "jannahnicole", "maddiesreality",
            "elizahowlett", "jessicawallacee",
            "blairezuckermann", "alyssajmckayla",
            "sadiecrowell", "jasmynelora",
            "sarinaamarie", "maddymccubbin",
            "miamelano", "ameliezilber",
            "bryannetshep", "bbyanni",
            "tiffanymofit", "alianovaaa",
            "zoejessee", "naomiheartsxo",
            "itsemmabrook", "meganmariiiee",
        ],
        # Instagram accounts can be added when IG collection is re-enabled
        # "instagram": [
        #     "_luna.rayne_", "kessssssie",
        # ],
    },
}


def get_target_accounts(
    niches: list[str] | None = None,
) -> dict[str, list[str]]:
    """Merge niche accounts into a flat platform -> usernames dict.

    Args:
        niches: List of niche names to include. None means all niches.

    Returns:
        Dict mapping platform name to list of unique usernames.
    """
    result: dict[str, list[str]] = {}

    active_niches = niches or list(NICHE_ACCOUNTS.keys())

    for niche in active_niches:
        niche_data = NICHE_ACCOUNTS.get(niche, {})
        for platform, usernames in niche_data.items():
            existing = result.get(platform, [])
            seen = set(existing)
            merged = existing + [u for u in usernames if u not in seen]
            result[platform] = merged

    return result


def get_username_niche(platform: str, username: str) -> str | None:
    """Return the niche tag for a given platform/username, or None."""
    for niche, platforms in NICHE_ACCOUNTS.items():
        if username in platforms.get(platform, []):
            return niche
    return None
