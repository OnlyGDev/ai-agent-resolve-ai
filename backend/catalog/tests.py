from django.test import TestCase

from .models import Category, Product, ProductVariant


class CatalogTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(slug="lighting", name="Lighting")
        self.product = Product.objects.create(slug="lamp", name="Studio Lamp", category=self.category,
            image_url="/static/catalog/lamp.svg", featured=True)
        self.variant = ProductVariant.objects.create(product=self.product, sku="LAMP", price_minor=6800,
            stock=4, is_default=True)

    def test_public_product_and_category_payloads(self):
        response = self.client.get("/api/products/?featured=true")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"], [{
            "slug": "lamp", "name": "Studio Lamp",
            "category": {"slug": "lighting", "name": "Lighting", "description": ""},
            "image_url": "/static/catalog/lamp.svg", "price_minor": 6800, "currency": "USD", "available": True,
        }])
        self.assertEqual(self.client.get("/api/categories/").json()["results"][0]["slug"], "lighting")

    def test_inactive_category_hidden_from_both_lists(self):
        self.category.is_active = False
        self.category.save()
        for url in ("/api/categories/", "/api/products/"):
            self.assertEqual(self.client.get(url).json()["count"], 0)

    def test_out_of_stock_is_visible_and_inactive_variant_is_not(self):
        self.variant.stock = 0
        self.variant.save()
        self.assertFalse(self.client.get("/api/products/").json()["results"][0]["available"])
        self.variant.is_active = False
        self.variant.save()
        self.assertEqual(self.client.get("/api/products/").json()["count"], 0)

    def test_featured_filter_and_public_write_disabled(self):
        self.product.featured = False
        self.product.save()
        self.assertEqual(self.client.get("/api/products/?featured=true").json()["count"], 0)
        self.assertEqual(self.client.get("/api/products/").json()["count"], 1)
        self.assertEqual(self.client.post("/api/products/", {}).status_code, 405)
