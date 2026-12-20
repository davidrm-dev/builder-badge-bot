from datetime import date, datetime, timezone

from badgecore import catalog as cat
from badgecore import streaks as sk


def test_catalog_has_21_earnable_and_knows_retired():
    assert len(cat.CORE) == 21
    assert not any(b.retired for b in cat.CORE)
    assert cat.BY_KEY["comment_7"].retired
    assert {"avid_reader", "builder_on_the_go", "poll_participant", "visit_45", "like_45", "poll_4w"} <= {b.key for b in cat.CORE}


def test_match_new_ids_and_aliases():
    assert cat.match("activity_badge.upvote.streak.week", "").key == "wish_vote_4w"
    assert cat.match("activity_badge.visitor.streak.45day", "").key == "visit_45"
    assert cat.match("x", "4 Votes in 4 Weeks").key == "poll_4w"
    assert cat.match("activity_badge.conversation.starter", "").retired
    assert cat.match("nope", "Algo nuevo") is None


def test_next_targets_skips_further_goals_of_same_metric():
    targets = cat.next_targets(set(b.key for b in cat.CORE if b.phase == 1), limit=5)
    metrics = [b.metric for b in targets if b.metric]
    assert len(metrics) == len(set(metrics))


def test_daily_streak_utc():
    today = date(2026, 12, 19)
    days = {date(2026, 12, 17), date(2026, 12, 18)}
    assert sk.daily_streak(days, today) == 2  # hoy aún no, pero sigue viva
    assert sk.at_risk(days, today)
    assert sk.daily_streak(days | {today}, today) == 3


def test_weekly_streak_monday_to_sunday():
    today = date(2026, 12, 19)  # sábado
    days = {date(2026, 12, 14), date(2026, 12, 7), date(2026, 11, 30)}
    assert sk.weekly_streak(days, today) == 3


def test_cutoff_in_local_time():
    now = datetime(2026, 12, 19, 15, 0, tzinfo=timezone.utc)
    assert sk.cutoff_local("America/Bogota", now).hour == 19
    assert sk.cutoff_local("Asia/Tokyo", now).hour == 9
    assert round(sk.hours_left(now)) == 9
