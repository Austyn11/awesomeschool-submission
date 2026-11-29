from django.urls import path

from . import api

urlpatterns = [
    path("", api.ExportJobCreateAPIView.as_view(), name="api-export-create"),
    path("<int:pk>/", api.ExportJobDetailAPIView.as_view(), name="api-export-detail"),
]
