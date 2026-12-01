import contextlib
import io
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


VALIDATOR = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts' / 'tif-validator.py'))
HEADER = 'Vendor;Description;Category;Url;FeedStatus\n'
ROW = 'Example;File hashes;HASH;https://example.com/hashes.txt;\n'


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'feeds.csv'

    def validate(self, content):
        data = content.encode('utf-8') if isinstance(content, str) else content
        self.path.write_bytes(data)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            errors = VALIDATOR['validate_csv'](str(self.path))
        self.assertEqual(self.path.read_bytes(), data, 'Validation must not modify the input')
        return errors, output.getvalue()

    def test_supported_statuses_and_line_endings(self):
        for status in ['', 'Active', 'Offline', 'Restricted', 'N/A']:
            for newline in ['\n', '\r\n']:
                with self.subTest(status=status, newline=repr(newline)):
                    text = HEADER + ROW.rstrip('\n') + status + '\n'
                    self.assertEqual(self.validate(text.replace('\n', newline))[0], 0)

    def test_quoted_semicolon_unicode_and_multiline_description(self):
        row = 'Example;"Хеші; опис, із комою\nта другим рядком";HASH;https://example.com/hashes.txt;\n'
        self.assertEqual(self.validate(HEADER + row)[0], 0)

    def test_exact_header_required(self):
        headers = [
            'Vendor;Description;Category;Url',
            'Vendor;Description;Category;Url;FeedStatus;Extra',
            'Vendor;Description;Category;Url;Url',
            'Description;Vendor;Category;Url;FeedStatus',
        ]
        for header in headers:
            with self.subTest(header=header):
                errors, output = self.validate(header + '\n' + ROW)
                self.assertGreater(errors, 0)
                self.assertIn('Expected header', output)

    def test_empty_file_and_header_only(self):
        for content in ['', HEADER]:
            with self.subTest(content=content):
                self.assertGreater(self.validate(content)[0], 0)

    def test_wrong_column_counts_and_blank_record(self):
        for row, count in [(ROW.rsplit(';', 1)[0] + '\n', 4),
                           (ROW.rstrip('\n') + ';extra\n', 6), ('\n', 0)]:
            with self.subTest(count=count):
                errors, output = self.validate(HEADER + row)
                self.assertGreater(errors, 0)
                self.assertIn(f'Line 2: Expected 5 columns, got {count}', output)

    def test_invalid_statuses(self):
        for status in ['Unknown', 'active', ' Active', 'Active ', 'Active\t']:
            with self.subTest(status=status):
                errors, output = self.validate(HEADER + ROW.rstrip('\n') + status + '\n')
                self.assertGreater(errors, 0)
                self.assertIn('Invalid FeedStatus', output)

    def test_paste_corruption_is_rejected(self):
        row = 'Example;Domains\t IPs and URLs;IOC;https://example.com/feed.csv;Active\t\t\n'
        errors, output = self.validate(HEADER + row)
        self.assertGreater(errors, 0)
        self.assertIn('Line 2: Tab character', output)

    def test_tabs_in_quoted_fields_are_rejected(self):
        errors, output = self.validate(HEADER + ROW.replace('File hashes', '"File\thashes"'))
        self.assertGreater(errors, 0)
        self.assertIn('Tab character', output)

    def test_conflict_markers_including_diff3(self):
        for marker in ['<<<<<<< branch', '=======', '>>>>>>> main', '||||||| base']:
            with self.subTest(marker=marker):
                errors, output = self.validate(HEADER + marker + '\n' + ROW)
                self.assertGreater(errors, 0)
                self.assertIn('Line 2: Unresolved merge conflict marker', output)

    def test_conflict_marker_inside_multiline_field(self):
        row = ROW.replace('File hashes', '"Description\n<<<<<<< branch\nmore text"')
        self.assertIn('Unresolved merge conflict marker', self.validate(HEADER + row)[1])

    def test_missing_required_values(self):
        for index in range(4):
            with self.subTest(column=index):
                cells = ROW.rstrip('\n').split(';')
                cells[index] = ''
                self.assertGreater(self.validate(HEADER + ';'.join(cells) + '\n')[0], 0)

    def test_unknown_category_and_invalid_url(self):
        for row in [ROW.replace(';HASH;', ';UNKNOWN;'), ROW.replace('https://', 'ftp://')]:
            with self.subTest(row=row):
                self.assertGreater(self.validate(HEADER + row)[0], 0)

    def test_duplicates_use_category_and_url(self):
        self.assertIn('Duplicate entry', self.validate(HEADER + ROW + ROW)[1])
        self.assertEqual(self.validate(HEADER + ROW + ROW.replace(';HASH;', ';MD5;'))[0], 0)

    def test_malformed_csv_and_invalid_utf8(self):
        errors, output = self.validate(HEADER + 'Example;"unterminated\n')
        self.assertGreater(errors, 0)
        self.assertIn('Malformed CSV', output)
        errors, output = self.validate(b'\xff')
        self.assertGreater(errors, 0)
        self.assertIn('Cannot read UTF-8 CSV', output)

    def test_line_numbers_after_multiline_record(self):
        row = ROW.replace('File hashes', '"File\nhashes"')
        self.assertIn('Line 4: Expected 5 columns', self.validate(HEADER + row + 'bad\n')[1])

    def test_main_exit_status(self):
        main = VALIDATOR['main']
        with patch.dict(main.__globals__, {'CSV_FILE': str(self.path)}):
            with contextlib.redirect_stdout(io.StringIO()):
                self.path.write_text(HEADER + ROW)
                main()
                self.path.write_text(HEADER + ROW.replace(';HASH;', ';UNKNOWN;'))
                with self.assertRaises(SystemExit) as failure:
                    main()
                self.assertEqual(failure.exception.code, 1)


if __name__ == '__main__':
    unittest.main()
