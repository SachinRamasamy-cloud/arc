"""Isolated SQLite test of the real hourly query; no wallet or provider writes."""
from sqlalchemy import create_engine, MetaData, Table, Column, String, BigInteger, insert
from sqlalchemy.orm import Session
from modules.metering.application.hourly import hourly_usage
from modules.metering.public import UsageEvent

def test_hourly_scope_boundary_and_price_version():
    engine = create_engine("sqlite://")
    # Build only the columns used by this read projection (no tenant FK fixtures).
    table = Table("usage_events", MetaData(),
        Column("id", String, primary_key=True), Column("workspace_id", String),
        Column("environment", String), Column("occurred_at", BigInteger),
        Column("service", String), Column("price_version", String),
        Column("gross_milli", BigInteger), Column("included_milli", BigInteger),
        Column("prepaid_milli", BigInteger))
    table.create(engine)
    def event(i, at, amount, wid="w", env="live", version="old"):
        return dict(id=str(i), workspace_id=wid, environment=env, occurred_at=at,
                    service="processing", price_version=version,
                    gross_milli=amount, included_milli=amount//2,
                    prepaid_milli=amount-amount//2)
    with engine.begin() as conn:
        conn.execute(insert(table), [event(1,3599,100),event(2,3600,200),
            event(3,7200,300,version="new"),event(4,7301,400),
            event(5,7200,999,wid="other"),event(6,7200,999,env="test"),
            event(7,7300,50,version="old")])
    with Session(engine) as db:
        report=hourly_usage(db,"w","live",7300,2)
    assert [b["start"] for b in report["buckets"]]==[3600,7200]
    assert [b["gross_milli"] for b in report["buckets"]]==[200,350]
    assert [b["partial"] for b in report["buckets"]]==[False,True]
    assert [s["price_version"] for s in report["buckets"][1]["services"]]==["new","old"]
    assert sum(b["gross_milli"] for b in report["buckets"])==550
    assert sum(b["included_milli"]+b["prepaid_milli"] for b in report["buckets"])==550
    engine.dispose()
