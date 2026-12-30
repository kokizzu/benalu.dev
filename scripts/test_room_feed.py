import datetime as dt
import sqlite3
import unittest
from room_feed import SQL, public_feed


class RoomFeedTests(unittest.TestCase):
    def test_public_fields_only(self):
        row = ['a10', 1200, '3x4', '2027-01-02']
        self.assertEqual(public_feed([row]), [
            dict(name='A10', normalPrice=1200000, size='3x4', availableAt='2027-01-02')
        ])

    def test_booking_lifecycle(self):
        # Exercise the export query without altering production bookings.
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE rooms(id INTEGER, roomName TEXT, basePriceIDR INTEGER,
                               roomSize TEXT, deletedAt INTEGER);
            CREATE TABLE bookings(id INTEGER, roomId INTEGER, dateEnd TEXT, deletedAt INTEGER);
            INSERT INTO rooms VALUES (1,'A1',1200,'3x4',0), (2,'B1',1200,'3x4',1),
                                     (3,'C1',0,'3x4',0);
        """)

        def check(date=None):
            rows = public_feed(db.execute(SQL))
            self.assertEqual([r['name'] for r in rows], ['A1'])
            today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
            self.assertEqual(rows[0]['availableAt'], date or today.isoformat())

        check()
        db.executescript("""
            INSERT INTO bookings VALUES (1,1,'2028-02-29',0), (2,1,'2028-04-01',0),
                                        (3,1,'2029-01-01',99), (4,2,'2030-01-01',0);
        """)
        check('2028-04-01')
        db.execute('UPDATE bookings SET deletedAt=1 WHERE id=2')
        check('2028-02-29')
        db.execute('UPDATE bookings SET deletedAt=1 WHERE id=1')
        check()
        db.execute('UPDATE bookings SET deletedAt=0 WHERE id=2')
        check('2028-04-01')

    def test_reject_invalid(self):
        for rows in ([], [['A1', 0, '', '']], [['A1', 10, '<html>', '']],
                     [['A2', 1, '', '2026-02-31']], [['B3', 1, '', '']]*2):
            with self.assertRaises(ValueError):
                public_feed(rows)


if __name__ == '__main__':
    unittest.main()
