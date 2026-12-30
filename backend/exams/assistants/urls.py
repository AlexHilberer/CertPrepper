from django.urls import path

from exams.assistants.mcp_data import connections
from exams.assistants.question_helper import views as question_helper_views

urlpatterns = [
    path("auth/assistants/", connections.Assistants.as_view()),
    path("auth/assistants/<str:client_id>/", connections.AssistantDetail.as_view()),
    path("helper/turn/", question_helper_views.QuestionHelperTurn.as_view()),
    path("exams/<slug:slug>/helper/turn/", question_helper_views.QuestionHelperTurn.as_view()),
]
