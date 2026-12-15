"""Procurement rules for a May–April school year."""

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path


MONTHLY_USAGE = (50, 50, 100, 100, 100, 100, 50, 50, 100, 100, 100, 100)
BOX_SIZE = 5
CENT = Decimal("0.01")
MIN_QUOTES = 8
PRICE_TIERS = tuple(
    (Decimal(threshold), Decimal(fraction))
    for threshold, fraction in (
        ("0.55", "1"), ("0.65", "0.75"), ("0.75", "0.5"),
        ("0.82", "0.3"), ("0.90", "0.1"),
    )
)


@dataclass(frozen=True)
class Quote:
    label: str
    day: date
    price: Decimal
    brand: str


@dataclass(frozen=True)
class Decision:
    quote: Quote
    forecast: Decimal
    boxes: int
    stock: int
    budget_left: Decimal


def parse_quote(fields, season):
    label, amount, brand = (field.strip() for field in fields)
    if "." in label:
        month, day = (int(part) for part in label.split("."))
        purchase_day = date(season + (month < 5), month, day)
    else:
        purchase_day = date.fromisoformat(label)
    if not date(season, 5, 1) <= purchase_day <= date(season + 1, 4, 30):
        raise ValueError("日期应位于采购年度的 5 月 1 日至次年 4 月 30 日")
    try:
        price = Decimal(amount)
        if not price.is_finite() or price <= 0 or price != price.quantize(CENT):
            raise ValueError("箱价须为正数，最多保留两位小数")
    except InvalidOperation as error:
        raise ValueError("箱价格式无效") from error
    return Quote(label, purchase_day, price, brand)


def load_history(path: Path):
    prices = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            value = Decimal(row["所有商品每日平均价格"])
            if value.is_finite() and value > 0:
                prices.append((date.fromisoformat(row["date_日期"].strip()), value))
    if not prices:
        raise ValueError("价格历史中没有有效价格")
    return prices


def historical_mean(history, purchase_day):
    annual = [price for day, price in history if day.year == purchase_day.year - 1]
    monthly = [
        price for day, price in history
        if (day.year, day.month) == (purchase_day.year - 1, purchase_day.month)
    ]
    comparable = monthly or annual or [price for _, price in history]
    return sum(comparable) / len(comparable)


class ProcurementSimulation:
    def __init__(self, season, history):
        self.history = history
        self.last_day = date(season, 4, 30)
        self.stock = 200
        self.initial_budget = self.budget = Decimal("20000.00")
        self.decisions = []

    def place(self, quote: Quote) -> Decision:
        if quote.day < self.last_day:
            raise ValueError("请按日期从早到晚输入报价")

        old_month = self.last_day.year * 12 + self.last_day.month - 1
        new_month = quote.day.year * 12 + quote.day.month - 1
        used = sum(MONTHLY_USAGE[month % 12] for month in range(old_month + 1, new_month + 1))
        stock = max(0, self.stock - used)

        forecast = (historical_mean(self.history, quote.day) + quote.price) / 2
        price_ratio = quote.price / forecast
        fraction = next(
            (fraction for cutoff, fraction in PRICE_TIERS if price_ratio <= cutoff),
            Decimal(0),
        )
        month_index = quote.day.month - 1
        demand = MONTHLY_USAGE[month_index] + MONTHLY_USAGE[(month_index + 1) % 12]
        if (quote.day.month, quote.day.day) == (4, 30):
            demand = max(demand, 100)
        packages_needed = max(0, demand - stock)
        required = (packages_needed + BOX_SIZE - 1) // BOX_SIZE
        affordable = int(self.budget // quote.price)
        preferred = int(self.initial_budget * fraction // quote.price)
        boxes = min(affordable, max(required, preferred))
        if len(self.decisions) >= MIN_QUOTES - 2:
            boxes = affordable

        self.last_day = quote.day
        self.stock = stock + BOX_SIZE * boxes
        self.budget -= boxes * quote.price
        decision = Decision(quote, forecast, boxes, self.stock, self.budget)
        self.decisions.append(decision)
        return decision
