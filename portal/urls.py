from django.urls import path

from . import views

app_name = "portal"

urlpatterns = [
    path("", views.CourseListPageView.as_view(), name="course-list"),
    path("courses/<slug:slug>/", views.CourseDetailPageView.as_view(), name="course-detail"),
]
