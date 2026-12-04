from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthAPIView(APIView):
    """Public liveness endpoint; does not expose configuration or customer data."""

    authentication_classes = []
    permission_classes = [AllowAny]
    http_method_names = ["get", "options"]

    def get(self, request):
        return Response({"status": "ok", "service": "resolve-ai-api"})
