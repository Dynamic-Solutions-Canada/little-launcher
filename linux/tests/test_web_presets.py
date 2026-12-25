import re
import sys
import unittest
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / 'linux'))
from little_launcher.document import shows_bookmark_bar, web_address
from little_launcher.web_presets import WEB_PRESETS


class WebPresetTests(unittest.TestCase):
    def test_the_list_is_the_same_as_on_windows(self):
        source = (REPOSITORY / 'LittleLauncher/Models/WebLauncherPresets.cs').read_text(encoding='utf-8-sig')
        windows = re.findall(r'new WebLauncherPreset\("([^"]+)", "([^"]+)", (\d+), (\d+)', source)
        self.assertEqual([(item.name, item.address, str(item.width), str(item.height)) for item in WEB_PRESETS], windows)

    def test_a_preset_makes_an_independent_ready_to_open_launcher(self):
        gmail = next(item for item in WEB_PRESETS if item.name == 'Gmail')
        first, second = gmail.create([]), gmail.create(['gmail', 'Gmail (2)'])
        self.assertEqual((first['Name'], second['Name']), ('Gmail', 'Gmail (3)'))
        self.assertNotEqual(first['Id'], second['Id'])
        self.assertIsNot(first['WebBookmarks'], second['WebBookmarks'])
        self.assertEqual(web_address(first), 'https://mail.google.com/mail/')
        self.assertEqual((first['Kind'], first['WebHiddenPolicy'], first['WebSharedProfile']), (1, 2, True))
        self.assertFalse(shows_bookmark_bar(first))


if __name__ == '__main__':
    unittest.main()
