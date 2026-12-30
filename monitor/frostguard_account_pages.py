"""Frostguard's per-account sidebar, taken from the operator panel.

ConfigCategory is not the page list. City Events, Extra City Events, Rally,
Shop, and the alliance pages are separate tabs.
"""

from __future__ import annotations

from typing import Any

# id, title, description, header toggle key or "".
# Order follows the Nightly Dev sidebar. Stable and Nightly omit the pages
# those builds do not ship.
_PAGES: tuple[tuple[str, str, str, str], ...] = (
    ("dummy-task", "Dummy Task", "This task will run infinitely until it finds 'go.png' image. Checks every 5 seconds. Reschedules for 60 mins if found.", "DUMMY_TASK_ENABLED_BOOL"),
    ("city-upgrades", "City Upgrades", "Configure automated building upgrades safely.", ""),
    ("city-shield", "City Shield", "Opens City Bonus, Wars, reads the active Shield timer, and uses a duration from inventory or optional gem buy when Owned is 0.", ""),
    ("city-events", "City Events", "Configure automated tasks for internal city events.", ""),
    ("extra-city-events", "Extra City Events", "Arena and the other daily city tasks.", ""),
    ("rally", "Rally", "Polar Terror and manual rally join.", ""),
    ("shops", "Shop", "Nomadic Merchant, Bank, and Mystery Shop.", ""),
    ("gather", "Gather", "Send marches for selected resources, level targets, and gathering options.", "GATHER_TASK_BOOL"),
    ("intel", "Intel", "Choose the intel types to process and optional rally flag behavior.", "INTEL_BOOL"),
    ("alliance", "Alliance", "Manage daily alliance collection, autojoin behavior, and help requests.", ""),
    ("alliance-championship", "Alliance Championship", "Configure Alliance Championship deployment position and troop composition.", "ALLIANCE_CHAMPIONSHIP_BOOL"),
    ("alliance-shop", "Alliance Shop", "Configure automatic purchasing from the alliance shop.", "ALLIANCE_SHOP_ENABLED_BOOL"),
    ("alliance-mobilization", "Alliance Mobilization", "Automatically participate in alliance mobilization events.", "ALLIANCE_MOBILIZATION_BOOL"),
    ("bear-trap", "Bear Trap", "Set each Bear Trap's UTC start time once; the bot repeats it every 48 hours.", ""),
    ("beast-hunting", "Beast Hunting", "Automatically hunts beasts on the world map using available stamina and march queues.", "BEAST_HUNTING_ENABLED_BOOL"),
    ("fishing", "Fishing Tournament", "Uses available ordinary bait. Dodges on descent and seeks a full haul on return.", "FISHING_MINIGAME_ENABLED_BOOL"),
    ("training", "Training", "Automates training of troops for your city.", "TRAIN_BOOL"),
    ("heal-troops", "Heal Troops", "Opens the Infirmary from Research Center centering and heals wounded troops. Uses the free-speedup path only.", "HEAL_TROOPS_BOOL"),
    ("enlistment", "Enlistment", "Opens the Enlistment Office from Research Center centering and enlists available survivors.", "ENLISTMENT_BOOL"),
    ("research", "Research", "Automates research technology in your city.", "RESEARCH_ENABLED_BOOL"),
    ("pets", "Pets", "Configure automatic pet skill activation and management.", ""),
    ("events", "Events", "Journey of Light, mercenaries, hero missions, and trucks.", ""),
    ("experts", "Experts", "Automates expert skill management and hero class assignments.", ""),
    ("chief-orders", "Chief Order", "Configure which chief orders to automatically complete.", ""),
    ("skip-tutorial", "Skip Tutorial", "This task will attempt to skip the initial tutorial. Use with caution on new accounts.", "SKIP_TUTORIAL_ENABLED_BOOL"),
)

# Pages that exist only on Nightly Dev. Stable and Nightly keep the older set.
_NIGHTLY_DEV_PAGES = frozenset({"city-shield", "heal-troops", "enlistment"})
# Bulk edit task uses ProfileSetupPanel, which omits Dummy Task.
_BULK_SKIP_PAGES = frozenset({"dummy-task"})
_STABLE_ONLY_KEYS = frozenset({"INTEL_FC_ERA_BOOL"})
_NIGHTLY_DEV_ONLY_KEYS = frozenset(
    {
        "BAKERY_FARM_COLLECT_BOOL",
        "BAKERY_FARM_COLLECT_FARM_PRESENT_BOOL",
        "JOURNEY_OF_LIGHT_UNLOCK_SECOND_QUEUE_BOOL",
        "JOURNEY_OF_LIGHT_UNLOCK_THIRD_QUEUE_BOOL",
        "JOURNEY_OF_LIGHT_ASSEMBLE_CHESTS_BOOL",
        "POLAR_TERROR_EXPERT_BONUS_LAYOUT_STRING",
    }
)
_HEADER_TITLES = {
    "gather": "Activate Gathering",
    "intel": "Enable Intel Runs",
    "dummy-task": "Enable Dummy Task",
    "training": "Enable Training",
    "research": "Enable Research",
    "heal-troops": "Enable Heal Troops",
    "enlistment": "Enable Enlistment",
    "beast-hunting": "Enable Beast Hunting",
    "fishing": "Enable Fishing Minigame Task",
    "alliance-championship": "Enable Alliance Championship",
    "alliance-shop": "Enable Alliance Shop",
    "alliance-mobilization": "Enable Alliance Mobilization",
    "skip-tutorial": "Enable Skip Tutorial",
}

_PAGE_INDEX = {page_id: index for index, (page_id, _title, _desc, _toggle) in enumerate(_PAGES)}
_PAGE_TITLE = {page_id: title for page_id, title, _desc, _toggle in _PAGES}
_PAGE_DESC = {page_id: desc for page_id, _title, desc, _toggle in _PAGES}
_PAGE_TOGGLE = {page_id: toggle for page_id, _title, _desc, toggle in _PAGES if toggle}

# section title, then (key, label, beside_key or "").
_LAYOUT: dict[str, tuple[tuple[str, tuple[tuple[str, str, str], ...]], ...]] = {
    "dummy-task": (
        ("", (("DUMMY_TASK_PRIORITY_INT", "Priority:", ""),)),
    ),
    "city-upgrades": (
        (
            "",
            (
                ("CITY_UPGRADE_FURNACE_BOOL", "Upgrade Furnace", ""),
                ("CITY_UPGRADE_RESERVE_PRODUCTION_BOOL", "Reserve training/research for required upgrades", ""),
                ("CITY_UPGRADE_PRIORITISE_FURNACE_BOOL", "Prioritise Furnace (Not recommended — under construction)", ""),
                ("CITY_ACCEPT_NEW_SURVIVORS_BOOL", "Accept new survivors", ""),
                ("CITY_ACCEPT_NEW_SURVIVORS_OFFSET_INT", "Offset Time", "CITY_ACCEPT_NEW_SURVIVORS_BOOL"),
            ),
        ),
    ),
    "city-events": (
        (
            "",
            (
                ("DAILY_MISSION_BOOL", "Claim daily missions", ""),
                ("DAILY_MISSION_OFFSET_INT", "Offset", "DAILY_MISSION_BOOL"),
                ("DAILY_MISSION_AUTO_SCHEDULE_BOOL", "Auto schedule daily mission claim", ""),
                ("BOOL_DO_EXPLORATION", "Do Exploration", ""),
                ("DO_EXPLORATION_QUICK_DEPLOY_BOOL", "Use Quick Deploy before each fight", ""),
                ("BOOL_EXPLORATION_CHEST", "Claim exploration chest", ""),
                ("INT_EXPLORATION_CHEST_OFFSET", "Offset", "BOOL_EXPLORATION_CHEST"),
                ("MAIL_REWARDS_BOOL", "Claim mail rewards", ""),
                ("MAIL_REWARDS_OFFSET_INT", "Offset", "MAIL_REWARDS_BOOL"),
                ("LIFE_ESSENCE_BOOL", "Claim life essence", ""),
                ("LIFE_ESSENCE_BUY_WEEKLY_SCROLL_BOOL", "Buy weekly scroll", ""),
                ("LIFE_ESSENCE_OFFSET_INT", "Offset", "LIFE_ESSENCE_BOOL"),
                ("BOOL_CRYSTAL_LAB_FC", "Claim crystal lab FC", ""),
                ("BOOL_CRYSTAL_LAB_DAILY_DISCOUNTED_RFC", "Claim daily 50% RFC", ""),
                ("INT_WEEKLY_RFC", "Monday refinement", "BOOL_CRYSTAL_LAB_DAILY_DISCOUNTED_RFC"),
                ("WAR_ACADEMY_TASK_BOOL", "Claim war academy crystal shards", ""),
            ),
        ),
    ),
    "extra-city-events": (
        (
            "Arena",
            (
                ("ARENA_TASK_BOOL", "Enable arena", ""),
                ("ARENA_TASK_ACTIVATION_TIME_STRING", "Activation time (UTC)", ""),
                ("ARENA_TASK_EXTRA_ATTEMPTS_INT", "Extra attempts", ""),
                ("ARENA_TASK_REFRESH_WITH_GEMS_BOOL", "Allow paid list refreshes", ""),
                ("ARENA_TASK_ATTACK_QUICK_DEPLOY_BOOL", "Use Quick Deploy for attacks", ""),
                ("ARENA_TASK_ALLIANCE_POLICY_STRING", "Alliance filter", ""),
                ("ARENA_TASK_SERVER_POLICY_STRING", "Server policy", ""),
            ),
        ),
        (
            "Other Tasks",
            (
                ("BOOL_VIP_POINTS", "Claim daily VIP rewards", ""),
                ("STOREHOUSE_CHEST_BOOL", "Claim storehouse chests + stamina", ""),
                ("STOREHOUSE_STAMINA_CLAIM_TIME_STRING", "Stamina claim time", "STOREHOUSE_CHEST_BOOL"),
                ("BOOL_HERO_RECRUITMENT", "Open recruitment hero chests", ""),
                ("DAILY_LABYRINTH_BOOL", "Complete daily labyrinth", ""),
                ("VIP_MONTHLY_BUY_BOOL", "Buy monthly VIP (10k gems)", ""),
                ("TUNDRA_TREK_SUPPLIES_BOOL", "Claim Trek Supplies", ""),
                ("TUNDRA_TREK_AUTOMATION_BOOL", "Tundra Trek Automation", ""),
                ("BAKERY_FARM_COLLECT_BOOL", "Enable Collect of Bakery and Farm rewards", ""),
                ("BAKERY_FARM_COLLECT_FARM_PRESENT_BOOL", "Farm is present", "BAKERY_FARM_COLLECT_BOOL"),
            ),
        ),
    ),
    "rally": (
        (
            "Polar Terror",
            (
                ("POLAR_TERROR_ENABLED_BOOL", "Enable Polar Terror Hunting", ""),
                ("POLAR_TERROR_MODE_STRING", "Operation Mode", ""),
                ("POLAR_TERROR_EXPERT_BONUS_LAYOUT_STRING", "Expert Bonus", ""),
                ("POLAR_TERROR_LEVEL_INT", "Level", ""),
                ("POLAR_TERROR_HIGHEST_LEVEL_BOOL", "Always use the highest available level", ""),
                ("POLAR_TERROR_MARCHES_INT", "Number of Marches", ""),
                ("STAMINA_RESERVE_INT", "Stamina Reserve", ""),
                ("POLAR_TERROR_USE_STAMINA_ITEMS_BOOL", "Use stamina items when needed", ""),
                ("POLAR_TERROR_STAMINA_ITEM_RESERVE_INT", "Item Reserve", ""),
                ("POLAR_TERROR_MARCH_1_FLAG_STRING", "March 1 Flag", ""),
                ("POLAR_TERROR_MARCH_2_FLAG_STRING", "March 2 Flag", ""),
                ("POLAR_TERROR_MARCH_3_FLAG_STRING", "March 3 Flag", ""),
                ("POLAR_TERROR_MARCH_4_FLAG_STRING", "March 4 Flag", ""),
                ("POLAR_TERROR_MARCH_5_FLAG_STRING", "March 5 Flag", ""),
                ("POLAR_TERROR_MARCH_6_FLAG_STRING", "March 6 Flag", ""),
            ),
        ),
        (
            "Manual Rally Join",
            (
                ("RALLY_ENABLED_BOOL", "Manual Rally Join (Preemptive)", ""),
                ("RALLY_MODE_STRING", "Operation Mode", ""),
                ("RALLY_MARCHES_INT", "Number of Marches", ""),
                ("RALLY_TARGET_STRING", "Target", ""),
                ("RALLY_MARCH_1_FLAG_STRING", "March 1 Flag", ""),
                ("RALLY_MARCH_2_FLAG_STRING", "March 2 Flag", ""),
                ("RALLY_MARCH_3_FLAG_STRING", "March 3 Flag", ""),
                ("RALLY_MARCH_4_FLAG_STRING", "March 4 Flag", ""),
                ("RALLY_MARCH_5_FLAG_STRING", "March 5 Flag", ""),
                ("RALLY_MARCH_6_FLAG_STRING", "March 6 Flag", ""),
            ),
        ),
    ),
    "shops": (
        (
            "Nomadic Merchant",
            (
                ("BOOL_NOMADIC_MERCHANT", "Buy resources", ""),
                ("BOOL_NOMADIC_MERCHANT_VIP_POINTS", "Buy VIP points", ""),
            ),
        ),
        (
            "Bank",
            (
                ("BOOL_BANK", "Enable Bank", ""),
                ("INT_BANK_DELAY", "Period", ""),
            ),
        ),
        (
            "Mystery Shop",
            (
                ("BOOL_MYSTERY_SHOP", "Enable Mystery Shop", ""),
                ("BOOL_MYSTERY_SHOP_250_HERO_WIDGET", "Buy 50% discounted hero gear (250 badges)", ""),
                ("BOOL_MYSTERY_SHOP_250_SHARD", "Buy generic shards (250 badges)", ""),
            ),
        ),
        (
            "Labyrinth Shop",
            (
                ("BOOL_LABYRINTH_SHOP", "Buy weekly items", ""),
            ),
        ),
    ),
    "gather": (
        (
            "",
            (
                ("GATHER_MEAT_BOOL", "Meat", ""),
                ("GATHER_MEAT_LEVEL_INT", "Level", "GATHER_MEAT_BOOL"),
                ("GATHER_WOOD_BOOL", "Wood", ""),
                ("GATHER_WOOD_LEVEL_INT", "Level", "GATHER_WOOD_BOOL"),
                ("GATHER_COAL_BOOL", "Coal", ""),
                ("GATHER_COAL_LEVEL_INT", "Level", "GATHER_COAL_BOOL"),
                ("GATHER_IRON_BOOL", "Iron", ""),
                ("GATHER_IRON_LEVEL_INT", "Level", "GATHER_IRON_BOOL"),
            ),
        ),
        (
            "March Settings",
            (
                ("GATHER_ACTIVE_MARCH_QUEUE_INT", "Active queues", ""),
                ("GATHER_ONLY_FULL_RESOURCES_BOOL", "Only search for full resources", ""),
                ("GATHER_DOWNGRADE_LEVEL_BOOL", "Downgrade level if no node is found", ""),
                ("GATHER_REMOVE_HEROS_BOOL", "Remove 2nd and 3rd hero from march", ""),
                ("GATHER_NO_HERO_FALLBACK_BOOL", "Send without heroes if Gather hero is unavailable", ""),
            ),
        ),
        (
            "Boosts",
            (
                ("GATHER_SPEED_BOOL", "Gather Speed Boost", ""),
                ("GATHER_SPEED_BOOST_TYPE_STRING", "Boost", "GATHER_SPEED_BOOL"),
                ("TEST_GATHER_DEPLOY_PREEMPTION_BOOL", "TEST: Trigger Preemption on Gather Deploy", ""),
            ),
        ),
    ),
    "intel": (
        (
            "Intel Categories",
            (
                ("INTEL_FC_ERA_BOOL", "Fire Crystal Era", ""),
                ("INTEL_FIRE_BEAST_BOOL", "Fire Beast", ""),
                ("INTEL_BEASTS_BOOL", "Beast", ""),
                ("INTEL_CAMP_BOOL", "Survivors", ""),
                ("INTEL_EXPLORATION_BOOL", "Journey", ""),
            ),
        ),
        (
            "Processing",
            (
                ("INTEL_SMART_PROCESSING_BOOL", "Use Smart Intel Processing", ""),
                ("INTEL_RECALL_GATHER_TROOPS_BOOL", "Recall Gather Troops", ""),
                ("INTEL_USE_FLAG_BOOL", "Use Beast Flag", ""),
                ("INTEL_BEASTS_FLAG_INT", "Flag", "INTEL_USE_FLAG_BOOL"),
            ),
        ),
    ),
    "alliance": (
        (
            "Daily Claims",
            (
                ("ALLIANCE_TECH_BOOL", "Tech contribution", ""),
                ("ALLIANCE_TECH_OFFSET_INT", "Offset", "ALLIANCE_TECH_BOOL"),
                ("ALLIANCE_CHESTS_BOOL", "Claim chests", ""),
                ("ALLIANCE_CHESTS_OFFSET_INT", "Offset", "ALLIANCE_CHESTS_BOOL"),
                ("ALLIANCE_HONOR_CHEST_BOOL", "Claim honor chest", ""),
                ("ALLIANCE_TRIUMPH_BOOL", "Claim Triumph", ""),
                ("ALLIANCE_TRIUMPH_OFFSET_INT", "Offset", "ALLIANCE_TRIUMPH_BOOL"),
                ("ALLIANCE_LIFE_ESSENCE_BOOL", "Claim allies essence", ""),
                ("ALLIANCE_LIFE_ESSENCE_OFFSET_INT", "Fail offset", "ALLIANCE_LIFE_ESSENCE_BOOL"),
            ),
        ),
        (
            "Rally AutoJoin",
            (
                ("ALLIANCE_AUTOJOIN_BOOL", "Enable Autojoin", ""),
                ("ALLIANCE_AUTOJOIN_QUEUES_INT", "Queues", ""),
                ("ALLIANCE_HELP_BOOL", "Help alliance requests", ""),
            ),
        ),
        (
            "Troop Source",
            (
                ("ALLIANCE_AUTOJOIN_USE_ALL_TROOPS_BOOL", "All Troops", ""),
                ("ALLIANCE_AUTOJOIN_USE_PREDEFINED_FORMATION_BOOL", "Use Formation", ""),
            ),
        ),
    ),
    "alliance-championship": (
        (
            "",
            (
                ("ALLIANCE_CHAMPIONSHIP_POSITION_STRING", "Position", ""),
                ("ALLIANCE_CHAMPIONSHIP_OVERRIDE_DEPLOY_BOOL", "Override Current Deployment", ""),
                ("ALLIANCE_CHAMPIONSHIP_FLAG_STRING", "Flag Selection", ""),
                ("ALLIANCE_CHAMPIONSHIP_INFANTRY_PERCENTAGE_INT", "Infantry %", ""),
                ("ALLIANCE_CHAMPIONSHIP_LANCERS_PERCENTAGE_INT", "Lancers %", ""),
                ("ALLIANCE_CHAMPIONSHIP_MARKSMANS_PERCENTAGE_INT", "Marksmen %", ""),
            ),
        ),
    ),
    "alliance-shop": (
        (
            "Configuration",
            (
                ("ALLIANCE_SHOP_MIN_COINS_TO_ACTIVATE_INT", "Min Coins to Activate", ""),
                ("ALLIANCE_SHOP_MIN_COINS_INT", "Min Coins", ""),
                ("ALLIANCE_SHOP_MIN_PERCENTAGE_INT", "Min Percentage", ""),
            ),
        ),
        (
            "Purchase Priorities",
            (("ALLIANCE_SHOP_PRIORITIES_STRING", "Purchase Priorities", ""),),
        ),
    ),
    "alliance-mobilization": (
        (
            "Mission Types",
            (
                ("ALLIANCE_MOBILIZATION_GATHER_RESOURCES_BOOL", "Gathering", ""),
                ("ALLIANCE_MOBILIZATION_DEFEAT_BEASTS_BOOL", "Beast Slaying", ""),
                ("ALLIANCE_MOBILIZATION_TRAIN_TROOPS_BOOL", "Training", ""),
                ("ALLIANCE_MOBILIZATION_BUILD_SPEEDUPS_BOOL", "Build Speedups", ""),
                ("ALLIANCE_MOBILIZATION_TRAINING_SPEEDUPS_BOOL", "Training Speedups", ""),
                ("ALLIANCE_MOBILIZATION_USE_SPEEDUPS_BOOL", "Use Speedups", ""),
                ("ALLIANCE_MOBILIZATION_USE_GEMS_BOOL", "Use Gems", ""),
                ("ALLIANCE_MOBILIZATION_BUY_PACKAGE_BOOL", "Buy Package", ""),
                ("ALLIANCE_MOBILIZATION_CHIEF_GEAR_CHARM_BOOL", "Chief Gear Charm", ""),
                ("ALLIANCE_MOBILIZATION_CHIEF_GEAR_SCORE_BOOL", "Chief Gear Score", ""),
                ("ALLIANCE_MOBILIZATION_HERO_GEAR_STONE_BOOL", "Hero Gear Stone", ""),
                ("ALLIANCE_MOBILIZATION_MYTHIC_SHARD_BOOL", "Mythic Shard", ""),
                ("ALLIANCE_MOBILIZATION_FIRE_CRYSTAL_BOOL", "Fire Crystal", ""),
                ("ALLIANCE_MOBILIZATION_RALLY_BOOL", "Rally", ""),
                ("ALLIANCE_MOBILIZATION_EXPERT_SKILL_SPEEDUPS_BOOL", "Expert Skill Speedups", ""),
                ("ALLIANCE_MOBILIZATION_EXPERT_SIGILS_BOOL", "Expert Sigils", ""),
                ("ALLIANCE_MOBILIZATION_BOOKS_OF_KNOWLEDGE_BOOL", "Books of Knowledge", ""),
                ("ALLIANCE_MOBILIZATION_PET_ADVANCEMENT_BOOL", "Pet Advancement", ""),
                ("ALLIANCE_MOBILIZATION_ADVANCED_WILD_MARKS_BOOL", "Advanced Wild Marks", ""),
                ("ALLIANCE_MOBILIZATION_AUTO_ACCEPT_BOOL", "Auto Accept", ""),
                ("ALLIANCE_MOBILIZATION_USE_GEMS_FOR_ACCEPT_BOOL", "Use Gems for Accept", ""),
            ),
        ),
        (
            "Configuration",
            (
                ("ALLIANCE_MOBILIZATION_REWARDS_PERCENTAGE_STRING", "Rewards %", ""),
                ("ALLIANCE_MOBILIZATION_MINIMUM_POINTS_200_INT", "Min Points (200)", ""),
                ("ALLIANCE_MOBILIZATION_MINIMUM_POINTS_120_INT", "Min Points (120)", ""),
            ),
        ),
        (
            "Refresh Alliance Tasks (R4/R5)",
            (
                ("MOBILIZATION_REFRESH_SHARED_BOOL", "Refresh shared tasks", ""),
                ("MOBILIZATION_REFRESH_SPEEDUPS_BOOL", "All speedups", "MOBILIZATION_REFRESH_SHARED_BOOL"),
                ("MOBILIZATION_REFRESH_GEMS_BOOL", "Use gems", "MOBILIZATION_REFRESH_SHARED_BOOL"),
                ("MOBILIZATION_REFRESH_PURCHASES_BOOL", "Purchases and packs", "MOBILIZATION_REFRESH_SHARED_BOOL"),
                ("MOBILIZATION_REFRESH_CHIEF_GEAR_BOOL", "Chief gear and charms", "MOBILIZATION_REFRESH_SHARED_BOOL"),
                ("MOBILIZATION_REFRESH_HERO_GEAR_BOOL", "Hero gear", "MOBILIZATION_REFRESH_SHARED_BOOL"),
                ("MOBILIZATION_REFRESH_HERO_SHARDS_BOOL", "Hero shards", "MOBILIZATION_REFRESH_SHARED_BOOL"),
                ("MOBILIZATION_REFRESH_FIRE_CRYSTALS_BOOL", "Fire crystals", "MOBILIZATION_REFRESH_SHARED_BOOL"),
                ("MOBILIZATION_REFRESH_PETS_BOOL", "Pets", "MOBILIZATION_REFRESH_SHARED_BOOL"),
                ("MOBILIZATION_REFRESH_TROOP_TRAINING_BOOL", "Troop training", "MOBILIZATION_REFRESH_SHARED_BOOL"),
                ("MOBILIZATION_REFRESH_GATHERING_BOOL", "Gathering", "MOBILIZATION_REFRESH_SHARED_BOOL"),
                ("MOBILIZATION_REFRESH_BEASTS_BOOL", "Beasts", "MOBILIZATION_REFRESH_SHARED_BOOL"),
                ("MOBILIZATION_REFRESH_POLAR_TERROR_BOOL", "Polar Terror", "MOBILIZATION_REFRESH_SHARED_BOOL"),
            ),
        ),
    ),
    "bear-trap": (
        (
            "Bear Trap Timers & Protection",
            (
                ("BEAR_TRAP_PREPARATION_TIME_INT", "Preparation & protection lead time", ""),
                ("BEAR_TRAP_SCHEDULE_DATETIME_STRING", "Bear Trap 1 start (UTC)", ""),
                ("BEAR_TRAP_TIMER_1_PROTECTION_STRING", "Bear Trap 1 protection mode", "BEAR_TRAP_SCHEDULE_DATETIME_STRING"),
                ("BEAR_TRAP_TIMER_2_SCHEDULE_DATETIME_STRING", "Bear Trap 2 start (UTC)", ""),
                ("BEAR_TRAP_TIMER_2_PROTECTION_STRING", "Bear Trap 2 protection mode", "BEAR_TRAP_TIMER_2_SCHEDULE_DATETIME_STRING"),
            ),
        ),
        (
            "Automation",
            (
                ("BEAR_TRAP_EVENT_BOOL", "Enable Bear Trap automation", ""),
                ("BEAR_TRAP_NUMBER_INT", "Participation timer", "BEAR_TRAP_EVENT_BOOL"),
                ("BEAR_TRAP_PARTICIPATION_TRIGGER_STRING", "Participation trigger", "BEAR_TRAP_EVENT_BOOL"),
            ),
        ),
        (
            "Preparation",
            (
                ("BEAR_TRAP_ACTIVE_PETS_BOOL", "Activate pets before Bear Trap", ""),
                ("BEAR_TRAP_RECALL_TROOPS_BOOL", "Recall gathering troops before Bear Trap", ""),
                ("BEAR_TRAP_TAKE_TURNS_BOOL", "Take turns with other accounts on this emulator", ""),
                ("BEAR_TRAP_PRIORITY_SLOT_BOOL", "Priority slot for this account's Bear Trap", ""),
                ("BEAR_TRAP_PRIORITY_LEAD_MINUTES_INT", "Priority lead (minutes)", "BEAR_TRAP_PRIORITY_SLOT_BOOL"),
            ),
        ),
        (
            "Rally Behavior",
            (
                ("BEAR_TRAP_CALL_RALLY_BOOL", "Call Own Rally", ""),
                ("BEAR_TRAP_RALLY_FLAG_INT", "Rally Flag", ""),
                ("BEAR_TRAP_JOIN_RALLY_BOOL", "Enable Join Rally", ""),
                ("BEAR_TRAP_JOIN_PRIORITY_BOOL", "Priority joiner on this emulator", ""),
                ("BEAR_TRAP_JOIN_FLAG_INT", "Join Flag", "BEAR_TRAP_JOIN_RALLY_BOOL"),
            ),
        ),
        (
            "Build the squads for this account",
            (
                ("BEAR_SQUADS_ENABLED_BOOL", "Build the squads for this account", ""),
                ("BEAR_SQUADS_INFANTRY_INT", "Infantry per squad", "BEAR_SQUADS_ENABLED_BOOL"),
                ("BEAR_SQUADS_LANCERS_INT", "Lancers per squad", "BEAR_SQUADS_ENABLED_BOOL"),
                ("BEAR_SQUADS_REBUILD_DAYS_INT", "Rebuild every (days)", "BEAR_SQUADS_ENABLED_BOOL"),
            ),
        ),
    ),
    "beast-hunting": (
        (
            "",
            (
                ("BEAST_HUNTING_MARCHES_INT", "Active Marches", ""),
                ("BEAST_HUNTING_LEVEL_INT", "Beast Level", ""),
                ("STAMINA_RESERVE_INT", "Stamina Reserve", ""),
            ),
        ),
    ),
    "fishing": (
        (
            "Fishing Minigame",
            (
                ("FISHING_MAX_CASTS_INT", "Maximum casts per session (1–10)", ""),
                ("FISHING_TARGET_CATCHES_INT", "Target catches (1–100; limited by hook capacity)", ""),
                ("FISHING_SHORT_HAUL_RESTART_ENABLED_BOOL", "Retry a short haul before reaching the surface", ""),
                ("FISHING_MAX_RESTARTS_INT", "Maximum same-bait restarts (0–10)", ""),
                ("FISHING_DARK_CORNER_ENABLED_BOOL", "Hold a random corner when vision is lost without a Lantern", ""),
                ("FISHING_MAX_SPECIAL_CASTS_INT", "Maximum casts with special items (0–10)", ""),
                ("FISHING_USE_LANTERN_BOOL", "Use a Lantern for deep-water visibility", ""),
                ("FISHING_USE_STABILIZER_BOOL", "Use a Reel Stabilizer for two extra protections", ""),
                ("FISHING_REQUIRE_SPECIAL_ITEMS_BOOL", "Stop rather than cast without the selected special items", ""),
            ),
        ),
        (
            "Test Hook Loop",
            (("TEST_HOOK_LOOP_ENABLED_BOOL", "Enable Test Hook Loop", ""),),
        ),
    ),
    "training": (
        (
            "Troop Selection",
            (
                ("TRAIN_INFANTRY_BOOL", "Train Infantry", ""),
                ("TRAIN_MARKSMAN_BOOL", "Train Marksmen", ""),
                ("TRAIN_LANCER_BOOL", "Train Lancers", ""),
                ("TRAIN_PRIORITIZE_PROMOTION_BOOL", "Prioritize Troop Promotion", ""),
                ("TRAIN_MINISTRY_APPOINTMENT_BOOL", "Appoint Minister of Education", ""),
            ),
        ),
    ),
    "research": (
        (
            "",
            (
                ("RESEARCH_PRIORITIES_STRING", "Research Priorities", ""),
            ),
        ),
    ),
    "pets": (
        (
            "Pet Automation",
            (
                ("PET_SKILLS_BOOL", "Enable Pet Management", ""),
                ("ALLIANCE_PET_TREASURE_BOOL", "Alliance Treasure", ""),
                ("PET_PERSONAL_TREASURE_BOOL", "Personal Treasure", ""),
            ),
        ),
        (
            "Skill Configuration",
            (
                ("PET_SKILL_FOOD_BOOL", "Food Skill", ""),
                ("PET_SKILL_GATHERING_BOOL", "Gathering Skill", ""),
                ("PET_SKILL_STAMINA_BOOL", "Stamina Skill", ""),
                ("PET_SKILL_TREASURE_BOOL", "Treasure Skill", ""),
                ("PET_SKILL_GATHERING_RESOURCE_STRING", "Gathering Resource", ""),
            ),
        ),
    ),
    "events": (
        (
            "Journey of Light",
            (
                ("JOURNEY_OF_LIGHT_BOOL", "Journey of Light", ""),
                ("JOURNEY_OF_LIGHT_UNLOCK_SECOND_QUEUE_BOOL", "Unlock 2nd queue (2000 gems)", ""),
                ("JOURNEY_OF_LIGHT_UNLOCK_THIRD_QUEUE_BOOL", "Unlock 3rd queue (10000 gems)", ""),
                ("JOURNEY_OF_LIGHT_ASSEMBLE_CHESTS_BOOL", "Assemble chests", ""),
            ),
        ),
        (
            "Mercenary Event",
            (
                ("MERCENARY_EVENT_BOOL", "Mercenary Event", ""),
                ("MERCENARY_FLAG_INT", "Flag Selection", ""),
            ),
        ),
        (
            "Hero's Mission Event",
            (
                ("HERO_MISSION_EVENT_BOOL", "Hero's Mission Event", ""),
                ("HERO_MISSION_FLAG_INT", "Flag Selection", ""),
            ),
        ),
        (
            "Myriad Bazaar",
            (("MYRIAD_BAZAAR_EVENT_BOOL", "Myriad Bazaar", ""),),
        ),
        (
            "Tundra Truck Event",
            (
                ("TUNDRA_TRUCK_EVENT_BOOL", "Tundra Truck Event", ""),
                ("TUNDRA_TRUCK_USE_GEMS_BOOL", "Use gems for refresh", ""),
                ("TUNDRA_TRUCK_ACTIVATION_TIME_BOOL", "Use activation time", ""),
                ("TUNDRA_TRUCK_ACTIVATION_TIME_STRING", "Activation time", "TUNDRA_TRUCK_ACTIVATION_TIME_BOOL"),
                ("TUNDRA_TRUCK_SSR_BOOL", "Go only for SSR trucks", ""),
            ),
        ),
    ),
    "experts": (
        (
            "",
            (
                ("EXPERT_AGNES_INTEL_BOOL", "Claim Intel (Agnes)", ""),
                ("EXPERT_ROMULUS_TAG_BOOL", "Claim Loyalty Tag (Romulus)", ""),
                ("EXPERT_ROMULUS_TROOPS_BOOL", "Claim Troops (Romulus)", ""),
                ("EXPERT_ROMULUS_TROOPS_TYPE_STRING", "Troop Type", ""),
                ("EXPERT_SKILL_TRAINING_ENABLED_BOOL", "Enable Expert Skill Training", ""),
            ),
        ),
        (
            "Expert Skill Training Priorities",
            (("EXPERT_SKILL_TRAINING_PRIORITIES_STRING", "Expert Skill Training Priorities", ""),),
        ),
    ),
    "chief-orders": (
        (
            "",
            (
                ("BOOL_CHIEF_ORDER_CRUNCH_TIME", "Crunch Time (every 12h)", ""),
                ("BOOL_CHIEF_ORDER_RUSH_JOB", "Rush Job (every 24h)", ""),
                ("BOOL_CHIEF_ORDER_COMPREHENSIVE_CARE", "Comprehensive Care (every 12h)", ""),
                ("BOOL_CHIEF_ORDER_DOUBLE_TIME", "Double Time (every 12h)", ""),
                ("BOOL_CHIEF_ORDER_ADVANCED_TRAINING", "Advanced Training (every 12h)", ""),
                ("BOOL_CHIEF_ORDER_DAWN_ALLIANCE_COMMENDATION", "Dawn Alliance Commendation (every 12h)", ""),
                ("BOOL_CHIEF_ORDER_URGENT_MOBILISATION", "Urgent Mobilisation (every 8h, legacy)", ""),
                ("BOOL_CHIEF_ORDER_PRODUCTIVITY_DAY", "Productivity Day (every 12h, legacy)", ""),
            ),
        ),
    ),
    "city-shield": (
        (
            "",
            (
                ("CITY_SHIELD_DURATION_STRING", "Shield duration", ""),
                ("CITY_SHIELD_REAPPLY_MINUTES_INT", "Reapply minutes before expire", ""),
                ("CITY_SHIELD_PREFER_FREE_BOOL", "Prefer free rechargeable Protection Shield when charges remain", ""),
                ("CITY_SHIELD_BUY_WITH_GEMS_BOOL", "Buy with gems when backpack Owned is 0", ""),
            ),
        ),
        (
            "Maintain",
            (("CITY_SHIELD_MAINTAIN_BOOL", "Enable City Shield Maintain", ""),),
        ),
        (
            "Event",
            (
                ("CITY_SHIELD_EVENT_BOOL", "Enable City Shield Event (SvS)", ""),
                ("CITY_SHIELD_EVENT_START_DATETIME_STRING", "Event start (UTC)", "CITY_SHIELD_EVENT_BOOL"),
                ("CITY_SHIELD_EVENT_COOLDOWN_DAYS_INT", "Cooldown days", "CITY_SHIELD_EVENT_BOOL"),
            ),
        ),
    ),
    "heal-troops": (
        (
            "Scheduling",
            (
                ("HEAL_TROOPS_INTERVAL_MINUTES_INT", "Interval minutes after heal", ""),
                ("HEAL_TROOPS_IDLE_HOURS_INT", "Idle hours when nothing to heal", ""),
            ),
        ),
    ),
    "enlistment": (
        (
            "Scheduling",
            (
                ("ENLISTMENT_INTERVAL_MINUTES_INT", "Interval minutes after enlist", ""),
                ("ENLISTMENT_IDLE_HOURS_INT", "Idle hours when nobody to enlist", ""),
            ),
        ),
    ),
    "skip-tutorial": (),
}

_SELECTS: dict[str, list[str]] = {
    "ARENA_TASK_SERVER_POLICY_STRING": ["Never attack profile server", "Any server"],
    "ALLIANCE_AUTOJOIN_QUEUES_INT": ["1", "2", "3", "4", "5", "6"],
    "GATHER_ACTIVE_MARCH_QUEUE_INT": ["1", "2", "3", "4", "5", "6"],
    "EXPERT_ROMULUS_TROOPS_TYPE_STRING": ["Infantry", "Lancer", "Marksman"],
    "PET_SKILL_GATHERING_RESOURCE_STRING": ["MEAT", "WOOD", "COAL", "IRON"],
    "BEAST_HUNTING_MARCHES_INT": ["1", "2", "3", "4", "5", "6"],
    "RALLY_MARCHES_INT": ["1", "2", "3", "4", "5", "6"],
    "POLAR_TERROR_MARCHES_INT": ["1", "2", "3", "4", "5", "6"],
    "POLAR_TERROR_EXPERT_BONUS_LAYOUT_STRING": ["Not defined", "Exists", "Missing"],
    "CITY_SHIELD_DURATION_STRING": ["2h", "8h", "12h", "24h", "72h"],
    "GATHER_MEAT_LEVEL_INT": [str(level) for level in range(1, 10)],
    "GATHER_WOOD_LEVEL_INT": [str(level) for level in range(1, 10)],
    "GATHER_COAL_LEVEL_INT": [str(level) for level in range(1, 10)],
    "GATHER_IRON_LEVEL_INT": [str(level) for level in range(1, 10)],
    "GATHER_SPEED_BOOST_TYPE_STRING": ["8h (250 gems)", "24h (600 gems)"],
    "POLAR_TERROR_MODE_STRING": ["Limited (10)", "Special Rewards (10)", "Unlimited"],
    "RALLY_MODE_STRING": ["Limited (10)", "Limited (50)", "Unlimited"],
    "RALLY_TARGET_STRING": ["everything", "berserkCryptid", "caveLion", "snowApe"],
    "ARENA_TASK_ALLIANCE_POLICY_STRING": ["Any alliance", "Avoid profile alliance", "Never attack profile alliance"],
    "ARENA_TASK_SERVER_POLICY_STRING": ["Any server", "Avoid profile server", "Never attack profile server"],
    "ALLIANCE_CHAMPIONSHIP_POSITION_STRING": ["LEFT", "CENTER", "RIGHT"],
    "ALLIANCE_CHAMPIONSHIP_FLAG_STRING": ["No Flag", "1", "2", "3", "4", "5", "6", "7", "8"],
    "POLAR_TERROR_MARCH_1_FLAG_STRING": ["No Flag", "1", "2", "3", "4", "5", "6", "7", "8"],
    "POLAR_TERROR_MARCH_2_FLAG_STRING": ["No Flag", "1", "2", "3", "4", "5", "6", "7", "8"],
    "POLAR_TERROR_MARCH_3_FLAG_STRING": ["No Flag", "1", "2", "3", "4", "5", "6", "7", "8"],
    "POLAR_TERROR_MARCH_4_FLAG_STRING": ["No Flag", "1", "2", "3", "4", "5", "6", "7", "8"],
    "POLAR_TERROR_MARCH_5_FLAG_STRING": ["No Flag", "1", "2", "3", "4", "5", "6", "7", "8"],
    "POLAR_TERROR_MARCH_6_FLAG_STRING": ["No Flag", "1", "2", "3", "4", "5", "6", "7", "8"],
    "RALLY_MARCH_1_FLAG_STRING": ["No Flag", "1", "2", "3", "4", "5", "6", "7", "8"],
    "RALLY_MARCH_2_FLAG_STRING": ["No Flag", "1", "2", "3", "4", "5", "6", "7", "8"],
    "RALLY_MARCH_3_FLAG_STRING": ["No Flag", "1", "2", "3", "4", "5", "6", "7", "8"],
    "RALLY_MARCH_4_FLAG_STRING": ["No Flag", "1", "2", "3", "4", "5", "6", "7", "8"],
    "RALLY_MARCH_5_FLAG_STRING": ["No Flag", "1", "2", "3", "4", "5", "6", "7", "8"],
    "RALLY_MARCH_6_FLAG_STRING": ["No Flag", "1", "2", "3", "4", "5", "6", "7", "8"],
    "BEAR_TRAP_TIMER_1_PROTECTION_STRING": [
        "Off",
        "Block rally-starting tasks (Recommended)",
        "Pause all scheduled tasks",
    ],
    "BEAR_TRAP_TIMER_2_PROTECTION_STRING": [
        "Off",
        "Block rally-starting tasks (Recommended)",
        "Pause all scheduled tasks",
    ],
    "BEAR_TRAP_NUMBER_INT": ["1", "2"],
    "BEAR_TRAP_PARTICIPATION_TRIGGER_STRING": ["Timer only (Recommended)", "Timer + icon fallback"],
    "BEAR_TRAP_RALLY_FLAG_INT": ["1", "2", "3", "4", "5", "6", "7", "8"],
    "BEAR_TRAP_JOIN_FLAG_INT": ["1", "2", "3", "4", "5", "6", "7", "8"],
    "MERCENARY_FLAG_INT": ["1", "2", "3", "4", "5", "6", "7", "8"],
    "HERO_MISSION_FLAG_INT": ["1", "2", "3", "4", "5", "6", "7", "8"],
    "INTEL_BEASTS_FLAG_INT": ["1", "2", "3", "4", "5", "6", "7", "8"],
}

# Keys that exist in the database but are not drawn on a screenshot still
# belong on the same sidebar page as the rest of that task.
_PREFIXES: tuple[tuple[str, str], ...] = (
    ("ALLIANCE_CHAMPIONSHIP_", "alliance-championship"),
    ("ALLIANCE_SHOP_", "alliance-shop"),
    ("ALLIANCE_MOBILIZATION_", "alliance-mobilization"),
    ("ALLIANCE_", "alliance"),
    ("BEAR_TRAP_", "bear-trap"),
    ("BEAR_SQUADS_", "bear-trap"),
    ("BEAST_HUNTING_", "beast-hunting"),
    ("FISHING_", "fishing"),
    ("POLAR_TERROR_", "rally"),
    ("RALLY_", "rally"),
    ("CITY_SHIELD_", "city-shield"),
    ("CITY_", "city-upgrades"),
    ("HEAL_TROOPS_", "heal-troops"),
    ("ENLISTMENT_", "enlistment"),
    ("BAKERY_FARM_", "extra-city-events"),
    ("JOURNEY_OF_LIGHT_", "events"),
    ("SKIP_TUTORIAL_", "skip-tutorial"),
    ("GATHER_", "gather"),
    ("INTEL_", "intel"),
    ("PET_", "pets"),
    ("TRAIN_", "training"),
    ("RESEARCH_", "research"),
    ("EXPERT_", "experts"),
    ("TUNDRA_TRUCK_", "events"),
    ("TUNDRA_TREK_", "extra-city-events"),
    ("ARENA_", "extra-city-events"),
    ("DUMMY_", "dummy-task"),
    ("BOOL_CHIEF_ORDER_", "chief-orders"),
    ("DAILY_", "city-events"),
    ("MAIL_", "city-events"),
    ("LIFE_ESSENCE_", "city-events"),
    ("STOREHOUSE_", "extra-city-events"),
    ("VIP_", "extra-city-events"),
    ("WAR_ACADEMY_", "city-events"),
    ("TEST_HOOK_", "fishing"),
    ("TEST_GATHER_", "gather"),
    ("STAMINA_RESERVE_", "beast-hunting"),
    ("MOBILIZATION_REFRESH_", "alliance-mobilization"),
    ("HERO_MISSION_", "events"),
    ("JOURNEY_OF_LIGHT_", "events"),
    ("MERCENARY_", "events"),
    ("MYRIAD_", "events"),
)

_FIELD_META: dict[str, dict[str, Any]] = {}
_KEY_PAGE: dict[str, str] = {}
for _page_id, _sections in _LAYOUT.items():
    for _section, _fields in _sections:
        for _key, _label, _beside in _fields:
            _KEY_PAGE[_key] = _page_id
            _FIELD_META[_key] = {
                "label": _label,
                "section": _section,
                "beside": _beside,
                "options": list(_SELECTS.get(_key, [])),
            }
for _page_id, _toggle in _PAGE_TOGGLE.items():
    _KEY_PAGE.setdefault(_toggle, _page_id)


def account_page_for_key(key: str) -> str | None:
    upper = str(key or "").strip().upper()
    if not upper:
        return None
    found = _KEY_PAGE.get(upper)
    if found:
        return found
    for prefix, page_id in _PREFIXES:
        if upper.startswith(prefix):
            return page_id
    return None


def account_page_title(page_id: str) -> str | None:
    return _PAGE_TITLE.get(page_id)


def account_page_description(page_id: str) -> str:
    return _PAGE_DESC.get(page_id, "")


def account_page_toggle(page_id: str) -> str:
    return _PAGE_TOGGLE.get(page_id, "")


def account_page_sort(page_id: str) -> tuple[int, int | str]:
    order = _PAGE_INDEX.get(page_id)
    if order is None:
        return (1, page_id)
    return (0, order)


def account_field_meta(key: str) -> dict[str, Any] | None:
    return _FIELD_META.get(str(key or "").strip().upper())


def account_sections(page_id: str) -> tuple[tuple[str, tuple[tuple[str, str, str], ...]], ...]:
    return _LAYOUT.get(page_id, ())


def channel_name(channel: str | None) -> str:
    name = str(channel or "stable").strip().lower()
    return name if name in {"stable", "nightly", "nightly_dev"} else "stable"


def page_allowed(page_id: str, channel: str | None) -> bool:
    if page_id in _NIGHTLY_DEV_PAGES:
        return channel_name(channel) == "nightly_dev"
    return True


def key_allowed(key: str, channel: str | None) -> bool:
    upper = str(key or "").strip().upper()
    chosen = channel_name(channel)
    if upper in _STABLE_ONLY_KEYS:
        return chosen == "stable"
    if upper in _NIGHTLY_DEV_ONLY_KEYS or upper.startswith(("CITY_SHIELD_", "HEAL_TROOPS_", "ENLISTMENT_", "BAKERY_FARM_")):
        return chosen == "nightly_dev"
    if upper.startswith("BEAR_SQUADS_"):
        return chosen == "nightly_dev"
    if upper.startswith("BEAR_TRAP_") and upper in {
        "BEAR_TRAP_TAKE_TURNS_BOOL",
        "BEAR_TRAP_PRIORITY_SLOT_BOOL",
        "BEAR_TRAP_PRIORITY_LEAD_MINUTES_INT",
        "BEAR_TRAP_JOIN_PRIORITY_BOOL",
    }:
        return chosen == "nightly_dev"
    if upper.startswith("ALLIANCE_MOBILIZATION_") and upper in {
        "ALLIANCE_MOBILIZATION_EXPERT_SKILL_SPEEDUPS_BOOL",
        "ALLIANCE_MOBILIZATION_EXPERT_SIGILS_BOOL",
        "ALLIANCE_MOBILIZATION_BOOKS_OF_KNOWLEDGE_BOOL",
        "ALLIANCE_MOBILIZATION_PET_ADVANCEMENT_BOOL",
        "ALLIANCE_MOBILIZATION_ADVANCED_WILD_MARKS_BOOL",
    }:
        return chosen == "nightly_dev"
    if upper.startswith("MOBILIZATION_REFRESH_"):
        return chosen == "nightly_dev"
    return True


def account_header_title(page_id: str) -> str:
    return _HEADER_TITLES.get(page_id) or account_page_title(page_id) or page_id


def account_pages(channel: str | None = None, *, bulk: bool = False) -> list[dict[str, str]]:
    rows = []
    for page_id, title, description, toggle in _PAGES:
        if not page_allowed(page_id, channel):
            continue
        if bulk and page_id in _BULK_SKIP_PAGES:
            continue
        rows.append(
            {
                "id": page_id,
                "title": title,
                "description": description,
                "headerTitle": account_header_title(page_id),
                "toggle": toggle,
            }
        )
    return rows


_OPTION_LABELS = {
    "everything": "Everything",
    "berserkCryptid": "Berserk Cryptid",
    "caveLion": "Cave Lion",
    "snowApe": "Snow Ape",
}


def account_option_label(value: str) -> str:
    return _OPTION_LABELS.get(str(value), str(value))


def _card(
    title: str,
    tone: str,
    *,
    sections: tuple[str, ...] = ("",),
    description: str = "",
    header_toggle: str = "",
    layout: str = "",
    pair: str = "",
    nightly_dev_only: bool = False,
) -> dict[str, object]:
    return {
        "title": title,
        "tone": tone,
        "sections": list(sections),
        "description": description,
        "headerToggle": header_toggle,
        "layout": layout,
        "pair": pair,
        "nightlyDevOnly": nightly_dev_only,
    }


# Card headers follow the Nightly Dev panel colors. Shared pages keep the same
# colors on Stable and Nightly when those builds use the same header.
_CARDS: dict[str, tuple[dict[str, object], ...]] = {
    "dummy-task": (_card("Enable Dummy Task", "blue", header_toggle="page", description="This task will run infinitely until it finds 'go.png' image. Checks every 5 seconds. Reschedules for 60 mins if found."),),
    "city-upgrades": (_card("City Upgrades", "yellow", description="Configure automated building upgrades safely."),),
    "city-shield": (
        _card("City Shield", "yellow", description="Opens City Bonus, Wars, reads the active Shield timer, and uses a duration from inventory or optional gem buy when Owned is 0."),
        _card("Enable City Shield Maintain", "teal", sections=("Maintain",), header_toggle="CITY_SHIELD_MAINTAIN_BOOL"),
        _card("Enable City Shield Event (SvS)", "blue", sections=("Event",), header_toggle="CITY_SHIELD_EVENT_BOOL"),
    ),
    "city-events": (_card("City Events & Missions", "yellow", description="Configure automated tasks for internal city events."),),
    "extra-city-events": (_card("Extra City Events", "yellow", sections=("Arena", "Other Tasks"), layout="tabs"),),
    "rally": (_card("Rally", "red", sections=("Polar Terror", "Manual Rally Join"), layout="tabs"),),
    "shops": (
        _card("Nomadic Merchant", "yellow", sections=("Nomadic Merchant",), description="Configure purchases from the Nomadic Merchant shop"),
        _card("Enable Bank", "green", sections=("Bank",), description="Configure automatic bank transactions"),
        _card("Mystery Shop", "plain", sections=("Mystery Shop",), description="Configure automatic purchases from Mystery Shop"),
        _card("Labyrinth Shop", "plain", sections=("Labyrinth Shop",), description="Spends Glowstones once a week, in this order: 1 Mithril, 3 Refined Fire Crystals, 5 Mythic General Hero Shards (9,500 in total)"),
    ),
    "gather": (_card("Activate Gathering", "green", sections=("", "March Settings", "Boosts"), description="Send marches for selected resources, level targets, and gathering options.", header_toggle="page", layout="gather"),),
    "intel": (
        _card("Enable Intel Runs", "teal", sections=(), description="Choose the intel types to process and optional rally flag behavior.", header_toggle="page"),
        _card("Intel Categories", "blue", sections=("Intel Categories",), pair="intel-cards"),
        _card("Processing", "green", sections=("Processing",), pair="intel-cards"),
    ),
    "alliance": (_card("Alliance Workbench", "orange", sections=("Daily Claims", "Rally AutoJoin", "Troop Source"), description="Manage daily alliance collection, autojoin behavior, and help requests.", layout="subsections"),),
    "alliance-championship": (_card("Enable Alliance Championship", "purple", description="Configure Alliance Championship deployment position and troop composition.", header_toggle="page"),),
    "alliance-shop": (
        _card("Alliance Shop Automation", "yellow", sections=(), description="Configure automatic purchasing from the alliance shop"),
        _card("Configuration", "purple", sections=("Configuration",), description="Configure minimum coin thresholds and purchase percentage"),
        _card("Purchase Priorities", "blue", sections=("Purchase Priorities",), description="Drag items to reorder purchase priority. Higher items are bought first."),
    ),
    "alliance-mobilization": (
        _card("Enable Alliance Mobilization", "green", sections=(), description="Automatically participate in alliance mobilization events", header_toggle="page"),
        _card("Mission Types", "blue", sections=("Mission Types",), description="Select which mission types to automatically complete"),
        _card("Configuration", "red", sections=("Configuration",)),
        _card("Refresh Alliance Tasks (R4/R5)", "green", sections=("Refresh Alliance Tasks (R4/R5)",), header_toggle="MOBILIZATION_REFRESH_SHARED_BOOL", description="Select the shared tasks to refresh away for the whole alliance. Works without Enable Alliance Mobilization, uses no attempts, and never accepts a task."),
    ),
    "bear-trap": (
        _card("Bear Trap Timers & Protection", "yellow", sections=("Bear Trap Timers & Protection",), description="Set each Bear Trap's UTC start time once; the bot repeats it every 48 hours. The shared lead time starts both preparation and task protection, even when participation automation is off.", layout="bear-timers"),
        _card("Enable Bear Trap automation", "yellow", sections=("Automation",), header_toggle="BEAR_TRAP_EVENT_BOOL", layout="pair-fields"),
        _card("Preparation", "blue", sections=("Preparation",), pair="bear-actions"),
        _card("Rally Behavior", "red", sections=("Rally Behavior",), pair="bear-actions"),
        _card("Build the squads for this account", "blue", sections=("Build the squads for this account",), header_toggle="BEAR_SQUADS_ENABLED_BOOL", nightly_dev_only=True),
    ),
    "beast-hunting": (_card("Enable Beast Hunting", "red", description="Automatically hunts beasts on the world map using available stamina and march queues.", header_toggle="page"),),
    "fishing": (
        _card("Fishing Minigame Control", "teal", sections=("Fishing Minigame",), description="Uses available ordinary bait. Dodges on descent and seeks a full haul on return."),
        _card("Test Hook Loop", "blue", sections=("Test Hook Loop",), description="Captures every frame from the emulator and searches for the fishing hook template."),
    ),
    "training": (
        _card("Enable Training", "green", sections=(), description="Automates training of troops for your city"),
        _card("Troop Selection", "blue", sections=("Troop Selection",)),
    ),
    "heal-troops": (
        _card("Enable Heal Troops", "green", sections=(), description="Opens the Infirmary from Research Center centering and heals wounded troops. Uses the free-speedup path only."),
        _card("Scheduling", "blue", sections=("Scheduling",)),
    ),
    "enlistment": (
        _card("Enable Enlistment", "green", sections=(), description="Opens the Enlistment Office from Research Center centering and enlists available survivors."),
        _card("Scheduling", "blue", sections=("Scheduling",)),
    ),
    "research": (_card("Enable Research", "green", description="Automates research technology in your city"),),
    "pets": (
        _card("Pet Automation", "orange", sections=("Pet Automation",), description="Configure automatic pet skill activation and management"),
        _card("Skill Configuration", "blue", sections=("Skill Configuration",), description="Select which pet skills to activate automatically"),
    ),
    "events": (
        _card("Myriad Bazaar", "green", sections=("Myriad Bazaar",), header_toggle="MYRIAD_BAZAAR_EVENT_BOOL", description="Automatically collect daily free rewards from Myriad Bazaar"),
        _card("Journey of Light", "yellow", sections=("Journey of Light",), header_toggle="JOURNEY_OF_LIGHT_BOOL", description="Dispatch expeditions, read queue timers, and optionally unlock paid queues or assemble treasures"),
        _card("Mercenary Event", "purple", sections=("Mercenary Event",), header_toggle="MERCENARY_EVENT_BOOL", description="Automatically hunt mercenaries"),
        _card("Hero's Mission Event", "red", sections=("Hero's Mission Event",), header_toggle="HERO_MISSION_EVENT_BOOL", description="Call rallies on reapers to get season hero shards"),
        _card("Tundra Truck Event", "blue", sections=("Tundra Truck Event",), header_toggle="TUNDRA_TRUCK_EVENT_BOOL", description="Automates truck refreshes and selections"),
    ),
    "experts": (
        _card("Expert Automation", "teal", sections=("",), description="Automates expert skill management and hero class assignments"),
        _card("Expert Skill Training Priorities", "purple", sections=("Expert Skill Training Priorities",), description="Drag to reorder skill training priorities"),
    ),
    "chief-orders": (_card("Chief Orders", "yellow", description="Configure which chief orders to automatically complete."),),
    "skip-tutorial": (_card("Skip Tutorial Settings", "yellow", description="This task will attempt to skip the initial tutorial. Use with caution on new accounts."),),
}


def account_cards(page_id: str, channel: str | None = None) -> list[dict[str, object]]:
    rows = []
    for card in _CARDS.get(page_id, ()):
        if card.get("nightlyDevOnly") and channel_name(channel) != "nightly_dev":
            continue
        rows.append(dict(card))
    if rows:
        return rows
    return [_card(account_page_title(page_id) or page_id, "yellow", description=account_page_description(page_id))]
