export function normalizeSearchText(value) {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLocaleLowerCase("pt-BR")
    .trim();
}

export function findSavedPlaceMatch(query, savedPlaces) {
  const normalizedQuery = normalizeSearchText(query);
  if (!normalizedQuery) return { place: null, ambiguous: false };

  const matches = savedPlaces.filter((place) =>
    normalizeSearchText(place.name).includes(normalizedQuery),
  );
  const exactMatches = matches.filter(
    (place) => normalizeSearchText(place.name) === normalizedQuery,
  );

  if (exactMatches.length === 1) {
    return { place: exactMatches[0], ambiguous: false };
  }
  if (exactMatches.length > 1 || matches.length > 1) {
    return { place: null, ambiguous: true };
  }
  return { place: matches[0] || null, ambiguous: false };
}
