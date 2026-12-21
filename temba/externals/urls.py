from django.urls import re_path

from .views import GetExternalTypes

urlpatterns = [
    re_path(r"^externals/(?P<slug>[^/.]+)/actions", GetExternalTypes.as_view(), name="actions"),
]
