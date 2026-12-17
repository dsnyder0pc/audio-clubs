from pathlib import Path

from django.conf import settings
from django.urls import include, path, re_path

urlpatterns = [path("api/", include("club.urls"))]

if settings.DEBUG:
    # Local development only: serve the pages as Nginx does on the server. The public site's pages are
    # built into MEDIA_ROOT/site (manage.py build_site); the apps come from the repo.
    from django.views.static import serve

    ROOT = Path(settings.BASE_DIR).parent
    SITE = settings.MEDIA_ROOT / "site"
    urlpatterns += [
        re_path(r"^(?P<path>(sc|members)/)$", lambda r, path: serve(r, path + "index.html", document_root=ROOT)),
        re_path(r"^(?P<path>([\w-]+/?)?)$", lambda r, path: serve(r, (path.rstrip("/") + "/" if path else "") + "index.html", document_root=SITE)),
        re_path(r"^files/(?P<path>(docs|covers|pictures)/[\w.-]+)$", serve, {"document_root": settings.MEDIA_ROOT / "files"}),
        re_path(r"^privacy\.html$", lambda r: serve(r, "privacy.html", document_root=ROOT)),
        re_path(r"^(?P<path>(assets|vendor)/.+)$", serve, {"document_root": ROOT}),
        re_path(r"^(?P<path>switch\.js|site\.css)$", serve, {"document_root": ROOT}),  # the logo's panel
        re_path(r"^(?P<path>(sc|members)/(app\.css|js/[\w-]+\.js)|common/[\w-]+\.(js|css))$", serve, {"document_root": ROOT}),
        re_path(r"^newsletters/(?P<path>[\w-]+\.pdf)$", serve, {"document_root": settings.MEDIA_ROOT / "newsletters"}),
    ]
