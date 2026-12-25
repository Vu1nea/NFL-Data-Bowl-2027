OL_DRILL_CATEGORIES = {
    'Passing Drills': [
        'PASS_RUSH_DROP',
        'SCREEN_DRILL',
        'FIVE_YARD_WAVE_DRILL_SLIDE_AND_SHUFFLE',
        'PASS_PRO_MIRROR_DRILL',
    ],
    'Running Drills': [
        'OL_PULL_DRILL_FOLD_BLOCK_RIGHT',
        'OL_PULL_DRILL_DEEP_SHORT_PULL_LEFT',
        'OL_PULL_DRILL_LONG_PULL_RIGHT',
    ],
    'General Athleticism': [
        'FORTY_YARD_DASH',
        'THREE_CONE_DRILL',
        'SHORT_SHUTTLE',
    ],
}
OL_DRILLS = [drill for drills in OL_DRILL_CATEGORIES.values() for drill in drills]

for i in OL_DRILLS:
    print(i)
