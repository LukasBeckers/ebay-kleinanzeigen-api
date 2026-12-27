"""Pure URL-construction helpers for Kleinanzeigen search pages.

Kept free of Playwright / async / side effects so it's trivially unit-testable.
"""
from urllib.parse import urlencode, urlsplit

BASE_URL = "https://www.kleinanzeigen.de"

# Characters that start a new path segment, a query, or a different URL.
# Braces are allowed: a later check rejects an extra ``{page}`` slot, and
# attribute values may contain them without being read as format fields.
_STRUCTURAL = set("/\\?#%\x00@+ \t\r\n:")

# Server-side sort options exposed by kleinanzeigen.de as query parameters.
# Confirmed by inspecting the live site's ``<ul id="sortingField-selector-list">``
# dropdown values.  ``None`` / ``"newest"`` is the site's default
# (``SORTING_DATE``) and emits no query parameter, so the URL stays
# byte-identical to what the builder produced before sort existed.
SORT_TOKENS: dict[str | None, str | None] = {
    None: None,
    "newest": None,
    "price_asc": "PRICE_AMOUNT",
    "price_desc": "PRICE_AMOUNT_DESC",
    "distance_asc": "DISTANCE",
}


def _price_path(min_price: int | None, max_price: int | None) -> str:
    if min_price is None and max_price is None:
        return ""
    lo = "" if min_price is None else str(min_price)
    hi = "" if max_price is None else str(max_price)
    return f"/preis:{lo}:{hi}"


def _sort_param(sort: str | None) -> str | None:
    if sort not in SORT_TOKENS:
        raise ValueError(
            f"unknown sort {sort!r}; allowed: {sorted(k for k in SORT_TOKENS if k)}"
        )
    return SORT_TOKENS[sort]


def _path_token(value: str, label: str, *, allow_empty: bool = False) -> str:
    """Keep one value inside a single Kleinanzeigen path token."""
    if not isinstance(value, str) or (value == "" and not allow_empty):
        raise ValueError(f"invalid {label}")
    if value in {".", ".."} or ".." in value or any(ch in value for ch in _STRUCTURAL):
        raise ValueError(f"invalid {label}")
    return value


def listing_detail_url(listing_id: str) -> str:
    """Detail URL for one listing id. The id stays a single path segment."""
    _path_token(listing_id, "listing id")
    return f"{BASE_URL}/s-anzeige/{listing_id}"


def listing_url_from_card_href(href: object) -> str | None:
    """Listing URL for a search-card ``data-href``.

    The attribute is copied from the results page. Joining it onto the
    origin is safe only when it is a single ``/s-anzeige/`` path. A value
    that does not start with ``/`` is parsed as userinfo, and the host
    becomes the name after ``@``.
    """
    if not isinstance(href, str) or not href.startswith("/") or href.startswith("//"):
        return None
    if any(ord(ch) < 32 or ch in "@\\" for ch in href):
        return None
    if not href.startswith("/s-anzeige/"):
        return None
    segments = [segment for segment in href.split("?", 1)[0].split("#", 1)[0].split("/") if segment]
    if any(segment in {".", ".."} for segment in segments):
        return None
    url = f"{BASE_URL}{href}"
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().rstrip(".")
    if (
        parts.scheme != "https"
        or host != "www.kleinanzeigen.de"
        or parts.username is not None
        or parts.password is not None
        or parts.port not in (None, 443)
    ):
        return None
    return url


def _attribute_suffix(attribute_filters: dict[str, str] | None) -> str:
    """Encode category-specific filters as ``+key:value`` segments.

    Kleinanzeigen.de appends these directly to the ``/c<id>`` segment.
    Verified live against the motorcycles category (c305):

    * **Enum** (single value): ``+motorraeder_roller.type_s:motorrad``
    * **Range**: ``+motorraeder_roller.km_i:<min>,<max>`` (comma separator,
      either side may be the empty string for an open bound).  Note: the
      site's JS treats ``min=0`` as "no minimum" and drops the filter; the
      caller must emit an empty string, not ``"0"``, for an open lower bound.
    * **Multiple filters** chain with more ``+`` separators.

    Returns the suffix (e.g. ``"+key1:val1+key2:val2"``) or ``""``.
    """
    if not attribute_filters:
        return ""
    parts: list[str] = []
    for key, value in attribute_filters.items():
        safe_key = _path_token(key, "attribute filter")
        safe_value = _path_token(value, "attribute filter", allow_empty=True)
        parts.append(f"+{safe_key}:{safe_value}")
    return "".join(parts)


def build_search_url_template(
    *,
    query: str | None = None,
    location: str | None = None,
    radius: int | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    category: str | None = None,
    sort: str | None = None,
    attribute_filters: dict[str, str] | None = None,
) -> str:
    """Return a URL with a literal ``{page}`` placeholder for the page number.

    Two URL shapes, matching what kleinanzeigen.de actually serves today:

    * **No category** — same shape as a category URL, with Kleinanzeigen's
      all-categories suffix ``k0`` instead of ``c<id>``:
      ``/s-/preis:MIN:MAX/seite:{page}/k0?keywords=&locationStr=&radius=&sortingField=...``
    * **With category** — slug + price + seite + ``cNNN`` suffix.
      Kleinanzeigen requires a slug segment before ``/c<id>``; any non-empty
      slug resolves via the ``cNNN`` id, so we use ``/s-`` as a placeholder.
      Putting ``/c<id>`` at the end (not in the middle) is what makes the
      category actually apply:
      ``/s-/preis:MIN:MAX/seite:{page}/c<id>?locationStr=&radius=&keywords=&sortingField=...``

    The previous format ``/cNNN/s-seite:{page}?…`` silently dropped the category
    (returned a generic location feed). The category-free form
    ``/preis:…/s-seite:{page}?keywords=…`` no longer renders ``#srchrslt-adtable``
    (listings sit in a JSON blob only). The empty-page ready check then treats
    that document as a successful search with zero cards. ``/k0`` is the page
    that still contains ``article[data-adid]``.

    Sort is applied via the ``sortingField`` **query parameter** (verified by
    inspecting the site's own dropdown markup; the path-slug ``/sortierung:``
    form looks valid but kleinanzeigen ignores it server-side and falls back
    to default newest-first).  ``sort=None`` (or ``"newest"``) emits no
    ``sortingField`` parameter at all so the URL stays byte-identical to what
    the builder produced before sort existed.

    ``attribute_filters`` is a dict of category-specific filters appended to
    the ``/c<id>`` segment as ``+key:value`` (see ``_attribute_suffix``).  It
    requires ``category`` to be set; kleinanzeigen.de silently drops the
    segments otherwise.
    """
    if attribute_filters and not category:
        raise ValueError(
            "attribute_filters require category — kleinanzeigen.de only honors "
            "+key:value segments when appended to /c<id>"
        )

    price = _price_path(min_price, max_price)
    attr_suffix = _attribute_suffix(attribute_filters)

    cat = ""
    if category:
        _path_token(category, "category")
        cat = category.lstrip("c")
        if cat:
            _path_token(cat, "category")
    if cat:
        path = f"/s-{price}/seite:{{page}}/c{cat}{attr_suffix}"
    else:
        # ``k0`` is "every category". ``/s-seite:`` is a dead path: no ad table.
        path = f"/s-{price}/seite:{{page}}/k0"

    params: dict[str, str] = {}
    if query:
        params["keywords"] = query
    if location:
        params["locationStr"] = location
    if radius:
        params["radius"] = str(radius)
    sort_value = _sort_param(sort)
    if sort_value:
        params["sortingField"] = sort_value

    qs = f"?{urlencode(params)}" if params else ""
    return f"{BASE_URL}{path}{qs}"


_PAGE_PLACEHOLDER = "{page}"


def substitute_page(template: str, page: int) -> str:
    """Fill the single ``{page}`` slot without interpreting other braces.

    Category ids and attribute filters are copied into the same string.
    ``str.format`` would treat braces in those values as fields and read
    attributes off the page number.
    """
    if isinstance(page, bool) or not isinstance(page, int) or page < 1:
        raise ValueError("page must be a positive integer")
    if template.count(_PAGE_PLACEHOLDER) != 1:
        raise ValueError("search url must contain exactly one page placeholder")
    return template.replace(_PAGE_PLACEHOLDER, str(page), 1)


def build_search_url(page: int, **kwargs) -> str:
    """Convenience: build a concrete URL for a specific page number."""
    return substitute_page(build_search_url_template(**kwargs), page)
