from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework import status


def require_role(request, *roles):
    if request.user.role not in roles:
        raise PermissionDenied(f"Access denied. Required role: {', '.join(roles)}")


def validate_payload(serializer_class, payload, location='body'):
    serializer = serializer_class(data=payload)
    if serializer.is_valid():
        return serializer.validated_data, None

    details = []
    for field, errors in serializer.errors.items():
        for error in errors:
            missing = getattr(error, 'code', None) == 'required'
            details.append({
                'loc': [location, field] if field != 'non_field_errors' else [location],
                'msg': 'Field required' if missing else str(error),
                'type': 'missing' if missing else 'value_error',
                'input': payload.get(field) if hasattr(payload, 'get') else None,
            })
    return None, Response({'detail': details}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
