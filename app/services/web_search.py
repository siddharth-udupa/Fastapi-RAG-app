"""Fetch public search results from Tavily."""

import httpx
from pydantic import AnyHttpUrl, BaseModel, SecretStr, ValidationError

MAX_RESULTS = 5


class WebSearchUnavailable(RuntimeError):
    """Tavily could not return usable search results."""


class WebSearchResult(BaseModel):
    title: str
    url: AnyHttpUrl
    content: str
    published_date: str | None = None


class _TavilyResponse(BaseModel):
    results: list[WebSearchResult]


def search_web(query: str, api_key: SecretStr) -> list[WebSearchResult]:
    try:
        response = httpx.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {api_key.get_secret_value()}"},
            json={
                "query": query,
                "search_depth": "basic",
                "max_results": MAX_RESULTS,
                "include_answer": False,
                "include_raw_content": False,
                "include_published_date": True,
            },
            timeout=10.0,
        )
        response.raise_for_status()
        payload = _TavilyResponse.model_validate_json(response.content)
    except httpx.HTTPStatusError as exc:
        raise WebSearchUnavailable(f"Tavily returned HTTP {exc.response.status_code}") from None
    except (httpx.RequestError, ValidationError) as exc:
        raise WebSearchUnavailable(f"Tavily search failed ({type(exc).__name__})") from None

    return [result for result in payload.results if result.content.strip()][:MAX_RESULTS]
