from datetime import timedelta
from django.db import migrations


def initialize(apps, schema_editor):
    db = schema_editor.connection.alias
    Order = apps.get_model("orders", "Order")
    Shipment = apps.get_model("shipping", "Shipment")
    Event = apps.get_model("shipping", "TrackingEvent")
    for order in Order.objects.using(db).filter(status="placed").only("pk", "created_at").iterator():
        shipment, created = Shipment.objects.using(db).get_or_create(
            order_id=order.pk, defaults={"expected_at": order.created_at + timedelta(days=5)})
        if created:
            Event.objects.using(db).create(shipment_id=shipment.pk, kind="placed", occurred_at=order.created_at)


class Migration(migrations.Migration):
    dependencies = [("shipping", "0001_initial")]
    operations = [migrations.RunPython(initialize, migrations.RunPython.noop)]
