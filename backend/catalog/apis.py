from django.db.models import BooleanField, Case, F, Value, When
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny

from .models import Category, Product
from .serializers import CategorySerializer, ProductSerializer


class CategoryList(ListAPIView):
    permission_classes = (AllowAny,)
    serializer_class = CategorySerializer
    queryset = Category.objects.filter(is_active=True)


class ProductList(ListAPIView):
    permission_classes = (AllowAny,)
    serializer_class = ProductSerializer

    def get_queryset(self):
        queryset = (Product.objects
            .filter(is_active=True, category__is_active=True, variants__is_default=True, variants__is_active=True)
            .select_related("category")
            .annotate(
                display_price_minor=F("variants__price_minor"),
                display_currency=F("variants__currency"),
                display_available=Case(When(variants__stock__gt=0, then=Value(True)), default=Value(False), output_field=BooleanField()),
            ))
        slugs = self.request.query_params.getlist("slug")
        if slugs:
            queryset = queryset.filter(slug__in=slugs[:20])
        if self.request.query_params.get("featured") == "true":
            queryset = queryset.filter(featured=True)
        return queryset
