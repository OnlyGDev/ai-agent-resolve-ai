from rest_framework import serializers

from .models import Category, Product


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("slug", "name", "description")


class ProductSerializer(serializers.ModelSerializer):
    category = CategorySerializer()
    price_minor = serializers.IntegerField(source="display_price_minor")
    currency = serializers.CharField(source="display_currency")
    available = serializers.BooleanField(source="display_available")

    class Meta:
        model = Product
        fields = ("slug", "name", "category", "image_url", "price_minor", "currency", "available")
