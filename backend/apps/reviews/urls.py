from django.urls import path

from backend.apps.reviews.api import moderate_review, reply_review, reviews

urlpatterns = [
    path("", reviews, name="review-list"),
    path("<uuid:review_id>/moderate/", moderate_review, name="review-moderate"),
    path("<uuid:review_id>/reply/", reply_review, name="review-reply"),
]
