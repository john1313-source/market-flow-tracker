from datetime import date

import pandas as pd
import pytest

from market_tracker.pykrx_collector import PykrxCollector


def collector_returning(frame):
    collector = PykrxCollector.__new__(PykrxCollector)
    collector.stock = type("Stock", (), {"get_market_trading_value_by_date": lambda self, *a, **k: frame})()
    return collector


def test_empty_answer_for_known_trading_day_stops_the_run():
    with pytest.raises(RuntimeError, match="2026-12-23"):
        collector_returning(pd.DataFrame()).ensure_access(date(2026, 12, 23))


def test_known_trading_day_with_data_passes():
    collector_returning(pd.DataFrame({"외국인": [1]})).ensure_access(date(2026, 12, 23))
