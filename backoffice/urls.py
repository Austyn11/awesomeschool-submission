from django.urls import path

from . import views

app_name = "backoffice"

urlpatterns = [
    path("", views.ApplicationListPageView.as_view(), name="application-list"),
    path(
        "applications/<int:pk>/",
        views.ApplicationDetailPageView.as_view(),
        name="application-detail",
    ),
]
