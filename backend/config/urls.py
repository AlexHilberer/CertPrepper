from django.urls import include, path

from exams.accounts import oidc

# Everything lives under /api: a front proxy forwards only that prefix to this app. The sign-in callback is the
# one route outside it, because an identity provider has the callback address registered as it is.
urlpatterns = [
    path("api/", include("exams.urls")),
    path("oidc/callback/", oidc.callback),
]
