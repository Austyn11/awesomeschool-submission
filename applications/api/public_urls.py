from django.urls import path

from . import public

urlpatterns = [
    path("", public.ApplicationCreateAPIView.as_view(), name="api-application-create"),
]
