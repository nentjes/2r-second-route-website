#!/usr/bin/env python3
"""Regressiecontroles voor platformuitleg, bewaartermijnen en gerichte publicatie."""
import copy
import html
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
import build
from privacy_policy import load_policy

ROOT = Path(__file__).resolve().parent
REGISTER = json.loads((ROOT.parent / 'gedeeld/waarheden.json').read_text(encoding='utf-8'))


class PrivacyChecks(unittest.TestCase):
    def test_published_build_and_retention_follow_register(self):
        register = copy.deepcopy(REGISTER)
        register['buildnummer'] = 9999
        register['winkel']['build'] = 4321
        register['bewaartermijnen_dagen'].update(locatie=13, vraag_tekst=14,
                                               logboek=91, verhalen=92, meldingen=366)
        for lang, text in load_policy(register=register).items():
            with self.subTest(lang=lang):
                self.assertIn('13', text['home'])
                self.assertIn('13', ' '.join(text['paragraphs']))
                self.assertIn('14', ' '.join(text['paragraphs']))
                for value in ('91', '92', '366'):
                    self.assertIn(value, text['details'])
                self.assertIn('4321', text['rollout'])
                self.assertNotIn('9999', text['rollout'])

    def test_policy_covers_platforms_recipients_and_actual_setting(self):
        for lang, text in load_policy().items():
            with self.subTest(lang=lang):
                body = ' '.join(text['paragraphs'])
                for token in ('iPhone', 'Android', '2R Studio', 'Google', 'ElevenLabs', 'Cloudflare', 'OpenStreetMap'):
                    self.assertIn(token, body)
                self.assertRegex(body, r'Wikip(?:e|é|è)dia')
                self.assertNotIn('OpenAI', body)
                self.assertIn('Niets bijhouden', text['home'])
                self.assertIn('Niets bijhouden', text['details'])
                self.assertIn('Alles wissen', text['details'])

    def test_changed_recording_policy_requires_review(self):
        register = copy.deepcopy(REGISTER)
        register['bewaartermijnen_dagen']['opname'] = 1
        with self.assertRaisesRegex(ValueError, 'Opnamebeleid'):
            load_policy(register=register)

    def test_invalid_retention_or_published_build_fails_closed(self):
        for bad in (0, -1, True, '7'):
            register = copy.deepcopy(REGISTER)
            register['bewaartermijnen_dagen']['locatie'] = bad
            with self.subTest(value=bad), self.assertRaises(ValueError):
                load_policy(register=register)
        register = copy.deepcopy(REGISTER)
        register['winkel']['build'] = 0
        with self.assertRaisesRegex(ValueError, 'winkel.build'):
            load_policy(register=register)

    def copy_pages(self, destination):
        for lang in build.LANGS:
            folder = destination / lang
            folder.mkdir()
            for name in ('index.html', 'privacy.html'):
                shutil.copyfile(ROOT / 'public' / lang / name, folder / name)
        (destination / 'sentinel.txt').write_bytes(b'route/audio/content must stay unchanged')

    def test_targeted_build_preserves_other_home_content_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            self.copy_pages(output)
            before = {p.relative_to(output): p.read_bytes() for p in output.rglob('*') if p.is_file()}
            with patch.object(build, 'OUT', str(output)):
                build.build_privacy_and_home_only()
                after = {p.relative_to(output): p.read_bytes() for p in output.rglob('*') if p.is_file()}
                build.build_privacy_and_home_only()
            self.assertEqual(after, {p.relative_to(output): p.read_bytes() for p in output.rglob('*') if p.is_file()})
            self.assertEqual(before[Path('sentinel.txt')], after[Path('sentinel.txt')])
            for lang in build.LANGS:
                old = before[Path(lang) / 'index.html'].decode()
                new = after[Path(lang) / 'index.html'].decode()
                pattern = r'(<h3>' + re.escape(build.SITE[lang]['f4_h']) + r'</h3>\s*<p>).*?(</p>)'
                strip = lambda value: re.sub(pattern, lambda m: m[1] + 'PRIVACY' + m[2], value, flags=re.S)
                self.assertEqual(strip(old), strip(new))
                self.assertIn(html.escape(build.PRIVACY_COPY[lang]['home']), new)
                self.assertIn('Android', after[Path(lang) / 'privacy.html'].decode())

    def test_missing_home_block_or_privacy_page_leaves_every_file_untouched(self):
        for broken in ('home', 'privacy'):
            with self.subTest(broken=broken), tempfile.TemporaryDirectory() as directory:
                output = Path(directory)
                self.copy_pages(output)
                if broken == 'home':
                    path = output / 'pt' / 'index.html'
                    path.write_text(path.read_text().replace(build.SITE['pt']['f4_h'], 'MISSING'), encoding='utf-8')
                else:
                    (output / 'pt' / 'privacy.html').unlink()
                before = {p.relative_to(output): p.read_bytes() for p in output.rglob('*') if p.is_file()}
                with patch.object(build, 'OUT', str(output)), self.assertRaises((ValueError, FileNotFoundError)):
                    build.build_privacy_and_home_only()
                self.assertEqual(before, {p.relative_to(output): p.read_bytes() for p in output.rglob('*') if p.is_file()})


if __name__ == '__main__':
    unittest.main(verbosity=2)
