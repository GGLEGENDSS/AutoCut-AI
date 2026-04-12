"""Smart Scheduler: Intelligent posting schedule with optimal times per platform."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from .publisher import (
    Platform,
    PostStatus,
    ScheduledPost,
    add_scheduled_post,
    get_scheduled_posts,
    publish_clip,
)


# Optimal posting times per platform (UTC offsets from midnight)
# Based on engagement research — times in hours (UTC)
OPTIMAL_HOURS = {
    Platform.TIKTOK: {
        "weekday": [11, 14, 17, 19, 21],  # 11h, 14h, 17h, 19h, 21h
        "weekend": [10, 13, 16, 19, 21],
    },
    Platform.INSTAGRAM: {
        "weekday": [7, 11, 13, 17, 19],
        "weekend": [9, 11, 14, 17, 20],
    },
    Platform.YOUTUBE: {
        "weekday": [12, 15, 17, 20, 21],
        "weekend": [10, 12, 15, 18, 20],
    },
}

# Days ranking by engagement (0=Monday, 6=Sunday)
BEST_DAYS = {
    Platform.TIKTOK: [1, 3, 4, 2, 0, 5, 6],      # Tue, Thu, Fri, Wed, Mon, Sat, Sun
    Platform.INSTAGRAM: [1, 2, 3, 4, 0, 5, 6],     # Tue, Wed, Thu, Fri, Mon, Sat, Sun
    Platform.YOUTUBE: [4, 5, 3, 2, 1, 0, 6],       # Fri, Sat, Thu, Wed, Tue, Mon, Sun
}

# Minimum hours between posts on the same platform
MIN_HOURS_BETWEEN_POSTS = {
    Platform.TIKTOK: 3,
    Platform.INSTAGRAM: 6,
    Platform.YOUTUBE: 12,
}


@dataclass
class SmartScheduleSuggestion:
    """A suggested posting time with reasoning."""
    platform: str
    suggested_time: str  # ISO format
    day_name: str
    time_display: str
    reason: str
    score: float  # 0-1, how good this time slot is


def _get_day_name_pt(weekday: int) -> str:
    """Get Portuguese day name."""
    days = [
        "Segunda-feira", "Terça-feira", "Quarta-feira",
        "Quinta-feira", "Sexta-feira", "Sábado", "Domingo",
    ]
    return days[weekday]


def suggest_optimal_times(
    platform: Platform,
    num_suggestions: int = 5,
    timezone_offset: int = -3,  # Default: BRT (Brazil)
    start_from: Optional[datetime] = None,
) -> list[SmartScheduleSuggestion]:
    """Suggest optimal posting times for a platform.

    Args:
        platform: Target platform
        num_suggestions: Number of time suggestions to return
        timezone_offset: Hours offset from UTC (default -3 for Brazil)
        start_from: Start searching from this time (default: now)
    """
    if start_from is None:
        start_from = datetime.now(timezone.utc)

    # Ensure we start at least 30 minutes in the future
    start_from = max(start_from, datetime.now(timezone.utc) + timedelta(minutes=30))

    optimal = OPTIMAL_HOURS.get(platform, OPTIMAL_HOURS[Platform.TIKTOK])
    best_days = BEST_DAYS.get(platform, BEST_DAYS[Platform.TIKTOK])

    # Get existing scheduled posts to avoid conflicts
    existing = [
        p for p in get_scheduled_posts()
        if p.platform == platform and p.status == PostStatus.SCHEDULED
    ]
    existing_times = {p.scheduled_time for p in existing}

    min_gap = timedelta(hours=MIN_HOURS_BETWEEN_POSTS.get(platform, 4))

    suggestions: list[SmartScheduleSuggestion] = []
    current = start_from.replace(minute=0, second=0, microsecond=0)

    # Search the next 14 days for optimal slots
    max_search = current + timedelta(days=14)

    while current < max_search and len(suggestions) < num_suggestions:
        weekday = current.weekday()
        is_weekend = weekday >= 5
        hours = optimal["weekend"] if is_weekend else optimal["weekday"]

        # Convert UTC hours to local hours for display
        local_hour = (current.hour + timezone_offset) % 24

        if current.hour in [h - timezone_offset for h in hours]:
            # Check if this time conflicts with existing posts
            has_conflict = any(
                abs((current - t).total_seconds()) < min_gap.total_seconds()
                for t in existing_times
            )

            if not has_conflict and current > start_from:
                # Calculate engagement score
                day_rank = best_days.index(weekday) if weekday in best_days else 6
                day_score = 1.0 - (day_rank / 7.0)

                hour_rank = hours.index(current.hour + timezone_offset) if (current.hour + timezone_offset) in hours else len(hours)
                hour_score = 1.0 - (hour_rank / len(hours))

                overall_score = (day_score * 0.4 + hour_score * 0.6)

                # Format display time in user's timezone
                local_time = current + timedelta(hours=timezone_offset)
                time_display = local_time.strftime("%H:%M")
                day_name = _get_day_name_pt(weekday)

                reasons = []
                if day_rank < 3:
                    reasons.append(f"{day_name} é um dos melhores dias para {platform.value}")
                if hour_rank < 2:
                    reasons.append(f"{time_display} é horário de pico de engajamento")
                if not reasons:
                    reasons.append(f"Bom horário para alcance no {platform.value}")

                suggestions.append(SmartScheduleSuggestion(
                    platform=platform.value,
                    suggested_time=current.isoformat(),
                    day_name=day_name,
                    time_display=time_display,
                    reason=". ".join(reasons),
                    score=round(overall_score, 2),
                ))

        current += timedelta(hours=1)

    # Sort by score descending
    suggestions.sort(key=lambda s: s.score, reverse=True)
    return suggestions[:num_suggestions]


def create_smart_schedule(
    clip_path: str,
    title: str,
    description: str,
    hashtags: list[str],
    platforms: list[Platform],
    timezone_offset: int = -3,
) -> list[ScheduledPost]:
    """Create an intelligent schedule for posting a clip to multiple platforms.

    Automatically spaces out posts across platforms at optimal times.
    """
    scheduled = []
    start_from = datetime.now(timezone.utc)

    for platform in platforms:
        suggestions = suggest_optimal_times(
            platform=platform,
            num_suggestions=1,
            timezone_offset=timezone_offset,
            start_from=start_from,
        )

        if suggestions:
            best = suggestions[0]
            scheduled_time = datetime.fromisoformat(best.suggested_time)
        else:
            # Fallback: schedule 1 hour from now
            scheduled_time = datetime.now(timezone.utc) + timedelta(hours=1)

        post = ScheduledPost(
            id=uuid.uuid4().hex[:12],
            clip_path=clip_path,
            title=title,
            description=description,
            hashtags=hashtags,
            platform=platform,
            scheduled_time=scheduled_time,
        )

        add_scheduled_post(post)
        scheduled.append(post)

        # Move start_from forward to space out posts
        start_from = scheduled_time + timedelta(hours=2)

    return scheduled


def schedule_post_manual(
    clip_path: str,
    title: str,
    description: str,
    hashtags: list[str],
    platform: Platform,
    scheduled_time: datetime,
) -> ScheduledPost:
    """Manually schedule a post at a specific time."""
    post = ScheduledPost(
        id=uuid.uuid4().hex[:12],
        clip_path=clip_path,
        title=title,
        description=description,
        hashtags=hashtags,
        platform=platform,
        scheduled_time=scheduled_time,
    )

    add_scheduled_post(post)
    return post


async def execute_scheduled_posts() -> list[dict]:
    """Check and execute any posts that are due.

    This should be called periodically (e.g., every minute) by a background task.
    """
    now = datetime.now(timezone.utc)
    results = []

    for post in get_scheduled_posts():
        if post.status == PostStatus.SCHEDULED and post.scheduled_time <= now:
            post.status = PostStatus.PUBLISHING

            result = await publish_clip(
                platform=post.platform,
                clip_path=post.clip_path,
                title=post.title,
                description=post.description,
            )

            post.result = result
            post.status = result.status

            results.append({
                "post_id": post.id,
                "platform": post.platform.value,
                "status": result.status.value,
                "post_url": result.post_url,
                "error": result.error,
            })

    return results
