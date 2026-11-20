import unittest
import room_state

EXAMPLE='''export const roomsA = [
  {
    name: "A10",
    image_url: "/custom.webp",
    size: "3x4",
    availableAt: "2025-06-01",
    normalPrice: 1_600_000,
    facilities: ["Desk"],
    // retain this manual description
  },
]
'''+''.join('export const rooms'+letter+' = [\n]\n' for letter in 'BCDEFGHIJ')

class RoomStateTests(unittest.TestCase):
 def test_legacy_thousands_and_internal_zero_price(self):
  rows=room_state.public_rows([['A10',1200,'3x4','',''],['B2X',0,'2x4','','']], '2026-11-21')
  self.assertEqual(rows['A10']['normalPrice'],1200000)
  self.assertNotIn('B2X',rows)
 def test_public_state_updates_preserve_manual_room_content(self):
  after,changes=room_state.render(EXAMPLE,[['A10',1800000,'4x4','/database.webp','2026-12-01']], '2026-11-21')
  item=room_state.parse_rooms(after)['roomsA'][0]
  self.assertEqual(item['image_url'],'/custom.webp');self.assertEqual(item['facilities'],['Desk'])
  self.assertEqual(item['normalPrice'],1800000);self.assertEqual(item['availableAt'],'2026-12-01')
  self.assertIn('// retain this manual description',after)
 def test_alphanumeric_room_names_are_grouped_by_building(self):
  after,changes=room_state.render(EXAMPLE,[['B2X',1400000,'3x4','','']], '2026-11-21')
  data=room_state.parse_rooms(after)
  self.assertEqual(data['roomsA'],[]);self.assertEqual(data['roomsB'][0]['name'],'B2X')
  self.assertEqual(data['roomsB'][0]['availableAt'],'2026-11-21')
 def test_duplicate_or_empty_inventory_is_refused(self):
  with self.assertRaises(AssertionError):room_state.public_rows([], '2026-11-21')
  with self.assertRaises(AssertionError):room_state.public_rows([['A10',1,'3x4','',''],['a10',1,'3x4','','']], '2026-11-21')
 def test_invalid_availability_date_is_refused(self):
  with self.assertRaises(ValueError):room_state.public_rows([['A10',1,'3x4','','not-a-date']], '2026-11-21')
if __name__=='__main__':unittest.main()
