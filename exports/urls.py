from django.urls import path

from . import api

urlpatterns = [
    path("", api.ExportJobCreateAPIView.as_view(), name="api-export-create"),
]
