"""Helpers for streak, challenge week, contribution graph, and admin stats."""
from collections import defaultdict
from datetime import date, timedelta
from django.contrib.auth import get_user_model
from django.db.models import Count
from django.utils import timezone

from .models import ProjectActivity, UserStreak, Activity


def get_challenge_week(user, total_weeks=101):
    """
    Current week of the 101-week challenge (1-based).
    Uses user.date_joined as start; caps at total_weeks.
    """
    if not user or not user.is_authenticated:
        return 1
    join_date = user.date_joined.date() if hasattr(user.date_joined, 'date') else user.date_joined
    if isinstance(join_date, date):
        today = timezone.now().date()
        delta = today - join_date
        week = (delta.days // 7) + 1
        return max(1, min(week, total_weeks))
    return 1


def get_weekly_streak(user):
    """
    Number of consecutive weeks (up to and including current week) with at least one activity.
    Week = Monday–Sunday; uses week_start (Monday) as key.
    """
    if not user or not user.is_authenticated:
        return 0
    activities = ProjectActivity.objects.filter(user=user).values_list('created_at', flat=True)
    if not activities:
        return 0
    # Set of (year, week_iso) for each day that has activity
    weeks_with_activity = set()
    for dt in activities:
        if dt:
            d = dt.date() if hasattr(dt, 'date') else dt
            weeks_with_activity.add((d.isocalendar()[0], d.isocalendar()[1]))
    now = timezone.now().date()
    cy, cw = now.isocalendar()[0], now.isocalendar()[1]
    streak = 0
    y, w = cy, cw
    for _ in range(104):
        if (y, w) in weeks_with_activity:
            streak += 1
        else:
            break
        w -= 1
        if w < 1:
            w = 52
            y -= 1
    return streak


def update_user_streak_on_completion(user):
    """
    Call when a project is marked "done". Updates UserStreak for consecutive weeks:
    - If last_completed is None or > 7 days ago: start/reset current_streak to 1.
    - If last_completed within 7 days: increment current_streak by 1.
    - Updates last_completed to today; if current_streak > longest_streak, updates longest_streak.
    """
    if not user or not user.pk:
        return
    today = timezone.now().date()
    streak, _ = UserStreak.objects.get_or_create(
        user=user,
        defaults={'current_streak': 0, 'longest_streak': 0, 'last_completed': None},
    )
    if streak.last_completed is None:
        streak.current_streak = 1
    else:
        diff_days = (today - streak.last_completed).days
        if diff_days <= 7:
            streak.current_streak += 1
        else:
            streak.current_streak = 1
    streak.last_completed = today
    if streak.current_streak > streak.longest_streak:
        streak.longest_streak = streak.current_streak
    streak.save()


def get_contribution_data(user, weeks=52):
    """
    Activity count per day for the last `weeks` weeks (GitHub-style).
    Returns dict of 'YYYY-MM-DD' -> count for template/JSON.
    """
    if not user or not user.is_authenticated:
        return {}
    end = timezone.now().date()
    start = end - timedelta(days=weeks * 7)
    from django.db.models.functions import TruncDate
    qs = ProjectActivity.objects.filter(
        user=user,
        created_at__date__gte=start,
        created_at__date__lte=end,
    ).annotate(day=TruncDate('created_at')).values('day').annotate(
        count=Count('id')
    )
    by_day = {str(row['day']): row['count'] for row in qs if row.get('day')}
    result = {}
    for i in range(weeks * 7 + 1):
        d = start + timedelta(days=i)
        if d > end:
            break
        key = d.isoformat()
        result[key] = by_day.get(key, 0)
    return result


def get_activity_heatmap_data(user, weeks=52):
    """
    Activity (workspace Activity model) count per day for the last `weeks` weeks.
    Returns list of {"day": "YYYY-MM-DD", "count": N} for every day in range (GitHub-style heatmap).
    """
    if not user or not user.is_authenticated:
        return []
    end = timezone.now().date()
    start = end - timedelta(days=weeks * 7)
    from django.db.models.functions import TruncDate
    qs = (
        Activity.objects.filter(
            user=user,
            created_at__date__gte=start,
            created_at__date__lte=end,
        )
        .annotate(day=TruncDate('created_at'))
        .values('day')
        .annotate(count=Count('id'))
    )
    by_day = {str(row['day']): row['count'] for row in qs if row.get('day')}
    result = []
    for i in range(weeks * 7 + 1):
        d = start + timedelta(days=i)
        if d > end:
            break
        key = d.isoformat()
        result.append({'day': key, 'count': by_day.get(key, 0)})
    return result


def get_user_growth_stats():
    """
    For superuser: list of (week_start, count) for cumulative or new users per week.
    Returns list of dicts with 'week_start', 'total_users', 'new_users' for last 26 weeks.
    """
    User = get_user_model()
    end = timezone.now().date()
    result = []
    for i in range(25, -1, -1):
        week_end = end - timedelta(days=i * 7)
        week_start = week_end - timedelta(days=6)
        total = User.objects.filter(date_joined__date__lte=week_end).count()
        new = User.objects.filter(
            date_joined__date__gte=week_start,
            date_joined__date__lte=week_end,
        ).count()
        result.append({
            'week_start': week_start.isoformat(),
            'week_end': week_end.isoformat(),
            'total_users': total,
            'new_users': new,
        })
    return result
