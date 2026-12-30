// The public feed uses Bali calendar dates (UTC+8), regardless of visitor location.
export function daysUntilAvailable(date, now = Date.now()) {
  const day = 86400000;
  return Math.max(0, Date.parse(date + 'T00:00:00Z') / day - Math.floor((now + 8 * 3600000) / day));
}

export function mergeRooms(fallback, rows) {
  if (!Array.isArray(rows) || !rows.length) throw new Error('Empty room feed');
  const original = new Map(Object.values(fallback).flat().map(room => [room.name, room]));
  const groups = Object.fromEntries([...'ABCDEFGHIJ'].map(letter => ['rooms' + letter, []]));
  const seen = new Set();
  for (const {name, size, normalPrice, availableAt} of rows) {
    if (typeof name !== 'string' || !/^[A-J][0-9][A-Z0-9]*$/.test(name) || seen.has(name)
      || typeof size !== 'string' || !/^\d+(?:\.\d+)?\s*x\s*\d+(?:\.\d+)?$/.test(size)
      || !Number.isSafeInteger(normalPrice) || normalPrice <= 0
      || !/^\d{4}-\d\d-\d\d$/.test(availableAt)
      || new Date(availableAt).toISOString().slice(0, 10) !== availableAt) {
      throw new Error('Invalid room feed');
    }
    seen.add(name);
    groups['rooms' + name[0]].push({
      image_url: '/placeholder-image.webp', facilities: [], ...original.get(name),
      name, size, normalPrice, availableAt
    });
  }
  return groups;
}
