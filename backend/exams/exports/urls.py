from django.urls import path

from exams.exports import views

urlpatterns = [
    path("exams/<slug:slug>/exports/", views.ExamExports.as_view()),
    path("exams/<slug:slug>/exports/refresh/", views.ExamExportRefresh.as_view()),
    path("admin/exports/", views.AdminExports.as_view()),
    path("admin/exports/<slug:slug>/<str:key>/fingerprint/", views.ExportFingerprint.as_view()),
    path("admin/exports/refresh/", views.AdminExportsRefresh.as_view()),
]
