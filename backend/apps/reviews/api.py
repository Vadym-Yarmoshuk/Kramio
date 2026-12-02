"""Review moderation in the panel (plan U3.11)."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from backend.apps.openapi import errors, paginated
from backend.apps.reviews.models import Review
from backend.apps.reviews.services import ReviewError, moderate, set_reply
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import tenant_permissions


class ReviewSerializer(serializers.ModelSerializer):
    product_id = serializers.UUIDField()
    product_name = serializers.CharField(source="product.name")
    store_name = serializers.CharField(source="store.name")

    class Meta:
        model = Review
        fields = (
            "id",
            "product_id",
            "product_name",
            "store_name",
            "author_name",
            "rating",
            "title",
            "body",
            "status",
            "rejection_reason",
            "reply",
            "replied_at",
            "moderated_at",
            "created_at",
        )


class ModerationSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=("approve", "reject"))
    reason = serializers.CharField(
        max_length=255, required=False, allow_blank=True, help_text="Required to reject."
    )


class ReplySerializer(serializers.Serializer):
    reply = serializers.CharField(
        max_length=2000, allow_blank=True, help_text="Empty removes the answer."
    )


class ReviewPagination(PageNumberPagination):
    page_size = 25


def _reviews(request):
    return Review.objects.for_tenant(current_tenant(request)).select_related("product", "store")


@extend_schema(
    parameters=[
        OpenApiParameter("status", str, enum=Review.Status.values),
        OpenApiParameter("store_id", str),
        OpenApiParameter("page", int),
    ],
    responses={200: paginated("PaginatedReviewList", ReviewSerializer), **errors(400)},
    summary="Reviews of the organization's products, newest first",
)
@api_view(["GET"])
@permission_classes(tenant_permissions())
def reviews(request):
    queryset = _reviews(request)
    status = request.query_params.get("status")
    if status:
        if status not in Review.Status.values:
            return Response({"status": "Unknown status."}, status=400)
        queryset = queryset.filter(status=status)
    if request.query_params.get("store_id"):
        queryset = queryset.filter(store_id=request.query_params["store_id"])
    paginator = ReviewPagination()
    page = paginator.paginate_queryset(queryset.order_by("-created_at", "id"), request)
    return paginator.get_paginated_response(ReviewSerializer(page, many=True).data)


@extend_schema(
    request=ModerationSerializer,
    responses={200: ReviewSerializer, **errors(400, 403, 404)},
    summary="Publish or reject a review (the buyer sees the reason)",
)
@api_view(["POST"])
@permission_classes(tenant_permissions(Capability.MANAGE_CATALOG))
def moderate_review(request, review_id):
    review = _reviews(request).filter(id=review_id).first()
    if review is None:
        return Response({"detail": "Review not found."}, status=404)
    serializer = ModerationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        moderate(
            review,
            approve=serializer.validated_data["action"] == "approve",
            reason=serializer.validated_data.get("reason", ""),
            actor=request.user,
        )
    except ReviewError as error:
        return Response({"reason": str(error)}, status=400)
    return Response(ReviewSerializer(review).data)


@extend_schema(
    request=ReplySerializer,
    responses={200: ReviewSerializer, **errors(400, 403, 404)},
    summary="Answer a review publicly (empty removes the answer)",
)
@api_view(["PATCH"])
@permission_classes(tenant_permissions(Capability.MANAGE_CATALOG))
def reply_review(request, review_id):
    review = _reviews(request).filter(id=review_id).first()
    if review is None:
        return Response({"detail": "Review not found."}, status=404)
    serializer = ReplySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    set_reply(review, serializer.validated_data["reply"])
    return Response(ReviewSerializer(review).data)
