"""Keep the private payment links away from bots (3 Dec 2026).

Payment links (/book/pay/..., including the ones emailed from the admin), the sales team's review links and payment
screenshots must never be crawled, indexed, cached, previewed or read by search engines or AI crawlers. Layers:

  1. robots.txt disallows these paths (core/seo_views.py) for every crawler.
  2. This middleware turns away anything that says it is a bot, crawler, AI fetcher, link previewer or script
     (Googlebot and Google's other agents, Bingbot, GPTBot, ClaudeBot, PerplexityBot, CCBot, WhatsApp / Slack
     previews, curl, python-requests...), and any request without a browser User-Agent: they get a bare 404 with no
     page, no title and nothing to index.
  3. Every response on these paths (pages, redirects, 404s) says noindex / nofollow / noarchive / nosnippet, is never
     cached anywhere (no-store, private) and sends no Referer, so the link never leaks to another site.
  4. The pages carry no canonical or Open Graph URL with the token in it (core/seo.py), and the payment pages only
     open for the booking's owner once signed in (bookings/payments.py), so even a bot that got through sees nothing.
"""
import re

from django.conf import settings
from django.http import HttpResponseNotFound

PRIVATE_PREFIXES = ("/book/pay/", "/book/review/", "/book/proof/")

BOT_UA = re.compile(
    r"bot\b|bot/|crawl|spider|scrap|slurp|preview|fetch|archiver|indexer|monitor|validator|checker|lighthouse|"
    r"google|bing|msnbot|yandex|baidu|duckduck|sogou|exabot|applebot|petal|seznam|naver|yeti|mojeek|qwant|"
    r"gpt|openai|chatgpt|claude|anthropic|perplexity|ccbot|cohere|bytespider|amazonbot|diffbot|youbot|meta-external|"
    r"facebookexternalhit|facebot|ia_archiver|twitterbot|linkedinbot|slackbot|discordbot|telegrambot|whatsapp|"
    r"skypeuripreview|embedly|pinterest|redditbot|tumblr|vkshare|w3c_|semrush|ahrefs|mj12|dotbot|dataforseo|screaming frog|"
    r"headless|phantomjs|puppeteer|playwright|selenium|python|curl|wget|httpie|libwww|perl|ruby|java/|okhttp|go-http|"
    r"node-fetch|axios|undici|httpx|aiohttp|scrapy|postman|insomnia|apache-httpclient|guzzle|php/",
    re.I,
)

NO_INDEX = "noindex, nofollow, noarchive, nosnippet, noimageindex, notranslate"


def is_private(path):
    return path.startswith(PRIVATE_PREFIXES)


def is_bot(user_agent):
    ua = (user_agent or "").strip()
    if not ua:
        return getattr(settings, "PRIVATE_LINKS_BLOCK_EMPTY_UA", True)
    return bool(BOT_UA.search(ua)) or "mozilla/" not in ua.lower()


def harden(response):
    response["X-Robots-Tag"] = NO_INDEX
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, private, max-age=0"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"
    response["Referrer-Policy"] = "same-origin"  # nothing to other sites ("no-referrer" would break the CSRF check)
    response["X-Frame-Options"] = "DENY"
    response["X-Content-Type-Options"] = "nosniff"
    return response


class PrivateLinksMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not is_private(request.path):
            return self.get_response(request)
        if is_bot(request.META.get("HTTP_USER_AGENT")):
            return harden(HttpResponseNotFound(b"", content_type="text/plain"))
        return harden(self.get_response(request))
