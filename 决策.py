"""Run the procurement simulator with a CSV or interactive quotes."""

import argparse
import csv
from decimal import InvalidOperation
from pathlib import Path

from procurement import MIN_QUOTES, ProcurementSimulation, load_history, parse_quote


DEFAULT_HISTORY = Path(__file__).resolve().parent / "analysis" / "daily_average_price_all_products.csv"


def read_quotes(path, season):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for line_number, row in enumerate(csv.DictReader(stream), start=2):
            try:
                yield parse_quote((row[column] for column in ("date", "box_price", "brand")), season)
            except (KeyError, AttributeError, ValueError) as error:
                raise ValueError(f"{path.name} 第 {line_number} 行：{error}") from error


def interact(simulation, season):
    print(f"输入格式：月.日,箱价,品牌。至少输入 {MIN_QUOTES} 条，输入 exit 结束。")
    while True:
        line = input(f"第 {len(simulation.decisions) + 1} 条报价：").strip()
        if line.lower() == "exit":
            if len(simulation.decisions) >= MIN_QUOTES:
                return
            print(f"需要至少 {MIN_QUOTES} 条有效报价。")
            continue
        try:
            decision = simulation.place(parse_quote(next(csv.reader([line])), season))
        except ValueError as error:
            print(f"无法处理报价：{error}")
            continue
        print(
            f"预测箱价 {decision.forecast:.2f} 元，购买 {decision.boxes} 箱，"
            f"库存 {decision.stock} 包，剩余预算 {decision.budget_left:.2f} 元"
        )


def save_report(decisions, folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "input_data.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(("date", "box_price", "brand"))
        writer.writerows((item.quote.label, item.quote.price, item.quote.brand) for item in decisions)
    with (folder / "output_data.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(("date", "box_price", "buy_boxes", "storage", "budget_left"))
        writer.writerows(
            (item.quote.label, item.quote.price, item.boxes, item.stock, item.budget_left)
            for item in decisions
        )


def main():
    parser = argparse.ArgumentParser(description="按历史价格、预算和库存模拟 A4 复印纸采购")
    parser.add_argument("--season", default=2025, type=int, help="起始年份，采购周期从 5 月到次年 4 月")
    parser.add_argument("--quotes", type=Path, help="含 date、box_price、brand 的报价 CSV")
    parser.add_argument("--history", type=Path, default=DEFAULT_HISTORY, help="历史日均价 CSV")
    parser.add_argument("--output-dir", type=Path, default=Path("results"), help="结果 CSV 的保存目录")
    args = parser.parse_args()
    if not 1 <= args.season <= 9998:
        parser.error("--season 必须在 1 到 9998 之间")

    try:
        simulation = ProcurementSimulation(args.season, load_history(args.history))
        if args.quotes:
            for quote in read_quotes(args.quotes, args.season):
                simulation.place(quote)
        else:
            interact(simulation, args.season)
        if len(simulation.decisions) < MIN_QUOTES:
            raise ValueError(f"至少需要 {MIN_QUOTES} 条有效报价")
        save_report(simulation.decisions, args.output_dir)
    except (EOFError, OSError, ValueError, KeyError, InvalidOperation) as error:
        parser.exit(1, f"采购模拟失败：{error or '输入提前结束'}\n")
    print(f"已输出 {len(simulation.decisions)} 条决策记录到 {args.output_dir}")


if __name__ == "__main__":
    main()
