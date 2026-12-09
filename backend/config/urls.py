from django.urls import include, path

# Everything lives under /api: a front proxy forwards only that prefix to this app.
urlpatterns = [path("api/", include("exams.urls"))]
