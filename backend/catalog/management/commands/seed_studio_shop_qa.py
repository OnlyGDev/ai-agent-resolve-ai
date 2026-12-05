from collections import Counter
from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid5
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone
from accounts.models import Address, CustomerProfile
from catalog.models import ProductVariant
from orders.models import Order, OrderItem
from orders.services import ADDRESS_FIELDS
from shipping.models import Shipment, TrackingEvent, EventKind
from shipping.services import tracking_status
from support_chat.models import ChatMessage, ChatRole, ReplyState
from support_chat.services import start_conversation
from support_tickets.models import SupportTicket, TicketCategory, TicketStatus
from support_tickets.services import submit_reviewed_ticket

class Command(BaseCommand):
    help = "Add 20 synthetic Studio Shop QA customers without changing inventory or using external services."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Explicitly allow writing the reserved QA fixtures.")

    def handle(self, *args, **options):
        if not options["apply"]:
            raise CommandError("No changes made. Pass --apply to add the synthetic QA fixtures.")
        namespace=UUID("bb4922c6-1863-4e9e-a5c2-e1800891acef")
        def key(group,idx):
            return uuid5(namespace,f"{group}:{idx}")
        U=get_user_model()
        root="studio-shop.example"
        names=["Avery","Blair","Cameron","Dakota","Ellis","Finley","Gray","Harper","Indigo","Jordan","Kai","Lane","Morgan","Noel","Oakley","Parker","Quinn","Reese","Sage","Taylor"]
        E=EventKind
        flows={
            "placed":(1,6,[(0,E.PLACED)]),
            "preparing":(2,5,[(0,E.PLACED),(12,E.PREPARING)]),
            "shipped":(3,4,[(0,E.PLACED),(12,E.PREPARING),(34,E.SHIPPED)]),
            "out_for_delivery":(4,2,[(0,E.PLACED),(12,E.PREPARING),(34,E.SHIPPED),(82,E.OUT_FOR_DELIVERY)]),
            "delayed":(9,-3,[(0,E.PLACED),(12,E.PREPARING),(44,E.SHIPPED)]),
            "delivered":(10,-4,[(0,E.PLACED),(10,E.PREPARING),(32,E.SHIPPED),(80,E.OUT_FOR_DELIVERY),(86,E.DELIVERED)]),
            "cancelled":(3,-1,[(0,E.PLACED),(12,E.CANCELLED)]),
        }
        scenarios=list(enumerate(("placed","preparing","shipped","out_for_delivery","delayed","delivered","cancelled","placed","shipped","delivered","delayed","preparing","delivered","cancelled"),1))
        scenarios += [(2,"delivered"),(6,"shipped"),(10,"placed")]
        cases=[
            (3,TicketCategory.ORDER,TicketStatus.OPEN,"Dispatch update requested","Synthetic QA: Customer wants to understand the most recent dispatch event."),
            (5,TicketCategory.ORDER,TicketStatus.IN_PROGRESS,"Order arrived after estimated delivery date","Synthetic QA: Customer is still waiting and wants an update on a delayed demo order."),
            (6,TicketCategory.PRODUCT,TicketStatus.RESOLVED,"Product photo question answered","Synthetic QA: Customer asked if the product photo represents the exact variant."),
            (7,TicketCategory.RETURN,TicketStatus.CLOSED,"Cancelled order follow-up closed","Synthetic QA: Customer asked whether a cancelled demo order needed any further action."),
            (15,TicketCategory.SITE_ISSUE,TicketStatus.OPEN,"Catalog accessibility feedback","Synthetic QA: Customer reported a confusing category navigation label."),
        ]
        if connection.vendor != "postgresql" or connection.settings_dict.get("HOST") not in {"127.0.0.1", "localhost", "::1"}:
            raise CommandError("Use the loopback Resolve AI PostgreSQL database only.")
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database()")
            if cursor.fetchone()[0] != "resolve_ai":
                raise CommandError("This command requires PostgreSQL database resolve_ai.")
        v=list(ProductVariant.objects.filter(is_default=True,is_active=True,product__is_active=True,stock__gt=0,currency="USD").select_related("product").order_by("sku"))
        assert len(v)>=20
        now=timezone.now().replace(microsecond=0)
        users={}; addresses={}; orders={}
        created=Counter()
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("select pg_advisory_xact_lock(%s)",[406811636])
            for idx,name in enumerate(names,1):
                email=f"sample-v1-{idx:02d}@{root}"
                u,made=U.objects.get_or_create(email=email,defaults={"first_name":name,"last_name":"[DEMO QA]"})
                if made:
                    u.set_unusable_password()
                    u.save(update_fields=("password",))
                    created["users"]+=1
                assert u.first_name==name and u.last_name=="[DEMO QA]" and u.is_active and not u.is_staff and not u.is_superuser
                CustomerProfile.objects.get_or_create(user=u)
                users[idx]=u
                if idx<=15:
                    a,created_address=Address.objects.get_or_create(pk=key("address",idx),defaults={
                        "user":u,"label":"Synthetic QA address","recipient":f"{name} Demo","line1":f"{100+idx} Example Avenue",
                        "city":"Demo City","region":"CA","postal_code":"00000","country_code":"US","is_default":True,
                    })
                    assert a.user_id==u.pk and a.label=="Synthetic QA address"
                    addresses[idx]=a
                    created["addresses"]+=created_address
            for i,(idx,flow) in enumerate(scenarios,1):
                u=users[idx]; address=addresses[idx]
                age,expected,events=flows[flow]
                selected=[(v[(i*5)%len(v)],1+(i%2)),(v[(i*5+3)%len(v)],1)] if i%3==0 else [(v[(i*5)%len(v)],1+(i%2))]
                total=sum(variant.price_minor*qty for variant,qty in selected)
                snap={f:getattr(address,f) for f in ADDRESS_FIELDS}
                ts=now-timedelta(days=age)
                oid=key("order",i)
                order,added=Order.objects.get_or_create(pk=oid,defaults={"customer":u,"idempotency_key":key("idempotency",i),
                  "request_fingerprint":sha256(f"Studio Shop synthetic QA order {i}".encode()).hexdigest(),"address_snapshot":snap,
                  "currency":"USD","subtotal_minor":total,"shipping_minor":0,"total_minor":total,"status":"placed"})
                assert order.customer_id==u.pk and order.idempotency_key==key("idempotency",i)
                if added:
                    Order.objects.filter(pk=order.pk).update(created_at=ts)
                    order.created_at=ts
                    for item,qty in selected:
                        line=OrderItem(order=order,variant=item,name=item.product.name,sku=item.sku,image_url=item.product.image_url,unit_price_minor=item.price_minor,quantity=qty)
                        line.full_clean()
                        line.save()
                    ship=Shipment.objects.create(order=order,expected_at=now+timedelta(days=expected))
                    for h,event in events:
                        TrackingEvent.objects.create(shipment=ship,kind=event,occurred_at=ts+timedelta(hours=h))
                assert sum(x.quantity*x.unit_price_minor for x in order.items.all())==order.total_minor
                assert order.shipment.events.exists()
                orders.setdefault(idx,order)
                created["orders"]+=added
            for idx,category,status,subject,description in cases:
                u=users[idx]; order=orders.get(idx)
                chat,_=start_conversation(u,key("support chat",idx),order)
                note,_=ChatMessage.objects.get_or_create(conversation=chat,sequence=2,defaults={"role":ChatRole.CUSTOMER,"text":description,"client_message_id":key("chat turn",idx),"generation_state":ReplyState.COMPLETED})
                assert note.role==ChatRole.CUSTOMER and note.client_message_id==key("chat turn",idx)
                ticket,added=submit_reviewed_ticket(chat.pk,u,key("support ticket",idx),{"subject":"[DEMO QA] "+subject,"summary":description,"category":category},sync=False)
                assert ticket.request_key==key("support ticket",idx) and ticket.zoho_sync_state=="local" and not ticket.zoho_ticket_id
                if added and status!=TicketStatus.OPEN:
                    ticket.status=status
                    ticket.save(update_fields=("status","updated_at"))
                created["tickets"]+=added
            rows=Order.objects.filter(pk__in=[key("order",i) for i in range(1,len(scenarios)+1)])
            statuses=Counter(tracking_status(r.shipment,r.shipment.events.order_by('-occurred_at','-pk').first().kind)["state"] for r in rows)
            tickets=Counter(SupportTicket.objects.get(customer=users[i],request_key=key("support ticket",i)).status for i,*_ in cases)
            assert len(users)==20 and rows.count()==17
            assert len({r.customer_id for r in rows})==14
            for i in range(15,21): assert not users[i].orders.exists()
            assert sum(tickets.values())==5
            if created["orders"]:
                assert all(statuses[k] for k in ("placed","preparing","shipped","out_for_delivery","delayed","delivered","cancelled"))
        self.stdout.write(f"Created: {dict(created)}")
        self.stdout.write(self.style.SUCCESS(f"Verified: 20 customers; order states {dict(statuses)}; local ticket states {dict(tickets)}."))
