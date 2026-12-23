"""Bundled add-on catalog: pins, categories and dependency resolution."""

import re
import unittest

from vela import reshade_packages as catalog


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.packages = catalog.load()

    def test_every_entry_is_pinned_safe_and_browsable(self):
        self.assertGreater(len(self.packages), 40)
        for key, package in self.packages.items():
            # Keys become folder names inside comma-separated INI search paths.
            self.assertRegex(key, r"^[a-z0-9]+$")
            self.assertRegex(package.commit, r"^[0-9a-f]{40}$")
            self.assertRegex(package.repository, r"^[\w.-]+/[\w.-]+$")
            self.assertTrue(package.effects and package.size > 0, key)
            self.assertTrue(package.name and package.author and package.description, key)
            self.assertTrue(package.categories, key)
            self.assertLessEqual(set(package.categories), set(catalog.CATEGORIES))
            self.assertLessEqual(set(package.requires), set(self.packages))
            self.assertFalse({name + ".fx" for name in package.effects} & package.deny)
        used = {name for package in self.packages.values() for name in package.categories}
        self.assertEqual(used, set(catalog.CATEGORIES))
        labels = [package.label for package in self.packages.values()]
        self.assertEqual(len(labels), len(set(labels)))

    def test_documented_dependencies_are_known(self):
        for package in self.packages.values():
            if re.search(r"\b(requires|depends on)\b", package.description, re.IGNORECASE):
                self.assertTrue(package.requires, package.key)

    def test_requirements_follow_the_choice(self):
        resolve = catalog.with_requirements
        self.assertEqual(resolve((), self.packages), ())
        self.assertEqual(resolve({"shades"}, self.packages), ("standard", "immerse", "shades"))
        self.assertEqual(catalog.required_by("immerse", {"shades"}, self.packages), ["Shades"])
        self.assertEqual(catalog.required_by("shades", {"shades"}, self.packages), [])


if __name__ == "__main__":
    unittest.main()
