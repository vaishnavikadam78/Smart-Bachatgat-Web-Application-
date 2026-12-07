from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.backends import TokenBackend
from rest_framework_simplejwt.exceptions import InvalidToken, TokenBackendError
from rest_framework_simplejwt.settings import api_settings

from .models import User


class LegacyJWTAuthentication(JWTAuthentication):
    def __init__(self):
        self.token_backend = TokenBackend(
            algorithm=api_settings.ALGORITHM,
            signing_key=api_settings.SIGNING_KEY,
            verifying_key=api_settings.VERIFYING_KEY,
            audience=api_settings.AUDIENCE,
            issuer=api_settings.ISSUER,
            jwk_url=api_settings.JWK_URL,
            leeway=api_settings.LEEWAY,
        )

    def authenticate(self, request):
        header = self.get_header(request)
        if header is None:
            return None

        raw_token = self.get_raw_token(header)
        if raw_token is None:
            return None

        try:
            payload = self.token_backend.decode(raw_token, verify=True)
        except TokenBackendError as exc:
            raise InvalidToken('Token is invalid or expired') from exc

        token_type = payload.get('token_type')
        if token_type not in (None, 'access'):
            raise InvalidToken('Token is not an access token')

        user_id = payload.get(api_settings.USER_ID_CLAIM)
        if user_id is None:
            raise InvalidToken('Token contained no recognizable user identification')

        user = User.objects.filter(pk=user_id).first()
        if user is None or not user.is_active:
            raise AuthenticationFailed('User not found or inactive')

        return user, payload
