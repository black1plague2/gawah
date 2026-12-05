"""The sample day shared by ops/tools/demo_seed.py and the /demo "Fill a sample shift" button.

Plain data only, so the ops tool can import it without starting the server. Batches 1-8 on the oven line leave
9-13 to the seed rows and 14-17 to the spoken demo lines and samples."""

# station, batch, machine, temperature, rejects
OVEN_NORMAL = [(1, "Oven 2", 180, 3), (2, "Oven 1", 175, 0), (3, "Oven 2", 183, 1),
               (4, "Oven 1", 178, 2), (5, "Oven 2", 186, 4), (6, "Oven 1", 172, 1)]
OVEN_TEMP_HIGH = (7, "Oven 1", 197, 2)     # above the 190 limit
OVEN_REJECTS_HIGH = (8, "Oven 2", 181, 8)  # above the limit of 5
MOULDING = [(31, "Machine 1", 215, 3), (32, "Machine 2", 224, 5), (33, "Machine 3", 208, 2)]

# station, machine, minutes, reason_code
DOWNTIME = [("oven-line", "Oven 1", 25, "mould_change"), ("oven-line", "Oven 2", 40, "breakdown"),
            ("oven-line", "Oven 1", 15, "cleaning"),
            ("moulding-line", "Machine 2", 30, "no_material"), ("moulding-line", "Machine 3", 20, "power_cut")]

# What the operator would have said, as the samples write it (Roman Hindi), keyed by (station, batch).
LINES = {
    ("oven-line", 1): "Batch ek, oven do, ek sau assi degree, teen reject",
    ("oven-line", 2): "Batch do, oven ek, ek sau pachattar degree, zero reject",
    ("oven-line", 3): "Batch teen, oven do, ek sau taraasi degree, ek reject",
    ("oven-line", 4): "Batch chaar, oven ek, ek sau athattar degree, do reject",
    ("oven-line", 5): "Batch paanch, oven do, ek sau chhiyaasi degree, chaar reject",
    ("oven-line", 6): "Batch chhe, oven ek, ek sau bahattar degree, ek reject",
    ("oven-line", 7): "Batch saat, oven ek, ek sau satanave degree, do reject",
    ("oven-line", 8): "Batch aath, oven do, ek sau ikyaasi degree, aath reject",
    ("moulding-line", 31): "Batch ikatees, machine ek, do sau pandrah degree, teen reject",
    ("moulding-line", 32): "Batch battees, machine do, do sau chaubees degree, paanch reject",
    ("moulding-line", 33): "Batch taintees, machine teen, do sau aath degree, do reject",
}
DOWNTIME_LINES = {
    ("Oven 1", "mould_change"): "Oven ek, pachchees minute, mould change",
    ("Oven 2", "breakdown"): "Oven do, chaalees minute, breakdown",
    ("Oven 1", "cleaning"): "Oven ek, pandrah minute, safai",
    ("Machine 2", "no_material"): "Machine do, tees minute, maal nahi tha",
    ("Machine 3", "power_cut"): "Machine teen, bees minute, bijli gayi",
}

ROW_COUNT = len(OVEN_NORMAL) + 2 + len(MOULDING)
MIN_REAL_ROWS = 8  # a log with this many non-seed records today already tells a story: never pad it


def rows():
    """(station_id, fields) for every sample production record, in the order they would be logged."""
    out = []
    for batch, machine, temp, rej in OVEN_NORMAL + [OVEN_TEMP_HIGH, OVEN_REJECTS_HIGH]:
        out.append(("oven-line", batch, machine, temp, rej))
    for batch, machine, temp, rej in MOULDING:
        out.append(("moulding-line", batch, machine, temp, rej))
    return [(station, dict(batch_no=batch, machine=machine, temperature_c=temp, rejects=rej,
                           transcript=LINES[(station, batch)], source="typed", audio_url=None))
            for station, batch, machine, temp, rej in out]


def downtime():
    """(station_id, fields) for every sample downtime entry."""
    return [(station, dict(station_id=station, machine=machine, minutes=minutes, reason_code=reason,
                           transcript=DOWNTIME_LINES[(machine, reason)], source="typed"))
            for station, machine, minutes, reason in DOWNTIME]
