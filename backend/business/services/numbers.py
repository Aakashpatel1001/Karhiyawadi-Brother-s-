from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

ZERO = Decimal("0")


def rupees(value):
    return Decimal(value or 0).quantize(Decimal("0.01"), ROUND_HALF_UP)


def cost4(value):
    return Decimal(value or 0).quantize(Decimal("0.0001"), ROUND_HALF_UP)


def today():
    """Today's date in India, whatever the server's own clock zone is."""
    return timezone.localdate()


def days_between(start, end):
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def month_start(day):
    return day.replace(day=1)


def add_months(first, count):
    index = first.year * 12 + first.month - 1 + count
    return first.replace(year=index // 12, month=index % 12 + 1, day=1)
