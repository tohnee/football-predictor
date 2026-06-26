#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for the multi-agent world cup predictor (Fusion v3.0)."""

import sys
import shutil
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import worldcup_predictor as wp

TEST_DIR = Path(__file__).parent
TMP_DIR = TEST_DIR / "tmp"


class TestDataConsistency(unittest.TestCase):
    def test_group_standings_consistency(self):
        """Every group must have equal total goals for and against."""
        errors = wp.validate_group_standings()
        self.assertEqual(errors, [], f"数据不一致: {errors}")

    def test_points_match_results(self):
        """Points must equal won*3 + drawn*1."""
        for group, data in wp.get_group_standings().items():
            for team in data["teams"]:
                expected = data["won"][team] * 3 + data["drawn"][team]
                self.assertEqual(data["points"][team], expected,
                                 f"{group}组 {team} 积分不匹配")

    def test_played_equals_sum_results(self):
        for group, data in wp.get_group_standings().items():
            for team in data["teams"]:
                expected = data["won"][team] + data["drawn"][team] + data["lost"][team]
                self.assertEqual(data["played"][team], expected,
                                 f"{group}组 {team} 场次不匹配")


class TestCoreCalculations(unittest.TestCase):
    def test_calculate_strength_range(self):
        """Strength should be within 5-100 range."""
        for team in wp.get_teams():
            s = wp.calculate_strength(team)
            self.assertGreaterEqual(s, 5.0, f"{team} strength too low")
            self.assertLessEqual(s, 100.0, f"{team} strength too high")

    def test_elo_probability_sum_to_one(self):
        hw, draw, aw = wp.elo_probability(70, 60)
        self.assertAlmostEqual(hw + draw + aw, 1.0, places=3)

    def test_elo_probability_symmetry(self):
        hw1, d1, aw1 = wp.elo_probability(70, 60)
        hw2, d2, aw2 = wp.elo_probability(60, 70)
        self.assertAlmostEqual(hw1, aw2, places=3)
        self.assertAlmostEqual(aw1, hw2, places=3)
        self.assertAlmostEqual(d1, d2, places=3)

    def test_draw_probability_calibrated(self):
        """Draw probability should be ~28% for equal teams and lower for mismatches."""
        _, draw_equal, _ = wp.elo_probability(70, 70)
        _, draw_gap, _ = wp.elo_probability(90, 50)
        self.assertGreater(draw_equal, 0.25, "势均力敌时平局概率应>25%")
        self.assertLess(draw_gap, draw_equal, "实力差距大时平局概率应更低")

    def test_expected_goals_positive(self):
        self.assertGreater(wp.expected_goals(90, 70), 0)
        self.assertGreater(wp.expected_goals(60, 90), 0)

    def test_expected_goals_stronger_attack_more(self):
        xg1 = wp.expected_goals(90, 70)
        xg2 = wp.expected_goals(80, 70)
        self.assertGreater(xg1, xg2)

    def test_score_from_xg_deterministic(self):
        a1, b1 = wp.score_from_xg(1.5, 1.0)
        a2, b2 = wp.score_from_xg(1.5, 1.0)
        self.assertEqual((a1, b1), (a2, b2))


class TestAgents(unittest.TestCase):
    def test_data_analyst(self):
        agent = wp.DataAnalystAgent()
        pred = agent.analyze("法国", "新西兰", "G")
        self.assertIn(pred.predicted_result, ["home_win", "draw", "away_win"])
        self.assertIn("-", pred.predicted_score)

    def test_tactics_analyst(self):
        agent = wp.TacticsAnalystAgent()
        pred = agent.analyze("法国", "比利时", "G")
        self.assertIn(pred.predicted_result, ["home_win", "draw", "away_win"])

    def test_form_analyst(self):
        agent = wp.FormAnalystAgent()
        pred = agent.analyze("挪威", "法国", "I")
        self.assertIn(pred.predicted_result, ["home_win", "draw", "away_win"])

    def test_risk_officer(self):
        agent = wp.RiskOfficerAgent()
        pred = agent.analyze("新西兰", "比利时", "G")
        self.assertIn(pred.predicted_result, ["home_win", "draw", "away_win"])


class TestMultiAgentPredictor(unittest.TestCase):
    def setUp(self):
        self.orig_log_dir = wp.LOG_DIR
        TMP_DIR.mkdir(parents=True, exist_ok=True)
        tmp_log = TMP_DIR / "logs"
        tmp_log.mkdir(exist_ok=True)
        wp.LOG_DIR = tmp_log
        wp.TRACK_RECORD_FILE = tmp_log / "track_record.json"
        wp.ERROR_LOG_FILE = tmp_log / "error_log.json"
        wp.LESSONS_FILE = tmp_log / "lessons.json"
        wp.AGENT_WEIGHTS_FILE = tmp_log / "agent_weights.json"

    def tearDown(self):
        wp.LOG_DIR = self.orig_log_dir
        wp.TRACK_RECORD_FILE = self.orig_log_dir / "track_record.json"
        wp.ERROR_LOG_FILE = self.orig_log_dir / "error_log.json"
        wp.LESSONS_FILE = self.orig_log_dir / "lessons.json"
        wp.AGENT_WEIGHTS_FILE = self.orig_log_dir / "agent_weights.json"
        shutil.rmtree(TMP_DIR, ignore_errors=True)

    def test_prediction_deterministic(self):
        predictor = wp.MultiAgentPredictor()
        p1 = predictor.predict_match("挪威", "法国", "I", "03:00", "待定", "2026-06-26")
        p2 = predictor.predict_match("挪威", "法国", "I", "03:00", "待定", "2026-06-26")
        self.assertEqual(p1.consensus_result, p2.consensus_result)
        self.assertEqual(p1.consensus_score, p2.consensus_score)

    def test_probabilities_sum_to_one(self):
        predictor = wp.MultiAgentPredictor()
        pred = predictor.predict_match("挪威", "法国", "I", "03:00", "待定", "2026-06-26")
        total = pred.home_win_prob + pred.draw_prob + pred.away_win_prob
        self.assertAlmostEqual(total, 100.0, delta=2.0)

    def test_agent_weights_update(self):
        tracker = wp.AgentWeightTracker()
        tracker.record("数据分析师", "home_win", "home_win")
        self.assertGreaterEqual(tracker.get_weight("数据分析师"), 1.0)

    def test_error_log_extracts_structured_lesson(self):
        predictor = wp.MultiAgentPredictor()
        predictor.track_record.add_prediction("2026-06-26", "挪威 vs 法国", "home_win", "2-1", 55.0)
        predictor.track_record.update_result("2026-06-26", "挪威 vs 法国", "draw", "1-1")
        predictor.error_log.add_error("2026-06-26", "挪威 vs 法国", "home_win", "draw", "2-1", "1-1", "test")
        self.assertTrue(len(predictor.error_log.lessons) > 0)
        lesson = predictor.error_log.lessons[0]
        self.assertIn("type", lesson)
        self.assertIn("weight", lesson)


class TestScoreAlignment(unittest.TestCase):
    def test_score_aligns_with_consensus_home_win(self):
        agent = wp.DataAnalystAgent()
        pred = agent.analyze("法国", "新西兰", "G")
        if pred.predicted_result == "home_win":
            hg, ag = map(int, pred.predicted_score.split("-"))
            self.assertGreater(hg, ag, "主队胜预测比分应主队进球更多")

    def test_score_aligns_with_consensus_away_win(self):
        agent = wp.DataAnalystAgent()
        pred = agent.analyze("新西兰", "法国", "G")
        if pred.predicted_result == "away_win":
            hg, ag = map(int, pred.predicted_score.split("-"))
            self.assertGreater(ag, hg, "客队胜预测比分应客队进球更多")


if __name__ == "__main__":
    unittest.main(verbosity=2)
