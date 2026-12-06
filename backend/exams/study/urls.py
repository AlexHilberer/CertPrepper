from django.urls import path

from exams.study import overview
from exams.study.exam import views as exam_views
from exams.study.practice import views as practice_views
from exams.study.record import notes as notes_views
from exams.study.record import views as record_views

urlpatterns = [
    path("exams/<slug:slug>/overview/", overview.ExamOverviewView.as_view()),
    path("exams/<slug:slug>/progress/", practice_views.ProgressView.as_view()),
    path("exams/<slug:slug>/progress/answers/", practice_views.ProgressAnswersView.as_view()),
    path("exams/<slug:slug>/study/", record_views.StudyView.as_view()),
    path("exams/<slug:slug>/study/results/", record_views.StudyResultsView.as_view()),
    path("exams/<slug:slug>/study/tags/", record_views.StudyTagsView.as_view()),
    path("exams/<slug:slug>/study/tags/rename/", record_views.TagRenameView.as_view()),
    path("exams/<slug:slug>/study/marks/", record_views.StudyMarksView.as_view()),
    path("exams/<slug:slug>/study/hidden/", record_views.StudyHiddenView.as_view()),
    path("exams/<slug:slug>/study/notes/", notes_views.NotesView.as_view()),
    path("exams/<slug:slug>/study/notes/<int:number>/", notes_views.NoteView.as_view()),
    path("exams/<slug:slug>/study/<int:number>/", record_views.StudyQuestionView.as_view()),
    path("exams/<slug:slug>/exam/", exam_views.ExamStartView.as_view()),
    path("exams/<slug:slug>/attempts/", exam_views.AttemptListView.as_view()),
    path("exams/<slug:slug>/attempts/<str:attempt_id>/", exam_views.AttemptDetailView.as_view()),
]
