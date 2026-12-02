from django.test import SimpleTestCase
from django.urls import reverse


class ProjectAuditDashboardRouteTests(SimpleTestCase):
    def test_dashboard_route_renders_html(self):
        response = self.client.get(reverse("project_audit_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "FLOW AUDIT")
