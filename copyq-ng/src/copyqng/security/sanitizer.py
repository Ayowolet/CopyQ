"""URL sanitisation: strip tracking/analytics query parameters."""
from __future__ import annotations
from urllib.parse import urlparse, urlencode, parse_qs, urlunparse
import structlog

logger = structlog.get_logger(__name__)

# Known tracking parameter names (case-insensitive)
TRACKING_PARAMS: frozenset[str] = frozenset({
    # UTM
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    # Facebook
    "fbclid", "fb_action_ids", "fb_action_type", "fb_ref",
    # Google
    "gclid", "gclsrc", "dclid",
    # Others
    "ref", "referrer", "aff_id", "affiliate", "tracking", "track",
    "campaign", "source", "medium", "clickid", "click_id",
    "awin_id", "mc_cid", "mc_eid",  # Mailchimp
    "twclid",  # Twitter
    "li_fat_id",  # LinkedIn
})


class URLSanitizer:
    """Strips tracking parameters from URLs."""

    def __init__(self, extra_params: list[str] | None = None) -> None:
        self._params = TRACKING_PARAMS | frozenset(p.lower() for p in (extra_params or []))

    def sanitise(self, url: str) -> str:
        """Remove known tracking params. Returns the cleaned URL."""
        try:
            parsed = urlparse(url)
            if not parsed.query:
                return url
            # Parse query string preserving order
            qs = parse_qs(parsed.query, keep_blank_values=True)
            filtered = {k: v for k, v in qs.items() if k.lower() not in self._params}
            new_query = urlencode(filtered, doseq=True)
            cleaned = urlunparse(parsed._replace(query=new_query))
            if cleaned != url:
                logger.debug("url_sanitised", original=url, cleaned=cleaned)
            return cleaned
        except Exception:
            logger.warning("sanitise_failed", url=url)
            return url

    def sanitise_batch(self, urls: list[str]) -> list[str]:
        """Sanitise a list of URLs, returning a list of cleaned URLs."""
        return [self.sanitise(u) for u in urls]

    def extract_urls_and_sanitise(self, text: str) -> list[str]:
        """Find all URLs in text and sanitise each one."""
        import re
        pattern = re.compile(r'https?://[^\s<>"{}|\\^`\[\]]+')
        return [self.sanitise(m.group()) for m in pattern.finditer(text)]
