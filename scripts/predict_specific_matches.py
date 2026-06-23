#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Predict specific matches requested by user on 2026-06-23 evening."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from worldcup_predictor import MultiAgentPredictor, RESULT_LABELS

MATCHES = [
    {"time": "03:00", "group": "K", "home": "哥伦比亚", "away": "刚果(金)", "venue": "瓜达拉哈拉", "date": "2026-06-24"},
    {"time": "12:00", "group": "L", "home": "巴拿马", "away": "克罗地亚", "venue": "多伦多", "date": "2026-06-24"},
    {"time": "21:00", "group": "K", "home": "葡萄牙", "away": "乌兹别克斯坦", "venue": "休斯顿", "date": "2026-06-24"},
    {"time": "00:00", "group": "L", "home": "英格兰", "away": "加纳", "venue": "波士顿", "date": "2026-06-24"},
]


def main():
    predictor = MultiAgentPredictor()
    print("=" * 70)
    print("  2026世界杯6月23日晚间4场预测")
    print("=" * 70)

    for match in MATCHES:
        pred = predictor.predict_match(
            match["home"], match["away"], match["group"],
            match["time"], match["venue"], match["date"]
        )
        result_label = RESULT_LABELS.get(pred.consensus_result, pred.consensus_result)
        upset_label = {"low": "低", "medium": "中", "high": "高"}.get(pred.upset_risk, "低")

        print(f"\n{match['date']} {match['time']} | {pred.group}组 | {pred.venue}")
        print(f"  {pred.home_team} VS {pred.away_team}")
        print(f"  综合预测: {result_label} | 比分 {pred.consensus_score} | 信心 {pred.consensus_confidence:.1f}% | 爆冷风险: {upset_label}")
        print(f"  共识分析: {pred.debate_summary}")
        for ap in pred.agent_predictions:
            label = RESULT_LABELS.get(ap.predicted_result, ap.predicted_result)
            print(f"    [{ap.agent_name}] {label} {ap.predicted_score} (信心{ap.confidence:.1f}%)")


if __name__ == "__main__":
    main()
