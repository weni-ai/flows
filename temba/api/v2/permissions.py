from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.permissions import BasePermission
from weni.internal.models import Project

from django.contrib.auth import get_user_model
from django.core import exceptions as django_exceptions

from temba.api.v2.validators import LambdaURLValidator
from temba.orgs.models import Org, OrgRole


class IsUserInOrg(BasePermission):
    """
    Permission that ensures the authenticated user belongs to the organization consulted via project_uuid.
    Expects project UUID to be present in request query params or body.

    Side-effect: on success, attaches:
      - request.project_uuid (str)
      - request.org (Org)

    Missing project UUID is left to the view (legacy 400 payloads). An unknown
    UUID, or a query/body/token disagreement, is denied (no fail-open).
    """

    PROJECT_UUID_QUERY_KEYS = ("project_uuid", "project")
    PROJECT_UUID_BODY_KEYS = ("project_uuid", "project")

    # None means any explicit org role. Subclasses set a tuple of OrgRole.
    allowed_roles = None

    def _iter_project_uuid_candidates(self, request, view):
        existing = getattr(request, "project_uuid", None)
        if existing:
            yield existing

        query_params = getattr(request, "query_params", None) or {}
        data = getattr(request, "data", None) or {}

        for k in self.PROJECT_UUID_QUERY_KEYS:
            v = query_params.get(k)
            if v:
                yield v
        for k in self.PROJECT_UUID_BODY_KEYS:
            v = data.get(k)
            if v:
                yield v

    def _get_project_uuid(self, request, view):
        candidates = [str(v) for v in self._iter_project_uuid_candidates(request, view) if v]
        if not candidates:
            return None
        unique = set(candidates)
        if len(unique) > 1:
            return False  # sentinel: mismatch
        return candidates[0]

    def _get_user_for_membership_check(self, request):
        """
        Prefer request.user if it's a real Django user. Fall back to lookup by email for
        cases where auth backends may yield a lightweight user object.
        """
        user = getattr(request, "user", None)
        if user is None:
            return None

        if getattr(user, "id", None):
            return user

        email = getattr(user, "email", None)
        if not email:
            return None

        User = get_user_model()
        try:
            return User.objects.get(email=email)
        except User.DoesNotExist:
            return None

    def has_permission(self, request, view):
        project_uuid = self._get_project_uuid(request, view)
        if project_uuid is False:
            return False
        if not project_uuid:
            # Let the view return its own legacy error response (400)
            return True

        try:
            org = Org.objects.get(proj_uuid=project_uuid)
        except (Org.DoesNotExist, django_exceptions.ValidationError, ValueError):
            return False

        user = self._get_user_for_membership_check(request)
        if not user:
            return False

        if not self._user_is_allowed(org, user):
            return False

        setattr(request, "org", org)
        setattr(request, "project_uuid", str(org.proj_uuid))
        return True

    def _user_is_allowed(self, org, user) -> bool:
        if not self.allowed_roles:
            return org.has_user(user)
        return org.get_users(roles=list(self.allowed_roles)).filter(id=user.id).exists()


class IsProjectMemberWithProjectUUID(IsUserInOrg):
    """
    Membership in the org of the project named by one required project_uuid query parameter. The project is resolved
    through the unique Project.project_uuid, not the nullable Org.proj_uuid mirror. A missing, repeated, malformed,
    unknown or foreign project is the same denial, so a caller cannot learn whether a project exists.
    """

    def has_permission(self, request, view):
        if not getattr(request.user, "is_authenticated", False):
            return False

        values = request.query_params.getlist("project_uuid")
        if len(values) != 1 or not values[0].strip():
            return False

        project_uuid = self._get_project_uuid(request, view)
        if not project_uuid:
            return False

        try:
            project = Project.objects.select_related("org_ptr").get(project_uuid=project_uuid)
        except (Project.DoesNotExist, django_exceptions.ValidationError, ValueError):
            return False

        user = self._get_user_for_membership_check(request)
        if not user or not self._user_is_allowed(project.org, user):
            return False

        setattr(request, "org", project.org)
        setattr(request, "project_uuid", str(project.project_uuid))
        return True


class CanDownloadOrgMedia(IsUserInOrg):
    """
    Same project resolution as IsUserInOrg. Allows Administrator, Editor
    (contributor), Agent (human service / chat user) and Viewer to download
    org media. Role is read from the org membership, not from staff status.
    """

    allowed_roles = (OrgRole.ADMINISTRATOR, OrgRole.EDITOR, OrgRole.AGENT, OrgRole.VIEWER)


class HasValidJWT(BasePermission):
    """
    Grants permission if request was successfully authenticated via JWT.
    Relies on JWTModuleAuthentication setting `request.jwt_payload`.
    """

    def has_permission(self, request, view):
        return getattr(request, "jwt_payload", None) is not None


class LambdaIdentityRejected(APIException):
    def __init__(self, response):
        self.status_code = response.status_code
        super().__init__(detail=response.data)


class HasValidLambdaIdentity(BasePermission):
    """
    Grants permission to AWS Lambda callers whose `Authorization: Bearer <sts_url>` resolves, through STS,
    to a role in settings.LAMBDA_ALLOWED_ROLES. A rejected identity raises with the validator's own status
    and body so Lambda callers keep receiving the responses they got before this check became a permission.
    """

    def has_permission(self, request, view):
        # A user authenticated by another backend is not a Lambda caller; deny instead of probing STS.
        if getattr(request.user, "is_authenticated", False):
            return False

        response = LambdaURLValidator().protected_resource(request)
        if response.status_code == status.HTTP_200_OK:
            return True
        raise LambdaIdentityRejected(response)
