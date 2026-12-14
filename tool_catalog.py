"""Every Radar Lab tool the plugin offers, with the plans that have it and the inputs each plan accepts.

This is the single source of truth. `scripts/gen_tools.py` writes the Dify tool files from it, and the tools use it at
run time to drop inputs a plan does not accept and to refuse tools a plan does not have, without calling Radar Lab.

Matches the tool list Radar Lab's MCP server publishes (tools/list) on 14 Dec 2026. Radar Lab decides access on every
call; this file only makes the plugin's answers clearer.
"""

from dataclasses import dataclass, field

FREE, GLOBAL, BUSINESS = "free", "pro_global", "pro_business"
PRO = (GLOBAL, BUSINESS)
ALL = (FREE, GLOBAL, BUSINESS)

PLAN_NAMES = {
    FREE: "Radar Lab Free",
    GLOBAL: "Radar Lab Pro (no business connected)",
    BUSINESS: "Radar Lab Pro (business connected)",
}
PLANS_PAGE = "https://getradarlab.com/mcp"


@dataclass(frozen=True)
class Param:
    name: str
    label: str
    llm: str
    plans: tuple = ALL
    type: str = "string"  # string | number | select
    options: tuple = ()
    min: int | None = None
    max: int | None = None
    list_of: tuple = ()  # comma-separated list input; allowed values if not empty
    list_size: tuple = ()  # (min, max) items for a list input


@dataclass(frozen=True)
class RadarTool:
    name: str  # Radar Lab's MCP tool name
    file: str  # Dify tool name
    label: str
    human: str
    llm: str
    plans: tuple
    params: tuple = field(default_factory=tuple)
    # Plans where the tool needs at least one of these inputs (Radar refuses the call otherwise).
    needs_one_of: dict = field(default_factory=dict)


def _company(plans=ALL, needed=" Needed unless company_id is given."):
    return (
        Param("company", "Company", f'Company name or website, for example "Semrush" or "semrush.com".{needed}', plans),
        Param("company_id", "Company id", "Exact Radar company_id from an earlier Radar Lab answer.", plans),
    )


def _limit(plans, maximum, default, note=""):
    return Param("limit", "How many", f"How many results to return (1-{maximum}, default {default}).{note}", plans, "number", min=1, max=maximum)


def _cursor(plans):
    return Param("cursor", "Next page", "next_cursor or next_page value from an earlier answer, to see more.", plans)


_SCOPE = Param(
    "scope", "Scope",
    '"my_market": the newsletters that fit your business (default). "competitors": your competitors on file. Ignored when a company is named.',
    (BUSINESS,), "select", options=("my_market", "competitors"),
)

TOOLS: tuple[RadarTool, ...] = (
    # Free, Pro and Pro with a business
    RadarTool(
        "radar_brand_sponsorships", "brand_sponsorships", "Brand sponsorships",
        "Which newsletters a company has sponsored, with dates, repeats and proof.",
        "Which newsletters a company (brand) has sponsored, from Radar Lab's verified newsletter sightings: dates, how often, "
        "whether it came back and links to the issues. Pro adds every newsletter, prices, ad copy and momentum; Free shows a "
        "short summary with the 3 most recent newsletters.",
        ALL,
        (*_company(), _limit(PRO, 25, 15), _cursor(PRO)),
        {plan: ("company", "company_id") for plan in ALL},
    ),
    RadarTool(
        "radar_search_newsletters", "search_newsletters", "Search newsletters",
        "Find newsletters by keyword, market or similarity, optionally only ones that take sponsors.",
        "Search the newsletters Radar Lab tracks by keywords, market or (Pro) similarity to a newsletter, optionally only "
        "ones that take sponsors or (Pro) have a minimum subscriber count. Free returns up to 5 results; Pro returns more, "
        "with prices, how to book and sponsors seen.",
        ALL,
        (
            Param("keywords", "Keywords", 'One or two words in newsletter names or topics, for example "SEO" or "AI". Long phrases find little.'),
            Param("market", "Market", 'A Radar market name, for example "Marketing". An unknown name returns the list of markets.'),
            Param("similar_to", "Similar to", "A newsletter name, website or newsletter_id: finds newsletters in the same markets.", PRO),
            Param("takes_sponsors", "Takes sponsors",
                  '"yes": Radar has seen at least one sponsor. "repeat" (Pro): a brand came back for more. Default "any".',
                  ALL, "select", options=("any", "yes", "repeat")),
            Param("min_subscribers", "Minimum subscribers", "Only newsletters with at least this many subscribers on file.", PRO, "number", min=1),
            _limit(PRO, 25, 15),
        ),
        {plan: ("keywords", "market", "similar_to") for plan in ALL},
    ),
    RadarTool(
        "radar_newsletter_details", "newsletter_details", "Newsletter details",
        "Everything Radar Lab has on one newsletter: sponsors, frequency, trend and (Pro) prices and contacts.",
        "One newsletter in detail: markets, observed publishing frequency, sponsors observed, repeat rate and sponsor trend. "
        "Pro adds the full sponsor list, subscribers, price, how to book, contacts, proof links and, with a business "
        "connected, how well it fits that business. Accepts a name, website or newsletter_id.",
        ALL,
        (
            Param("newsletter", "Newsletter", 'Newsletter name or website, for example "Growth Memo" or "growth-memo.com".'),
            Param("newsletter_id", "Newsletter id", "Radar newsletter_id from an earlier Radar Lab answer."),
        ),
        {plan: ("newsletter", "newsletter_id") for plan in ALL},
    ),
    # Free only
    RadarTool(
        "radar_market_snapshot", "market_snapshot", "Market snapshot (Free)",
        "One market at a glance: how many brands advertise there and the most active and newest ones.",
        "Radar Lab Free only. One market at a glance, for example \"Marketing\" or \"AI\": how many brands Radar observed "
        "advertising there, the 5 most active in the last 90 days and the 5 newly observed in the last 30 days. Pro "
        "accounts use Brands in a market instead.",
        (FREE,),
        (Param("market", "Market", 'A Radar market name, for example "Marketing" or "AI". An unknown name returns the list of markets.', (FREE,)),),
        {FREE: ("market",)},
    ),
    # Pro, with or without a business
    RadarTool(
        "radar_market_sponsors", "market_sponsors", "Brands in a market (Pro)",
        "The most active and newest advertisers in a market, or in the newsletters that fit your business.",
        "Radar Lab Pro. Which brands advertise in a market (for example \"AI\" or \"Finance\"): the most active advertisers "
        "in the last 90 days and the brands newly observed in the last 30 days, with exact counts. With a business "
        "connected and no market, it covers the newsletters that fit that business and marks its competitors.",
        PRO,
        (
            Param("market", "Market", 'A Radar market name, for example "AI", "Marketing" or "Finance". Leave out (business connected only) for the newsletters that fit your business.', PRO),
            _limit(PRO, 30, 15),
        ),
        {GLOBAL: ("market",)},
    ),
    RadarTool(
        "radar_brand_events", "brand_events", "Brand events (Pro)",
        "When a brand's newsletter advertising changed: first seen, bursts, went quiet, came back.",
        "Radar Lab Pro. Moments when a brand's newsletter advertising changed: first seen, an ad burst (3+ newsletters in 7 "
        "days), went quiet, came back, or promoted an event, with dates, newsletters and proof links. Name a brand; with a "
        "business connected you can instead ask about your market or your competitors.",
        PRO,
        (
            _SCOPE,
            Param("event", "Event", "Only one kind of event. Default any.", PRO, "select",
                  options=("first_seen", "burst", "went_quiet", "came_back", "event", "any")),
            *_company(PRO, ""),
            Param("days", "Days", "Only events in the last this many days (1-365).", PRO, "number", min=1, max=365),
            _limit(PRO, 25, 15),
            _cursor(PRO),
        ),
        {GLOBAL: ("company", "company_id")},
    ),
    RadarTool(
        "radar_brand_mentions", "brand_mentions", "Brand mentions (Pro)",
        "Which newsletters wrote about a brand in their articles (not ads), with quotes and links.",
        "Radar Lab Pro. Brands newsletters wrote about in their articles, not their ads (last 90 days): issue counts, "
        "newsletters and the latest quote with a link. Name a brand; with a business connected you can instead see the "
        "most-mentioned brands in your market or your competitors' mentions.",
        PRO,
        (
            _SCOPE,
            *_company(PRO, ""),
            Param("days", "Days", "Only mentions in the last this many days (1-90). Default 30. Only for the market or competitors list; a named company always shows its last 90 days.", (BUSINESS,), "number", min=1, max=90),
            _limit((BUSINESS,), 25, 15, " Only for the market or competitors list; a named company always shows its last 90 days."),
            _cursor((BUSINESS,)),
        ),
        {GLOBAL: ("company", "company_id")},
    ),
    RadarTool(
        "radar_company_news", "company_news", "Company news (Pro)",
        "Funding, acquisitions and launches that newsletters reported about a company.",
        "Radar Lab Pro. Funding rounds, acquisitions and launches newsletters reported (last 90 days), with amounts and "
        "investors as written, how many newsletters reported it and a quote with a link. Name a company; with a business "
        "connected you can instead see the most widely reported news in your market.",
        PRO,
        (
            Param("kind", "Kind", 'Only this kind of news. Default "any".', PRO, "select", options=("funding", "acquisition", "launch", "any")),
            *_company(PRO, ""),
            Param("days", "Days", "Market view: only news in the last this many days (1-90). Default 30. Only for the market or competitors list; a named company always shows its last 90 days.", (BUSINESS,), "number", min=1, max=90),
            _limit((BUSINESS,), 25, 15, " Only for the market or competitors list; a named company always shows its last 90 days."),
            _cursor((BUSINESS,)),
        ),
        {GLOBAL: ("company", "company_id")},
    ),
    RadarTool(
        "radar_compare_brands", "compare_brands", "Compare brands (Pro)",
        "Two to four companies side by side: newsletters, overlap, activity and how each pitches.",
        "Radar Lab Pro. Two to four companies side by side on the same records: newsletters and placements observed, "
        "activity in the last 90 days and 12 months, shared and exclusive newsletters with overlap, repeat relationships, "
        "markets and how each pitches. Observed sponsorships only: no spend or ROI.",
        PRO,
        (Param("companies", "Companies", 'Two to four companies, comma-separated: names, websites or company_ids, for example "Attio, hubspot.com".',
               PRO, list_size=(2, 4)),),
        {plan: ("companies",) for plan in PRO},
    ),
    RadarTool(
        "radar_company_intelligence", "company_intelligence", "Company intelligence (Pro)",
        "One company's full profile: identity, sponsorship, signals, editorial coverage and evidence.",
        "Radar Lab Pro. One company's full profile in separate sections: identity, sponsorship, signals (events and news), "
        "editorial (articles that named it) and evidence (proof links and what Radar is missing). Observations only.",
        PRO,
        (
            *_company(PRO),
            Param("sections", "Sections", "Only these sections, comma-separated: identity, sponsorship, signals, editorial, evidence. Default all.",
                  PRO, list_of=("identity", "sponsorship", "signals", "editorial", "evidence"), list_size=(1, 5)),
            Param("days", "Days", "Window for signals: 30, 90 (default), 180 or 365.", PRO, "select", options=("30", "90", "180", "365")),
        ),
        {plan: ("company", "company_id") for plan in PRO},
    ),
    RadarTool(
        "radar_related_advertisers", "related_advertisers", "Related advertisers (Pro)",
        "Brands that sponsor the same newsletters as one brand, highest overlap first.",
        "Radar Lab Pro. Brands that sponsor the same newsletters as one brand (co-advertisers), highest overlap first, with "
        "shared newsletters, timing and markets. Co-advertising only: not a partnership or competitor list.",
        PRO,
        (*_company(PRO), _limit(PRO, 15, 10)),
        {plan: ("company", "company_id") for plan in PRO},
    ),
    # Pro with a business connected
    RadarTool(
        "radar_sponsor_picks", "sponsor_picks", "Best newsletters to sponsor (Pro, business)",
        "The newsletters Radar Lab recommends your business sponsor, best first, with why and how to book.",
        "Radar Lab Pro with a business connected. The newsletters Radar recommends that business sponsor, best first: why "
        "each fits, readers, subscribers and price, how to book and who to contact, past sponsors, competitors there and proof.",
        (BUSINESS,),
        (_limit((BUSINESS,), 40, 10),),
    ),
    RadarTool(
        "radar_competitor_gaps", "competitor_gaps", "Newsletters competitors use (Pro, business)",
        "Newsletters where your competitors advertise and you do not, plus similar untapped ones.",
        "Radar Lab Pro with a business connected. Newsletters where the business's competitors were observed and it was not "
        "(observed), then similar newsletters nobody like it has sponsored yet (inferred), with proof, readers, price and "
        "how to book.",
        (BUSINESS,),
        (_limit((BUSINESS,), 12, 8),),
    ),
    RadarTool(
        "radar_whats_new", "whats_new", "What's new (Pro, business)",
        "Recent changes for your business: new sponsors in your picks and brands moving in your market.",
        "Radar Lab Pro with a business connected. Recent changes Radar spotted for the business: new sponsors in its picks, "
        "newsletters becoming a better or worse fit, and brands (competitors marked) sponsoring in its market.",
        (BUSINESS,),
        (Param("days", "Days", "How many days back (1-90, default 14).", (BUSINESS,), "number", min=1, max=90),),
    ),
    RadarTool(
        "radar_fresh_finds", "fresh_finds", "Fresh finds (Pro, business)",
        "New newsletters found on the web for your business, with why they fit and how to pitch.",
        "Radar Lab Pro with a business connected. Newsletters Radar does not track yet, found on the web for the business "
        "(3 every Monday, Wednesday and Friday), newest first, each labelled proven, open or hidden gem, with why it fits, "
        "how to pitch and public contacts. Read-only; never starts new research.",
        (BUSINESS,),
        (
            Param("label", "Label", "Only one label: proven, open or hidden_gem. Default any.", (BUSINESS,), "select",
                  options=("proven", "open", "hidden_gem", "any")),
            Param("days", "Days", "Only finds delivered in the last this many days (1-365).", (BUSINESS,), "number", min=1, max=365),
            _limit((BUSINESS,), 25, 10),
            _cursor((BUSINESS,)),
        ),
    ),
    RadarTool(
        "radar_checkin", "checkin", "Check-in (Pro, business)",
        "A regular check-in: what changed, fresh finds, competitor gaps and 3 picks to contact this week.",
        "Radar Lab Pro with a business connected. A check-in made to be asked every few days: what changed since the last "
        "one, the latest Fresh finds, newsletters competitors used, and 3 picks to contact this week with what is needed "
        "to pitch. Read-only; the same check-in within 10 minutes returns the saved answer.",
        (BUSINESS,),
        (Param("days", "Days", "How many days of changes to include (1-30, default 7).", (BUSINESS,), "number", min=1, max=30),),
    ),
)

BY_NAME = {tool.name: tool for tool in TOOLS}
BY_FILE = {tool.file: tool for tool in TOOLS}
MARKER_TOOLS = {"radar_market_snapshot": FREE, "radar_sponsor_picks": BUSINESS}


def plan_from_tool_names(names: set[str]) -> str:
    """Which plan a connection has, from the tools Radar Lab lists for it."""
    if "radar_market_snapshot" in names:
        return FREE
    if "radar_sponsor_picks" in names:
        return BUSINESS
    return GLOBAL
