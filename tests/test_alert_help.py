import unittest
from unittest.mock import patch
import test_printmax as fixture
import alert_help


class AlertHelp(unittest.TestCase):
    def test_model_and_axis(self):
        for model in ("A1 Pro", "nugget", "Bambu Lab P1S", "Unknown"):
            self.assertNotIn("belt_tension", alert_help.explain(model, "Y-axis belt")["url"])
        self.assertIn("a1-mini/", alert_help.explain("A1 mini", "Y-axis belt")["url"])
        self.assertNotIn("#y-axis", alert_help.explain(fixture.MACHINE, "X axis belt")["url"])
        self.assertIn("lubricate", alert_help.explain("A1", "Lubricate Y-axis")["url"])
        self.assertNotIn("belt_tension", alert_help.explain("A1", "belt and smoke")["url"])

    @patch("alert_help.build_opener")
    def test_fixed_destination_and_stale_link(self, builder):
        page = builder.return_value.open.return_value.__enter__.return_value
        warning = 'private name Y axis belt https://example.invalid/<script>'
        row = alert_help.explain("A1", warning)
        builder.assert_not_called()
        self.assertNotIn("private", alert_help.section([row]))
        page.read.return_value = b"<title>A1 Belt Tensioning | Bambu Lab Wiki</title>"
        self.assertEqual(alert_help.explain("A1", warning, online=True)["link_status"], "unverified")
        self.assertEqual(builder.return_value.open.call_args.args[0].full_url, row["url"].split("#")[0])
        page.read.return_value += b'<h2 id="y-axis-belt-tensioning">'
        self.assertEqual(alert_help.explain("A1", warning, online=True)["url"], row["url"])
        builder.return_value.open.side_effect = TimeoutError()
        self.assertEqual(alert_help.explain("A1", warning, online=True)["link_status"], "unverified")
