from django.urls import path

from exams.admin_api import activity_log, backups, hidden_questions, stats, user_analysis

urlpatterns = [
    path("admin/activity/", activity_log.ActivityLog.as_view()),
    path("admin/backups/", backups.BackupsView.as_view()),
    path("admin/backups/<str:stamp>/", backups.BackupView.as_view()),
    path("admin/backups/<str:stamp>/download/", backups.BackupDownloadView.as_view()),
    path("admin/hidden-questions/", hidden_questions.HiddenQuestions.as_view()),
    path("admin/stats/", stats.StatsView.as_view()),
    path("admin/user-analysis/", user_analysis.UserAnalysisList.as_view()),
    path("admin/user-analysis/<str:user_id>/", user_analysis.UserAnalysisDetail.as_view()),
]
