# Group Contribution Statement (draft)

| Member | Responsibilities | Main files | Can explain in the Q&A |
| --- | --- | --- | --- |
| Ryu Sung Ouk | Designed the growth formula and tier table, checked them against real muscle-gain and strength data, wrote the stat engine and its tests. | `goup/data.py`, `goup/engine.py`, `tests/test_engine.py` | Why growth slows near 100; effective sets; weekly-set and recovery factors; promotion tests and early promotion; decay floor; the replay design. |
| Son Siwoo | Designed the data model and JSON storage with safe writes and error handling, CSV export, ranking rules, demo data. | `goup/models.py`, `goup/storage.py`, `goup/leaderboard.py`, `goup/seed.py`, storage tests | Dataclasses and `to_dict/from_dict`; atomic save with `os.replace`; what happens to a corrupted file; validation errors; ranking eligibility. |
| Alduhaim Aseel | Built every screen with Flask and Jinja templates, the workout set table and rest timer, matplotlib charts, web tests, screenshots and the demo video. | `goup/web.py`, `goup/charts.py`, `goup/templates/`, `goup/static/style.css`, web tests | Post/Redirect/Get; how a checked set reaches the engine; how charts are returned as PNG; the workout flow. |

All members: problem definition, Figma prototype, report, slides and presentation.
