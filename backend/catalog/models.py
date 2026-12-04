from django.core.validators import RegexValidator
from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=80)
    slug = models.SlugField(unique=True)
    description = models.CharField(max_length=180, blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("display_order", "slug")

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    image_url = models.CharField(max_length=200, validators=[
        RegexValidator(r"\A/static/catalog/[a-z0-9][a-z0-9_-]*\.svg\Z", "Use a local Studio Shop illustration path.")
    ])
    display_order = models.PositiveSmallIntegerField(default=0)
    featured = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("display_order", "slug")

    def __str__(self):
        return self.name


class ProductVariant(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    sku = models.CharField(max_length=60, unique=True)
    price_minor = models.PositiveIntegerField()
    currency = models.CharField(max_length=3, choices=[("USD", "USD")], default="USD")
    stock = models.PositiveIntegerField(default=0)
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("product",), condition=models.Q(is_default=True), name="catalog_one_default_variant"),
        ]

    def __str__(self):
        return self.sku
