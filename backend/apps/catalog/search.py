"""Product search with typo tolerance and ranking (plan U2.9).

Used by the storefront (`q`) and the panel product list (`search`):

- Polish letters and case do not matter: PostgreSQL's `unaccent` and `lower` on both sides
  ("zolta" finds "Żółta").
- Typos: trigram word similarity from `pg_trgm` ("kawa etiopa" finds "Kawa Etiopia").
- Ranking: an exact SKU first, then a name equal to the query, a name that starts with it,
  a name that contains it, then the closest names by similarity; a match only in the
  description comes last.

Queries are scoped to one store or organization before the search, so no trigram index
is needed for catalogs of a few thousand products.
"""

from __future__ import annotations

from django.contrib.postgres.search import TrigramWordSimilarity
from django.db.models import (
    Case,
    Exists,
    F,
    FloatField,
    Func,
    OuterRef,
    Q,
    QuerySet,
    TextField,
    Value,
    When,
)
from django.db.models.functions import Coalesce, Lower

from backend.apps.catalog.models import ProductVariant

MAX_QUERY_LENGTH = 200
# Word similarity from 0 to 1. 0.45 accepts one or two wrong letters in a word of five or
# more letters, and refuses unrelated words.
SIMILARITY = 0.45
# Shorter queries match only as text inside the name, SKU or description.
MIN_FUZZY_LENGTH = 4


class Unaccent(Func):
    function = "unaccent"
    output_field = TextField()


def normalized(expression):
    """Lower case without accents (Ł → l, ż → z), in SQL."""
    return Unaccent(Lower(expression))


def search_products(queryset: QuerySet, query: str, *, extra_text: Q | None = None) -> QuerySet:
    """Products that match `query`, annotated with `search_rank` (higher is better).

    `extra_text` adds more plain matches (the panel also searches the slug).
    """
    query = " ".join(query.split())[:MAX_QUERY_LENGTH]
    term = normalized(Value(query))
    sku = ProductVariant.objects.filter(
        product=OuterRef("pk"), status=ProductVariant.Status.ACTIVE, sku__iexact=query
    )
    queryset = queryset.annotate(
        search_name=normalized(F("name")),
        search_description=normalized(F("description")),
        search_term=term,
        search_sku=Exists(sku),
        search_similarity=TrigramWordSimilarity(term, normalized(F("name"))),
    )
    contains_name = Q(search_name__contains=F("search_term"))
    contains_description = Q(search_description__contains=F("search_term"))
    matches = Q(search_sku=True) | contains_name | contains_description
    if len(query) >= MIN_FUZZY_LENGTH:
        matches |= Q(search_similarity__gte=SIMILARITY)
    if extra_text is not None:
        matches |= extra_text
    return queryset.filter(matches).annotate(
        search_rank=Case(
            When(search_sku=True, then=Value(5.0)),
            When(search_name=F("search_term"), then=Value(4.0)),
            When(search_name__startswith=F("search_term"), then=Value(3.0)),
            When(contains_name, then=Value(2.0)),
            default=Value(0.0),
            output_field=FloatField(),
        )
        + Coalesce(F("search_similarity"), Value(0.0), output_field=FloatField())
    )
