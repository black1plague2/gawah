"""Offline production contract checks for the narrated edit."""
import importlib.util
import sys
from pathlib import Path

import pytest

pytest.importorskip("PIL")
sys.path.insert(0, str(Path(__file__).parent))
from styles import edit_plan, caption_chunks, safe_regions


def test_main_edit_preserves_story_and_hard_runtime_limit():
    plan = edit_plan("main")
    assert plan[0]["start"] == 0
    assert plan[-1]["end"] == 112
    assert [b["id"] for b in plan] == [
        "intro", "live_intro", "live", "confirm", "witness", "review",
        "ask", "tamper", "noise", "architecture", "tagline",
    ]
    assert all(a["end"] == b["start"] for a, b in zip(plan, plan[1:]))


@pytest.mark.parametrize("cut,duration", [("main",112),("backup",112),("short",60),("teaser",25)])
def test_each_delivery_has_a_bounded_contiguous_edit(cut, duration):
    plan=edit_plan(cut)
    assert plan[-1]["end"]==duration
    assert all(a["end"]==b["start"] for a,b in zip(plan,plan[1:]))


@pytest.mark.parametrize("size",[(1920,1080),(1080,1920)])
def test_product_evidence_never_shares_the_caption_region(size):
    regions=safe_regions(*size)
    assert regions["evidence"][3] < regions["captions"][1]
    assert regions["captions"][3] < size[1]


def test_caption_chunks_keep_two_seconds_for_each_line():
    chunks=caption_chunks("A supervisor checks the independent dial reading and seals a decision while the original production record remains intact.",10,18,max_chars=35)
    assert all(c["end"]-c["start"]>=2 for c in chunks)
    assert " ".join(c["text"] for c in chunks).endswith("remains intact.")
