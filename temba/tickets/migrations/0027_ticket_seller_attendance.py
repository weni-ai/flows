from django.db import migrations

# status 'O' is Ticket.STATUS_OPEN. The predicate uses ->> because Mailroom queries the
# text value. Django's config__seller_attendance lookup emits -> and a JSON string, so
# this index is not declared on Ticket.Meta.indexes.


class Migration(migrations.Migration):

    atomic = False

    dependencies = [
        ("tickets", "0026_topic_queue_uuid"),
    ]

    operations = [
        migrations.RunSQL(
            sql=(
                "CREATE INDEX CONCURRENTLY tickets_ticket_seller_attendance "
                "ON tickets_ticket (last_activity_on) "
                "WHERE status = 'O' AND config->>'seller_attendance' = 'whatsapp_business_app'"
            ),
            reverse_sql="DROP INDEX CONCURRENTLY IF EXISTS tickets_ticket_seller_attendance",
        ),
    ]
