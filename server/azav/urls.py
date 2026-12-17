from pathlib import Path

from django.conf import settings
from django.urls import include, path, re_path

urlpatterns = [path("api/", include("club.urls"))]

if settings.DEBUG:
    # Local development only: serve the two pages from the repo root, as Nginx does on the server.
    from django.views.static import serve

    ROOT = Path(settings.BASE_DIR).parent
    urlpatterns += [
        re_path(r"^(?P<path>((sc|members)/)?)$", lambda r, path: serve(r, path + "index.html", document_root=ROOT)),
        re_path(r"^(?P<path>(assets|vendor)/.+)$", serve, {"document_root": ROOT}),
        re_path(r"^(?P<path>switch\.js|site\.css)$", serve, {"document_root": ROOT}),  # the logo's panel
        re_path(r"^(?P<path>(sc|members)/(app\.css|js/[\w-]+\.js)|common/[\w-]+\.(js|css))$", serve, {"document_root": ROOT}),
        re_path(r"^newsletters/(?P<path>[\w-]+\.pdf)$", serve, {"document_root": settings.MEDIA_ROOT / "newsletters"}),
    ]
