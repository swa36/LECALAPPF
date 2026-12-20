from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from lekala_ppf.testing import force_admin_login
from shop.models import SiteOrder

from .test_payments import create_order


@override_settings(CLOUDPAYMENTS_PUBLIC_ID="pk_test", CLOUDPAYMENTS_API_SECRET="secret")
class CancelOrderTests(TestCase):
    def setUp(self):
        force_admin_login(self.client, User.objects.create_superuser("admin", "admin@example.com", "pass"))

    def cancel(self, *orders):
        return self.client.post("/admin/shop/siteorder/", {
            "action": "cancel_orders", "_selected_action": [order.pk for order in orders],
        }, follow=True)

    def test_manager_cancels_unpaid_order_and_its_payment_link_stops_working(self):
        new, paid = create_order(), create_order(status=SiteOrder.Status.PAID)
        response = self.cancel(new, paid)
        self.assertEqual(response.status_code, 200)
        new.refresh_from_db()
        paid.refresh_from_db()
        self.assertEqual((new.status, paid.status), (SiteOrder.Status.CANCELED, SiteOrder.Status.PAID))
        self.assertContains(response, "Отменено: 1")
        self.assertContains(response, "оплаченные не отменяются")
        self.assertEqual(self.client.get(f"/api/v1/pay/{new.payment_token}/payment-data/").status_code, 409)
