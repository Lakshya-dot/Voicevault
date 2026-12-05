"""Unit and Streamlit AppTest integration tests for VoiceVault."""
import os
import tempfile
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import ask
import batch_transcribe
import db
import env_loader
import extract
import load_samples


class VoiceVaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig_db = db.DB_PATH
        db.DB_PATH = os.path.join(self.tmp.name, "test_voicevault.db")
        db.init()

    def tearDown(self):
        db.DB_PATH = self.orig_db
        self.tmp.cleanup()

    def test_load_five_example_meetings_and_summary(self):
        mids = load_samples.load_demo_meetings(with_bundled_notes=True)
        self.assertEqual(len(mids), 5)

        summary = db.get_dashboard_summary()
        self.assertEqual(summary["meetings"], 5)
        self.assertEqual(summary["segments"], 35)
        self.assertEqual(summary["speakers"], 4)
        self.assertGreaterEqual(summary["decisions"], 7)
        self.assertGreaterEqual(summary["tasks"], 10)
        self.assertGreaterEqual(summary["questions"], 4)

        all_items = db.get_all_items()
        open_task = next(i for i in all_items if i["kind"] == "task" and i["status"] == "open")
        db.set_item_status(open_task["id"], "done")
        db.set_item_priority(open_task["id"], "high")
        updated = next(i for i in db.get_all_items() if i["id"] == open_task["id"])
        self.assertEqual(updated["status"], "done")
        self.assertEqual(updated["priority"], "high")

    def test_manual_item_glossary_and_normalization(self):
        mids = load_samples.load_demo_meetings(with_bundled_notes=True)
        mid = mids[0]
        item_id = db.add_manual_item(mid, "task", "Send security report", "Ananya", "Monday", "high")
        created = next(i for i in db.get_items(mid) if i["id"] == item_id)
        self.assertEqual(created["priority"], "high")
        self.assertEqual(created["owner"], "Ananya")

        changed = db.normalize_transcripts_with_glossary()
        self.assertGreaterEqual(changed, 5)
        pg_hits = db.search_segments("PostgreSQL")
        self.assertGreaterEqual(len(pg_hits), 4)
        upi_hits = db.search_segments("UPI")
        self.assertGreaterEqual(len(upi_hits), 2)

    def test_search_and_speaker_stats(self):
        load_samples.load_demo_meetings(with_bundled_notes=True)
        hits = db.search_segments("postgres")
        self.assertGreaterEqual(len(hits), 3)
        ravi_hits = db.search_segments("login", speaker="Ravi")
        self.assertTrue(all(h["speaker"] == "Ravi" for h in ravi_hits))
        stats = db.get_speaker_stats()
        self.assertEqual({s["speaker"] for s in stats}, {"Ravi", "Priya", "Ananya", "Kabir"})

    def test_ask_strips_hallucinated_citations_and_local_mode(self):
        load_samples.load_demo_meetings(with_bundled_notes=True)
        segs = db.get_segments()
        real_id = segs[0]["id"]
        fake_id = 999999

        with patch("llm.call_llm", return_value=f"We decided PostgreSQL [S{real_id}][S{fake_id}]."):
            res = ask.answer("What did we decide?")

        self.assertEqual([c["id"] for c in res["citations"]], [real_id])
        self.assertEqual(res["removed"], [fake_id])
        self.assertIn(f"[S{real_id}]", res["answer"])
        self.assertNotIn(f"[S{fake_id}]", res["answer"])

        with patch("llm.get_config_status", return_value={"provider": "gemini", "model": "x", "configured": False}):
            local_res = ask.answer_smart("Why did we switch to PostgreSQL and what about UPI checkout?")
        self.assertEqual(local_res["mode"], "local")
        self.assertTrue(len(local_res["citations"]) >= 1)

    def test_extract_meeting_validates_segment_ids(self):
        mids = load_samples.load_demo_meetings(with_bundled_notes=False)
        mid = mids[0]
        segs = db.get_segments(mid)
        valid_sid = segs[0]["id"]
        payload = (
            '{"decisions":[{"text":"Use MongoDB","segments":['
            + str(valid_sid)
            + ',999999]}],"tasks":[{"text":"Setup DB","owner":"Priya","deadline":"Wednesday","segments":['
            + str(valid_sid)
            + ']}],"open_questions":[]}'
        )
        with patch("llm.call_llm", return_value=payload):
            count = extract.extract_meeting(mid)

        self.assertEqual(count, 2)
        items = db.get_items(mid)
        self.assertEqual(items[0]["seg_ids"], [valid_sid])

    def test_batch_transcribe_build_config_filters_non_alpha_bias(self):
        cfg, skipped = batch_transcribe.build_config(
            lang="en-IN", speakers=2, denoise=True, bias="MongoDB,PostgreSQL,foo-bar,123"
        )
        self.assertTrue(cfg["with_diarization"])
        self.assertEqual(cfg["num_speakers"], 2)
        self.assertTrue(cfg["with_denoise"])
        self.assertEqual(cfg["bias_list"], ["MongoDB", "PostgreSQL"])
        self.assertEqual(skipped, ["foo-bar", "123"])

    def test_env_loader_fallback_without_python_dotenv(self):
        env_path = os.path.join(self.tmp.name, ".env")
        with open(env_path, "w", encoding="utf-8") as fh:
            fh.write("# comment\nVV_TEST_KEY='hello_world'\n")
        os.environ.pop("VV_TEST_KEY", None)
        try:
            with patch.object(env_loader, "_dotenv_load", None):
                loaded = env_loader.load_dotenv(env_path)
            self.assertTrue(loaded)
            self.assertEqual(os.environ.get("VV_TEST_KEY"), "hello_world")
        finally:
            os.environ.pop("VV_TEST_KEY", None)

    def test_keywords_minutes_and_weekly_digest(self):
        mids = load_samples.load_demo_meetings(with_bundled_notes=True)
        keywords = db.get_top_keywords()
        terms = [k["term"].lower() for k in keywords]
        self.assertTrue(any("mongo" in t or "postgres" in t or "login" in t for t in terms))
        self.assertNotIn("pannalam", terms)

        with patch("llm.get_config_status", return_value={"provider": "gemini", "model": "x", "configured": False}):
            summary = extract.summarize_meeting(mids[0])
        self.assertTrue(len(summary) > 10)

        mom = extract.build_shareable_minutes(mids[0])
        self.assertIn("## Executive Summary", mom)
        self.assertIn("## Decisions", mom)

        digest = extract.build_weekly_digest()
        self.assertIn("# VoiceVault Executive Digest", digest)
        self.assertIn("Meetings Covered:** 5", digest)


class StreamlitAppTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig_db = db.DB_PATH
        db.DB_PATH = os.path.join(self.tmp.name, "test_app.db")
        db.init()

    def tearDown(self):
        db.DB_PATH = self.orig_db
        os.environ.pop("VV_NO_AUTOSEED", None)
        self.tmp.cleanup()

    def test_dashboard_autoseeds_and_interactions(self):
        app_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")
        os.environ.pop("VV_NO_AUTOSEED", None)
        at = AppTest.from_file(app_path, default_timeout=20)
        at.run()
        self.assertFalse(at.exception, f"Auto-seed dashboard exception: {at.exception}")
        self.assertEqual(len(at.tabs), 5)
        self.assertEqual(db.get_dashboard_summary()["meetings"], 5)

        search_box = next(t for t in at.text_input if t.key == "overview_search")
        search_box.input("razor").run()
        self.assertFalse(at.exception, f"Search exception: {at.exception}")

        with patch("llm.get_config_status", return_value={"provider": "gemini", "model": "x", "configured": False}):
            starter = next(b for b in at.button if b.key == "starter_0")
            starter.click().run()
        self.assertFalse(at.exception, f"Ask starter exception: {at.exception}")
        self.assertTrue(len(at.session_state["result"]["citations"]) >= 1)

        done_btn = next(b for b in at.button if b.key and b.key.startswith("kb_done_"))
        done_btn.click().run()
        self.assertFalse(at.exception, f"Kanban Mark Done exception: {at.exception}")

        norm_btn = next(b for b in at.button if b.key == "norm_btn")
        norm_btn.click().run()
        self.assertFalse(at.exception, f"Glossary normalize exception: {at.exception}")

        sum_btn = next(b for b in at.button if b.key and b.key.startswith("sum_"))
        sum_btn.click().run()
        self.assertFalse(at.exception, f"Generate Brief exception: {at.exception}")

    def test_empty_state_when_autoseed_disabled(self):
        os.environ["VV_NO_AUTOSEED"] = "1"
        app_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")
        at = AppTest.from_file(app_path, default_timeout=15)
        at.run()
        self.assertFalse(at.exception, f"Empty state exception: {at.exception}")
        load_btn = next(b for b in at.button if "Load 5 Example Meetings" in b.label)
        load_btn.click().run()
        self.assertFalse(at.exception, f"Load 5 Example Meetings exception: {at.exception}")
        self.assertEqual(db.get_dashboard_summary()["meetings"], 5)


if __name__ == "__main__":
    unittest.main()
