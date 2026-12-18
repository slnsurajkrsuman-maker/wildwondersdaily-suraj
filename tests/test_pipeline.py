"""Unit and FFmpeg rendering integration tests for @WildWondersDaily_Suraj automation."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import audience_timing_optimizer as opt_mod  # noqa: E402
import check_channel_alarm as alarm_mod  # noqa: E402
import cleanup_published_storage as cleanup_mod
import script_enhancer as se_mod
import youtube_growth_optimizer as ygo_mod  # noqa: E402
import cloud_run_next as runner_mod  # noqa: E402
import generate_long as long_gen  # noqa: E402
import generate_short as short_gen  # noqa: E402
import performance_gate as gate_mod  # noqa: E402
import upload_youtube as uploader_mod  # noqa: E402


def _probe_streams(video_path: Path) -> dict[str, object]:
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(video_path)], text=True)
    streams = json.loads(out).get("streams", [])
    vs = next(s for s in streams if s["codec_type"] == "video")
    aus = next(s for s in streams if s["codec_type"] == "audio")
    return {"width": int(vs["width"]), "height": int(vs["height"]), "video_codec": vs["codec_name"], "audio_codec": aus["codec_name"]}


class TestTopicBanksAndDuplicatePrevention(unittest.TestCase):
    def test_cloud_and_long_topic_banks_valid(self) -> None:
        shorts = json.loads((PROJECT_ROOT / "cloud_topics_bank.json").read_text(encoding="utf-8"))
        longs = json.loads((PROJECT_ROOT / "long_topics_bank.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(shorts), 12)
        self.assertGreaterEqual(len(longs), 4)
        scenes_dir = PROJECT_ROOT / "shared_assets" / "wildwonders_scenes"
        seen_ids, seen_titles = set(), set()
        for item in shorts:
            self.assertNotIn(item["id"], seen_ids)
            self.assertNotIn(item["yt_title"], seen_titles)
            seen_ids.add(item["id"])
            seen_titles.add(item["yt_title"])
            self.assertEqual(item["category_id"], "15")
            self.assertLessEqual(len(item["yt_title"]), 100)
            self.assertEqual(set(item["beats"].keys()), {"hook", "setup", "escalate", "panic", "twist", "cta"})
            for img in item.get("p1_imgs", []) + item.get("p2_imgs", []):
                self.assertTrue((scenes_dir / img).is_file(), f"Missing {img}")
        for item in longs:
            self.assertNotIn(item["id"], seen_ids)
            self.assertNotIn(item["yt_title"], seen_titles)
            seen_ids.add(item["id"])
            seen_titles.add(item["yt_title"])
            self.assertEqual(item["category_id"], "15")
            self.assertLessEqual(len(item["yt_title"]), 100)
            self.assertGreaterEqual(len(item["segments"]), 5)
            self.assertIn("{CHAPTERS}", item["yt_description"])
            self.assertTrue((scenes_dir / item["thumbnail_img"]).is_file())
            for seg in item["segments"]:
                self.assertTrue((scenes_dir / seg["img"]).is_file(), f"Missing {seg['img']}")

    def test_select_next_topic_skips_done_and_registry(self) -> None:
        bank = [{"id": "t1", "yt_title": "A"}, {"id": "t2", "yt_title": "B"}, {"id": "t3", "yt_title": "C"}]
        self.assertEqual(runner_mod.select_next_topic(bank, ["t1"], {"records": [{"topic_id": "t2", "yt_title": "B"}]})["id"], "t3")


class TestGateMonitorAndOptimizer(unittest.TestCase):
    def test_gate_and_optimizer(self) -> None:
        self.assertTrue(gate_mod.evaluate_slot(slot=1, force=False)[0])
        self.assertTrue(gate_mod.evaluate_slot(slot=2, force=False)[0])
        self.assertFalse(gate_mod.evaluate_slot(slot=3, force=False)[0])
        self.assertTrue(gate_mod.evaluate_slot(slot=3, force=True)[0])
        rows = [
            {"utc_hour": 14, "views": 600, "engagement_pct": 8.0},
            {"utc_hour": 16, "views": 700, "engagement_pct": 6.0},
            {"utc_hour": 18, "views": 550, "engagement_pct": 7.0},
            {"utc_hour": 23, "views": 90, "engagement_pct": 2.0},
            {"utc_hour": 1, "views": 70, "engagement_pct": 1.0},
        ]
        self.assertEqual(opt_mod.choose_best_profile(rows, current_profile="us_americas_peak")[0], "global_wildlife")
        q = alarm_mod.inspect_local_queues()
        self.assertGreaterEqual(q["shorts_remaining"], 12)
        self.assertGreaterEqual(q["longs_remaining"], 4)
        with tempfile.TemporaryDirectory() as empty_dir:
            self.assertFalse(cleanup_mod._is_eligible_pc_folder("2026-12-18_wwd_x", empty_dir, set(), set())[0])


class TestShortLongAndUploader(unittest.TestCase):
    def test_render_short_and_long_offline(self) -> None:
        short_cfg = json.loads((PROJECT_ROOT / "cloud_topics_bank.json").read_text(encoding="utf-8"))[0]
        long_cfg = json.loads((PROJECT_ROOT / "long_topics_bank.json").read_text(encoding="utf-8"))[0]
        long_cfg["segments"] = long_cfg["segments"][:2]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            sc, lc = tmp_dir / "short.json", tmp_dir / "long.json"
            sc.write_text(json.dumps(short_cfg), encoding="utf-8")
            lc.write_text(json.dumps(long_cfg), encoding="utf-8")
            s_mp4, _ = asyncio.run(short_gen.run_pipeline(str(sc), str(tmp_dir / "s_out"), offline=True))
            l_mp4, l_thumb, _ = asyncio.run(long_gen.run_pipeline(str(lc), str(tmp_dir / "l_out"), offline=True))
            self.assertEqual((_probe_streams(Path(s_mp4))["width"], _probe_streams(Path(s_mp4))["height"]), (1080, 1920))
            self.assertTrue((tmp_dir / "s_out" / "thumbnail.jpg").is_file())
            self.assertEqual((_probe_streams(Path(l_mp4))["width"], _probe_streams(Path(l_mp4))["height"]), (1920, 1080))
            self.assertTrue(os.path.isfile(l_thumb))

    def test_script_enhancer_and_growth_optimizer_mock(self) -> None:
        raw_short = json.loads((PROJECT_ROOT / "cloud_topics_bank.json").read_text(encoding="utf-8"))[0]
        raw_short["seed"] = 2
        enriched = se_mod.enhance_short_config(raw_short)
        self.assertIn("wild", enriched["beats"]["hook"]["text"].lower())
        self.assertIn("?", enriched["beats"]["cta"]["text"])
        self.assertEqual(enriched["template_id"], 2)

        new_t = ygo_mod.generate_curiosity_title("Ibex Climbs Cliffs #shorts", ["Ibex Climbs Cliffs #shorts"], lang="en", is_short=True)
        self.assertNotEqual(new_t, "Ibex Climbs Cliffs #shorts")
        self.assertLessEqual(len(new_t), 95)

    def test_upload_video_mock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vf = Path(tmp) / "v.mp4"
            vf.write_bytes(b"mp4")
            req = MagicMock()
            req.next_chunk.return_value = (None, {"id": "wwd_1", "status": {"uploadStatus": "uploaded", "privacyStatus": "private"}})
            yt = MagicMock()
            yt.videos.return_value.insert.return_value = req
            self.assertEqual(uploader_mod.upload_video(str(vf), "Title", "Desc", "private", MagicMock(), youtube_service=yt)["video_id"], "wwd_1")


if __name__ == "__main__":
    unittest.main()
