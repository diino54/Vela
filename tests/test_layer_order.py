"""The LSFG fix in a temporary home; no real loader configuration is read."""

import json
import tempfile
import unittest
from pathlib import Path

from vela import layer_order


class LayerOrderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.output = layer_order.settings_path(self.home)
        self.output.parent.mkdir(parents=True)

    def test_lsfg_comes_after_every_layer_the_fix_does_not_name(self):
        # Vela's private MangoHud layer has its own name, so it is one of those.
        layers = layer_order.ordered_layers([("MangoHud", "/m.json")], [("LSFG", "/l.json")])
        rest = layers.index({"control": "unordered_layer_location"})
        self.assertEqual([layer["name"] for layer in layers[:rest]], ["MangoHud"])
        self.assertEqual([layer["name"] for layer in layers[rest + 1 :]], ["LSFG"])

    def test_a_damaged_file_of_another_tool_is_left_alone(self):
        self.output.write_text('{"file_format_version": ')
        state, description = layer_order.configuration_status(self.home)
        self.assertEqual(state, "unreadable")
        self.assertIn("not written by Vela", description)
        for action in (layer_order.configure, layer_order.remove):
            with self.assertRaisesRegex(ValueError, "not been changed"):
                action(self.home, self.home / "data")
        self.assertEqual(self.output.read_text(), '{"file_format_version": ')

    def test_a_damaged_file_written_by_vela_can_be_removed(self):
        whole = json.dumps({"vela_generator": layer_order.GENERATOR, "settings_array": []})
        self.output.write_text(whole[:-4])
        self.assertEqual(layer_order.configuration_status(self.home)[0], "invalid")
        layer_order.remove(self.home, self.home / "data")
        self.assertFalse(self.output.exists())

    def test_a_valid_file_of_another_tool_is_left_alone(self):
        self.output.write_text('{"settings_array": []}')
        self.assertEqual(layer_order.configuration_status(self.home)[0], "foreign")
        with self.assertRaisesRegex(ValueError, "Another tool owns"):
            layer_order.remove(self.home, self.home / "data")
        self.assertTrue(self.output.exists())


if __name__ == "__main__":
    unittest.main()
