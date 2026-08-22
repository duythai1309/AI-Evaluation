"""Chấm giám khảo từ dòng lệnh — cùng số liệu với trang So sánh judge trên UI.

Chuẩn bị: chạy CÙNG một dataset + CÙNG một Evaluation Set nhiều lần, mỗi lần
chọn một judge model khác nhau (drawer New run → Judge model).

Usage:
    PYTHONPATH=. .venv/bin/python backend/scripts/judge_calibration.py \\
        --slug greenfood-support --runs run-a31ea7f8,run-b7712c40
    ... --export-disagreements review.csv --limit 30
"""
from __future__ import annotations

import argparse
from typing import Optional

from backend.app.services.judging.judge_compare import compare_judges, disagreement_csv


def _fmt(value: Optional[float], width: int = 8) -> str:
    return "—".rjust(width) if value is None else f"{value:>{width}.3f}"


def main() -> None:
    parser = argparse.ArgumentParser(description="So sánh / xếp hạng LLM judge")
    parser.add_argument("--slug", required=True)
    parser.add_argument("--runs", required=True, help="danh sách run id, cách nhau bằng dấu phẩy")
    parser.add_argument("--export-disagreements", default=None, metavar="FILE.csv")
    parser.add_argument("--limit", type=int, default=30, help="số trace xuất ra để chấm tay")
    args = parser.parse_args()

    run_ids = [r.strip() for r in args.runs.split(",") if r.strip()]
    data = compare_judges(args.slug, run_ids)
    names = {run["id"]: run["name"] or run["id"] for run in data["runs"]}

    for pair in data["pairs"]:
        print(
            f"\n=== Đối đầu · A={names[pair['run_a']]}  vs  B={names[pair['run_b']]}"
            f" · {pair['shared_rows']} trace chung ==="
        )
        print(f"{'evaluator':<24}{'A_avg':>8}{'B_avg':>8}{'B−A':>8}{'tau_b':>8}{'MAE':>8}{'lệch≥.25':>10}")
        for m in pair["metrics"]:
            print(
                f"{m['evaluator']:<24}{_fmt(m['mean_a'])}{_fmt(m['mean_b'])}{_fmt(m['delta'])}"
                f"{_fmt(m['tau_b'])}{_fmt(m['mae'])}{m['big_gap']:>10}"
            )
        if pair["verdict_agreement"] is not None:
            print(
                f"  verdict trùng nhau: {pair['verdict_agreement']:.0%}"
                f" · A cho đạt {pair['pass_count_a']} · B cho đạt {pair['pass_count_b']}"
            )

    if not data["has_human_labels"]:
        print(
            "\n⚠ Dataset không có `expected_metric_bands`/`expected_verdict` — KHÔNG xếp"
            "\n  hạng được judge nào đúng hơn, vì không có mốc nào để so ngoài chính"
            "\n  hai judge. Bảng trên chỉ nói hai bên khác nhau bao nhiêu."
        )
    else:
        print("\n########## Xếp hạng theo nhãn người ##########")
        for rank, run in enumerate(data["ranking"], start=1):
            print(f"\n#{rank} {run['run_name'] or run['run_id']} · tau_b trung bình {_fmt(run['mean_tau_b']).strip()}")
            print(f"{'evaluator':<24}{'n':>4}{'bỏ':>4}{'tau_b':>8}{'spearman':>10}{'band_hit':>10}{'mae':>8}")
            for m in run["metrics"]:
                print(
                    f"{m['evaluator']:<24}{m['n']:>4}{m['skipped']:>4}{_fmt(m['tau_b'])}"
                    f"{_fmt(m['spearman'], 10)}{_fmt(m['band_hit'], 10)}{_fmt(m['mae'])}"
                )
            v = run["verdict"]
            if v["n"]:
                print(
                    f"  pass/fail · n={v['n']} · kappa={_fmt(v['kappa'], 5).strip()}"
                    f" · trùng={v['agreement']:.0%} · đạt-nhầm={v['false_pass']}"
                    f" · trượt-nhầm={v['false_fail']}"
                )

    if args.export_disagreements:
        _, content = disagreement_csv(args.slug, run_ids, args.limit)
        with open(args.export_disagreements, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        print(
            f"\nĐã ghi các trace bất đồng nhất → {args.export_disagreements}"
            "\nĐiền tay cột expected_verdict (pass/fail) và band_<evaluator> (A–E),"
            "\nimport lại thành dataset rồi chạy lại để có bảng xếp hạng."
        )


if __name__ == "__main__":
    main()
