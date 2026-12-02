import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from backend.apps.observability.tracing import init_for  # noqa: E402

init_for("kramio-web")  # before the application loads its middleware (plan U2.5)
application = get_wsgi_application()
