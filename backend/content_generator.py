"""Content Generator: Auto-generate titles, descriptions, and hashtags for clips."""

from dataclasses import dataclass


@dataclass
class GeneratedContent:
    """Generated content for a clip."""
    title: str
    description: str
    hashtags: list[str]
    platform: str


# Platform-specific hashtag databases
PLATFORM_HASHTAGS = {
    "tiktok": {
        "viral": ["#fyp", "#foryou", "#foryoupage", "#viral", "#trending", "#xyzbca"],
        "video": ["#edit", "#clips", "#highlights", "#bestmoments", "#epicmoments"],
        "engagement": ["#duet", "#stitch", "#trend", "#challenge"],
    },
    "instagram": {
        "viral": ["#reels", "#reelsinstagram", "#instareels", "#viral", "#trending", "#explore"],
        "video": ["#video", "#clips", "#highlights", "#instagood", "#instadaily"],
        "engagement": ["#follow", "#like", "#share", "#comment", "#saveforlater"],
    },
    "youtube": {
        "viral": ["#shorts", "#youtubeshorts", "#viral", "#trending"],
        "video": ["#highlights", "#bestof", "#clips", "#compilation", "#epicmoments"],
        "engagement": ["#subscribe", "#like", "#share"],
    },
}

# Optimal title templates per platform
TITLE_TEMPLATES = {
    "tiktok": [
        "🔥 {title} — Os melhores momentos",
        "✨ {title} — Parte {part}",
        "😱 Você precisa ver isso! {title}",
        "💯 {title} — Momento épico",
        "🎬 {title} — Corte viral",
    ],
    "instagram": [
        "🎬 {title} — Destaques",
        "✨ Os melhores momentos de {title}",
        "🔥 {title} — Não perca!",
        "💫 {title} — Parte {part}",
        "📹 {title} — Clipe {part}",
    ],
    "youtube": [
        "{title} — Melhores Momentos #shorts",
        "{title} — Highlights Parte {part}",
        "Os MELHORES momentos de {title}",
        "{title} — Clipe Épico #{part}",
        "{title} — Cortes que você PRECISA ver",
    ],
}

# Description templates per platform
DESCRIPTION_TEMPLATES = {
    "tiktok": (
        "🎬 {title}\n"
        "⏱️ {time_range}\n"
        "📊 Score de relevância: {score}%\n\n"
        "Curte e segue pra mais! 🔥\n\n"
        "{hashtags}"
    ),
    "instagram": (
        "🎬 {title}\n\n"
        "⏱️ Trecho: {time_range}\n"
        "📐 Formato: {format_label}\n"
        "📊 Relevância: {score}%\n\n"
        "💬 O que acharam? Comenta aqui!\n"
        "📌 Salva pra ver depois\n\n"
        "{hashtags}"
    ),
    "youtube": (
        "🎬 {title}\n\n"
        "📋 Sobre este clipe:\n"
        "• Trecho: {time_range}\n"
        "• Formato: {format_label}\n"
        "• Score: {score}%\n\n"
        "👍 Gostou? Deixa o like e se inscreva!\n"
        "🔔 Ative o sininho para mais cortes!\n\n"
        "{hashtags}\n\n"
        "Gerado automaticamente por AutoCut AI"
    ),
}


def _format_time(seconds: float) -> str:
    """Format seconds into MM:SS."""
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{mins}:{secs:02d}"


def generate_content(
    video_title: str,
    platform: str,
    clip_index: int,
    start_time: float,
    end_time: float,
    score: float,
    format_label: str,
    aspect_ratio: str,
) -> GeneratedContent:
    """Generate title, description, and hashtags for a clip.

    Args:
        video_title: Original video title
        platform: Target platform (tiktok, instagram, youtube)
        clip_index: Index of the clip (0-based)
        start_time: Start time in seconds
        end_time: End time in seconds
        score: Relevance score (0-1)
        format_label: Human-readable format label
        aspect_ratio: Aspect ratio string (e.g., "9:16")
    """
    platform = platform.lower()
    if platform not in TITLE_TEMPLATES:
        platform = "tiktok"

    part = clip_index + 1
    time_range = f"{_format_time(start_time)} → {_format_time(end_time)}"
    score_pct = round(score * 100)

    # Select title template based on clip index for variety
    templates = TITLE_TEMPLATES[platform]
    template = templates[clip_index % len(templates)]
    title = template.format(title=video_title, part=part)

    # Build hashtags
    platform_tags = PLATFORM_HASHTAGS.get(platform, PLATFORM_HASHTAGS["tiktok"])
    hashtags = (
        platform_tags["viral"][:3]
        + platform_tags["video"][:2]
        + platform_tags["engagement"][:1]
    )

    # Build description
    desc_template = DESCRIPTION_TEMPLATES.get(platform, DESCRIPTION_TEMPLATES["tiktok"])
    description = desc_template.format(
        title=video_title,
        time_range=time_range,
        score=score_pct,
        format_label=format_label,
        hashtags=" ".join(hashtags),
    )

    return GeneratedContent(
        title=title,
        description=description,
        hashtags=hashtags,
        platform=platform,
    )


def generate_content_for_all_platforms(
    video_title: str,
    clip_index: int,
    start_time: float,
    end_time: float,
    score: float,
    format_label: str,
    aspect_ratio: str,
) -> dict[str, GeneratedContent]:
    """Generate content for all platforms at once."""
    platforms = ["tiktok", "instagram", "youtube"]
    result = {}
    for platform in platforms:
        result[platform] = generate_content(
            video_title=video_title,
            platform=platform,
            clip_index=clip_index,
            start_time=start_time,
            end_time=end_time,
            score=score,
            format_label=format_label,
            aspect_ratio=aspect_ratio,
        )
    return result
