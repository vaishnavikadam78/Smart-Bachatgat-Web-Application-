from rest_framework.decorators import api_view
from rest_framework.response import Response


@api_view(['GET'])
def root(request):
    return Response({'message': 'Smart Bachatgat API v2.0 — Running ✅'})


@api_view(['GET'])
def health(request):
    return Response({'status': 'ok'})
