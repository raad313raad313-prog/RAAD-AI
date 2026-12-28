"""
RAAD AI - News API Routes
"""

from fastapi import APIRouter, Query, HTTPException
from app.news_collector import collect_news

router = APIRouter(prefix="/news", tags=["News"])


@router.get("/test")
def test_news_sources():
    """Test all configured RSS sources."""

    try:
        result = collect_news(limit_per_source=10)

        return {
            "status": "success",
            "message": "News source test completed",
            "total_articles": result["total"],
            "sources_checked": result["sources_checked"],
            "sources": result["sources"],
            "collected_at": result["collected_at"],
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"News collection failed: {str(error)[:300]}"
        )


@router.get("/latest")
def latest_news(
    limit: int = Query(default=20, ge=1, le=100)
):
    """Get latest collected news."""

    try:
        result = collect_news(limit_per_source=limit)

        return {
            "status": "success",
            "total": result["total"],
            "articles": result["articles"][:limit],
            "sources": result["sources"],
            "collected_at": result["collected_at"],
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to collect news: {str(error)[:300]}"
        )
