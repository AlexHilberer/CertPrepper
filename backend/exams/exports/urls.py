from django.urls import path

from exams.exports import service, views

urlpatterns = [
    path("exams/<slug:slug>/exports/", views.ExamExports.as_view()),
    path("exams/<slug:slug>/exports/refresh/", views.ExamExportRefresh.as_view()),
    path("admin/exports/", views.AdminExports.as_view()),
    path("admin/exports/<slug:slug>/<str:key>/fingerprint/", views.ExportFingerprint.as_view()),
    path("admin/exports/refresh/", views.AdminExportsRefresh.as_view()),
    path("export-service/next/", service.NextRequest.as_view()),
    path("export-service/done/", service.Done.as_view()),
    path("export-service/records/<slug:slug>/<str:key>/", service.RecordChanges.as_view()),
    path("export-service/pdf/<slug:provider>/<slug:slug>/<str:key>/", service.Pdf.as_view()),
]
