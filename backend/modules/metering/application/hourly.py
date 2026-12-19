"""Read-only settlement-hour reporting. Current prices never reprice old events."""
from sqlalchemy import select, func
from modules.metering.public import UsageEvent

HOUR = 3600

def hourly_usage(db, workspace_id: str, environment: str, at: int, hours: int = 24):
    if environment not in ("test", "live") or not 1 <= hours <= 168:
        raise ValueError("Invalid reporting scope")
    end = at - at % HOUR + HOUR
    start = end - hours * HOUR
    hour = (UsageEvent.occurred_at - UsageEvent.occurred_at % HOUR).label("hour")
    rows = db.execute(select(
        hour, UsageEvent.service, UsageEvent.price_version,
        func.sum(UsageEvent.gross_milli), func.sum(UsageEvent.included_milli),
        func.sum(UsageEvent.prepaid_milli), func.count(UsageEvent.id)
    ).where(
        UsageEvent.workspace_id == workspace_id,
        UsageEvent.environment == environment,
        UsageEvent.occurred_at >= start, UsageEvent.occurred_at <= at,
        UsageEvent.occurred_at < end
    ).group_by(hour, UsageEvent.service, UsageEvent.price_version)).all()
    buckets = {t: dict(start=t, end=t + HOUR, gross_milli=0,
                      included_milli=0, prepaid_milli=0, events=0, services=[])
               for t in range(start, end, HOUR)}
    for t, service, version, gross, included, prepaid, count in rows:
        item = dict(service=service, price_version=version, gross_milli=int(gross),
                    included_milli=int(included), prepaid_milli=int(prepaid), events=int(count))
        bucket = buckets[int(t)]
        bucket["services"].append(item)
        for key in ("gross_milli", "included_milli", "prepaid_milli", "events"):
            bucket[key] += item[key]
    for bucket in buckets.values():
        bucket["services"].sort(key=lambda item: (item["service"], item["price_version"]))
        bucket["partial"] = bucket["end"] > at
    return dict(environment=environment, timezone="UTC", basis="settlement",
                as_of=at, start=start, end=end, buckets=list(buckets.values()))
