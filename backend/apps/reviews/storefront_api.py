"""Reviews on the storefront: published reviews and the signed-in buyer's own (plan U3.11)."""

from django.core.paginator import Paginator
from django.http import JsonResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers

from backend.apps.buyers import oidc
from backend.apps.catalog.models import Product
from backend.apps.openapi import errors
from backend.apps.reviews.models import Review
from backend.apps.reviews.services import (
    ReviewError,
    distribution,
    purchase,
    submit,
    summaries,
)
from backend.apps.security.ratelimit import rate_limit
from backend.apps.security.storefront import storefront_api
from backend.apps.stores.models import Store

PAGE_SIZE = 10


class PublicReviewSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    author_name = serializers.CharField(help_text="Empty: the buyer gave no name")
    rating = serializers.IntegerField()
    title = serializers.CharField()
    body = serializers.CharField()
    verified = serializers.BooleanField(help_text="Always true: only buyers can review")
    created_at = serializers.DateTimeField()
    reply = serializers.CharField(help_text="The store's answer; empty when none")
    replied_at = serializers.DateTimeField(allow_null=True)


class OwnReviewSerializer(serializers.Serializer):
    rating = serializers.IntegerField()
    title = serializers.CharField()
    body = serializers.CharField()
    status = serializers.ChoiceField(choices=Review.Status.choices)
    rejection_reason = serializers.CharField()


class ReviewViewerSerializer(serializers.Serializer):
    signed_in = serializers.BooleanField()
    can_review = serializers.BooleanField(
        help_text="Signed in, received the product, and no review waiting or published"
    )
    review = OwnReviewSerializer(allow_null=True)


class ProductReviewsSerializer(serializers.Serializer):
    average = serializers.DecimalField(max_digits=2, decimal_places=1, allow_null=True)
    count = serializers.IntegerField()
    distribution = serializers.DictField(
        child=serializers.IntegerField(), help_text="Stars ('5' to '1') to count"
    )
    page = serializers.IntegerField()
    pages = serializers.IntegerField()
    results = PublicReviewSerializer(many=True)
    viewer = ReviewViewerSerializer()


class ReviewSubmitSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    title = serializers.CharField(max_length=120)
    body = serializers.CharField(max_length=2000)


def _product(store_id, product_id):
    store = Store.objects.filter(pk=store_id, status=Store.Status.ACTIVE).first()
    if store is None:
        return None
    return Product.objects.filter(
        pk=product_id,
        store=store,
        organization_id=store.organization_id,
        status=Product.Status.ACTIVE,
    ).first()


def _own(review):
    if review is None:
        return None
    return {
        "rating": review.rating,
        "title": review.title,
        "body": review.body,
        "status": review.status,
        "rejection_reason": review.rejection_reason,
    }


def _viewer(request, product):
    buyer = oidc.current_buyer(request)
    if buyer is None:
        return {"signed_in": False, "can_review": False, "review": None}
    own = Review.objects.filter(product=product, buyer=buyer).first()
    open_review = own is not None and own.status != Review.Status.REJECTED
    can_review = not open_review and purchase(buyer, product) is not None
    return {"signed_in": True, "can_review": can_review, "review": _own(own)}


@extend_schema(
    methods=["GET"],
    parameters=[OpenApiParameter("page", int)],
    responses={200: ProductReviewsSerializer, **errors(404)},
    summary="Published reviews of a product and the signed-in buyer's own",
    tags=["storefront"],
)
@extend_schema(
    methods=["POST"],
    request=ReviewSubmitSerializer,
    responses={201: OwnReviewSerializer, **errors(400, 401, 403, 404, 409, 429)},
    summary="Review a product you received (it waits for the store's approval)",
    tags=["storefront"],
)
@storefront_api(["GET", "POST"])
@rate_limit("sensitive")
def product_reviews(request, store_id, product_id):
    product = _product(store_id, product_id)
    if product is None:
        return JsonResponse({"detail": "Product not found."}, status=404)
    if request.method == "POST":
        buyer = oidc.current_buyer(request)
        if buyer is None:
            return JsonResponse({"detail": "Sign in first."}, status=401)
        serializer = ReviewSubmitSerializer(data=request.data)
        if not serializer.is_valid():
            return JsonResponse(serializer.errors, status=400)
        try:
            review = submit(buyer, product, **serializer.validated_data)
        except ReviewError as error:
            return JsonResponse({"detail": str(error)}, status=error.status)
        return JsonResponse(OwnReviewSerializer(_own(review)).data, status=201)

    published = Review.objects.filter(product=product, status=Review.Status.APPROVED).order_by(
        "-created_at", "id"
    )
    paginator = Paginator(published, PAGE_SIZE)
    try:
        page_number = max(int(request.GET.get("page", "1")), 1)
    except ValueError:
        page_number = 1
    page = paginator.get_page(page_number)
    summary = summaries([product.id])[str(product.id)]
    data = {
        **summary,
        "distribution": distribution(product),
        "page": page.number,
        "pages": paginator.num_pages,
        "results": [
            {
                "id": review.id,
                "author_name": review.author_name,
                "rating": review.rating,
                "title": review.title,
                "body": review.body,
                "verified": True,
                "created_at": review.created_at,
                "reply": review.reply,
                "replied_at": review.replied_at,
            }
            for review in page.object_list
        ],
        "viewer": _viewer(request, product),
    }
    response = JsonResponse(ProductReviewsSerializer(data).data)
    response["Cache-Control"] = "private, no-cache"  # the viewer part is personal
    return response
