from scripts.chart_images import differences, images

COMPOSE = """
services:
  postgres:
    image: postgres:18.7
  rabbitmq:
    image: rabbitmq:4.4.1-management
  keycloak:
    image: "quay.io/keycloak/keycloak:26.8.2"
"""


def test_images_read_repository_and_version_without_variant():
    assert images(COMPOSE) == {
        "postgres": "18.7",
        "rabbitmq": "4.4.1",
        "quay.io/keycloak/keycloak": "26.8.2",
    }


def test_same_versions_with_another_variant_pass():
    values = "postgresql:\n  image: postgres:18.7\nrabbitmq:\n  image: rabbitmq:4.4.1-alpine\n"
    assert differences(COMPOSE, values) == []


def test_an_older_chart_version_is_reported():
    values = "postgresql:\n  image: postgres:18.6\n"
    assert differences(COMPOSE, values) == ["postgres: chart 18.6, compose.yaml 18.7"]


def test_an_image_missing_in_compose_is_reported():
    values = "mailpit:\n  image: axllent/mailpit:v1.34.0\n"
    assert differences(COMPOSE, values) == ["axllent/mailpit: in the chart, not in compose.yaml"]
