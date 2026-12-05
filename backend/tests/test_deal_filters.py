from decimal import Decimal

from sqlalchemy.dialects import postgresql

from app.deals import deal_filter_conditions
from app.models import DealStatus
from app.schemas import DealFilters


def sql(filters: DealFilters) -> list[str]:
    dialect = postgresql.dialect()
    return [
        str(c.compile(dialect=dialect, compile_kwargs={"literal_binds": True}))
        for c in deal_filter_conditions(filters)
    ]


def test_no_filters_means_no_conditions() -> None:
    assert sql(DealFilters()) == []


def test_each_filter_builds_its_condition() -> None:
    conditions = sql(
        DealFilters(
            property_type="consented-sites",
            min_price_pence=100,
            max_price_pence=900,
            min_yield=Decimal("5.5"),
            status=DealStatus.available,
            outcode="sw1",
        )
    )
    assert conditions[0] == "'consented-sites' = ANY (deals.property_type_tags)"
    assert conditions[1] == "deals.price_pence >= 100"
    assert conditions[2] == "deals.price_pence <= 900"
    assert conditions[3] == "deals.yield_pct >= 5.5"
    assert conditions[4] == "deals.status = 'available'"
    assert conditions[5] == "deals.outcode LIKE 'SW1' || '%%' ESCAPE '/'"
    assert len(conditions) == 6
