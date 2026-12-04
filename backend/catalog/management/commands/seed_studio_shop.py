from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from catalog.models import Category, Product, ProductVariant

CATEGORIES = (
    ("workspace", "Workspace", "Make room for good work."),
    ("lighting", "Lighting", "A softer kind of bright."),
    ("home", "Home", "Small comforts, every day."),
)
PRODUCTS = (
    ("lamp", "Arc Desk Lamp", "lighting", 6800),
    ("mug", "Sunday Ceramic Mug", "home", 2400),
    ("mat", "Studio Desk Mat", "workspace", 3900),
    ("tray", "Everyday Catchall", "home", 3200),
)


class Command(BaseCommand):
    help = "Add the four synthetic Studio Shop products to the local demo database."

    @transaction.atomic
    def handle(self, *args, **options):
        db = connection.settings_dict
        if (not settings.DEBUG or connection.vendor != "postgresql" or db["NAME"] != "resolve_ai_dev"
                or db["HOST"] not in ("localhost", "127.0.0.1", "::1")):
            raise CommandError("Seed only on the verified local resolve_ai_dev development database.")
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database()")
            if cursor.fetchone()[0] != "resolve_ai_dev":
                raise CommandError("Unexpected database target.")
        categories = {}
        for index, (slug, name, description) in enumerate(CATEGORIES):
            categories[slug], _ = Category.objects.get_or_create(slug=slug, defaults={
                "name": name, "description": description, "display_order": index,
            })
        new_products = 0
        for index, (slug, name, category, amount) in enumerate(PRODUCTS):
            product, created = Product.objects.get_or_create(slug=slug, defaults={
                "name": name, "category": categories[category], "image_url": f"/static/catalog/{slug}.svg",
                "featured": True, "display_order": index,
            })
            if created:
                ProductVariant.objects.create(product=product, sku=f"STUDIO-{slug.upper()}",
                    price_minor=amount, stock=12, is_default=True)
                new_products += 1
        self.stdout.write(self.style.SUCCESS(f"Added {new_products} new demo products. Existing products were left unchanged."))
