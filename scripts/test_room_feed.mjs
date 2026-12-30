import assert from 'node:assert/strict';
import { mergeRooms, daysUntilAvailable } from '../src/roomFeed.mjs';

const fallback = { roomsA: [{name:'A1', image_url:'/custom.webp', facilities:['AC']}] };
const room = {name:'A1', normalPrice:1500000, availableAt:'2027-03-01', size:'3x4'};
const result = mergeRooms(fallback, [room, {...room, name:'B2'}]);
assert.equal(result.roomsA[0].normalPrice, 1500000);
assert.equal(result.roomsA[0].image_url, '/custom.webp');
assert.deepEqual(result.roomsA[0].facilities, ['AC']);
assert.equal(result.roomsB[0].name, 'B2');
assert.equal(fallback.roomsA[0].normalPrice, undefined);
for (const rows of [[], [room, room], [{...room, size:'<b>x'}], [{...room, availableAt:'invalid'}]]) {
  assert.throws(() => mergeRooms(fallback, rows));
}

// Local midnight in Bali falls at 16:00 UTC the previous day.
assert.equal(daysUntilAvailable('2027-01-01', Date.parse('2026-12-31T15:59:59Z')), 1);
assert.equal(daysUntilAvailable('2027-01-01', Date.parse('2026-12-31T16:00:00Z')), 0);
assert.equal(daysUntilAvailable('2027-01-01', Date.parse('2027-01-03T00:00:00Z')), 0);
assert.equal(daysUntilAvailable('2028-03-01', Date.parse('2028-02-28T00:00:00Z')), 2);
