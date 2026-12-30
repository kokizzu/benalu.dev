import unittest
from room_feed import public_feed


class RoomFeedTests(unittest.TestCase):
    def test_public_fields_only(self):
        row = ['a10', 1200, '3x4', '2027-01-02']
        self.assertEqual(public_feed([row]), [
            dict(name='A10', normalPrice=1200000, size='3x4', availableAt='2027-01-02')
        ])

    def test_reject_invalid(self):
        for rows in ([], [['A1', 0, '', '']], [['A1', 10, '<html>', '']],
                     [['A2', 1, '', '2026-02-31']], [['B3', 1, '', '']]*2):
            with self.assertRaises(ValueError):
                public_feed(rows)


if __name__ == '__main__':
    unittest.main()
