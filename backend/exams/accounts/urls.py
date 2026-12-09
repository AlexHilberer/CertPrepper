from django.urls import path

from exams.accounts import auth_views, oidc, user_admin

urlpatterns = [
    path("auth/config/", auth_views.ConfigView.as_view()),
    path("auth/csrf/", auth_views.CsrfView.as_view()),
    path("auth/login/", auth_views.LoginView.as_view()),
    path("auth/oidc/login/", oidc.login),
    path("auth/logout/", auth_views.LogoutView.as_view()),
    path("auth/me/", auth_views.MeView.as_view()),
    path("auth/profile/", auth_views.ProfileView.as_view()),
    path("auth/preferences/", auth_views.PreferencesView.as_view()),
    path("users/", user_admin.UserList.as_view()),
    path("users/<str:pk>/", user_admin.UserUpdate.as_view()),
]
