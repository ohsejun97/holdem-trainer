"""시작 패 169가지를 강한 순서로 늘어놓은 표.

scripts/build_preflop_table.py가 만든 파일이므로 직접 고치지 않는다.
"""

PREFLOP_ORDER = """
AA KK QQ JJ TT 99 AKs AQs AKo AJs 88 KQs ATs
AQo KJs AJo 77 KTs A9s KQo QJs ATo A8s KJo QTs A7s
K9s 66 A5s KTo JTs QJo A9o A6s A4s Q9s K8s A3s A8o
55 QTo K7s J9s A7o K9o A2s Q8s JTo K6s T9s K5s A6o
Q9o A5o J8s Q7s A4o K4s T8s K8o J9o A3o K3s 44 98s
Q6s K7o J7s T9o Q5s K2s Q8o T7s A2o Q4s K6o 97s J6s
J8o 33 87s Q3s K5o T8o J5s Q7o Q2s T6s K4o 96s J4s
86s 98o 76s Q6o K3o J3s 22 T7o J7o T5s K2o Q5o 95s
J2s T4s 85s 97o 75s 65s Q4o 87o T3s J6o 54s Q3o T2s
T6o 94s J5o 64s Q2o 84s 74s 96o 93s J4o 86o 76o 53s
92s J3o T5o 83s 63s J2o 43s 73s T4o 95o 82s 75o 85o
65o T3o 52s T2o 94o 54o 62s 42s 72s 64o 93o 84o 74o
32s 92o 53o 63o 83o 73o 43o 82o 52o 42o 72o 62o 32o
""".split()  # noqa: SIM905
