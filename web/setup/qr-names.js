/* The station names printed on a QR sticker. With no Hindi name the English name is printed once, not twice. */
export function stickerNames(station) {
  const en = String(station.name ?? "").trim();
  const hi = String(station.name_hi ?? "").trim();
  if (hi && hi !== en) return { hi, en };
  return { hi: "", en };
}
